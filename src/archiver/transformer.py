"""Reference transformer for KiCad project files.

Updates references in schematic, PCB, and footprint files to point to
the local archive libraries instead of the original source libraries.
"""

from pathlib import Path

from ..parsers.sexpr import SExpr, QuotedString, parse_file


def _preserve_quoting(old_value: str, new_value: str) -> str:
    """Preserve quoting status when replacing a value.

    If old_value was a QuotedString, return new_value as a QuotedString.
    """
    if isinstance(old_value, QuotedString):
        return QuotedString(new_value)
    return new_value


class ReferenceTransformer:
    """Transforms references in KiCad files to use local libraries."""

    def __init__(
        self,
        symbol_map: dict[str, str],
        footprint_map: dict[str, str],
        model_map: dict[str, str],
    ):
        """Initialize the transformer.

        Args:
            symbol_map: Mapping from old symbol lib_id to new lib_id
            footprint_map: Mapping from old footprint lib_id to new lib_id
            model_map: Mapping from old 3D model paths to new paths
        """
        self.symbol_map = symbol_map
        self.footprint_map = footprint_map
        self.model_map = model_map

    def transform_schematic(self, path: Path) -> SExpr:
        """Transform a schematic file to use local references.

        Args:
            path: Path to the schematic file

        Returns:
            Transformed S-expression
        """
        tree = parse_file(path)
        return self._transform_schematic_expr(tree)

    def _transform_schematic_expr(self, expr: SExpr, in_lib_symbols: bool = False) -> SExpr:
        """Recursively transform schematic expressions."""
        if expr.name == "lib_symbols":
            # Process lib_symbols section - contains symbol definitions
            new_children = []
            for child in expr.children:
                if isinstance(child, SExpr):
                    new_children.append(self._transform_schematic_expr(child, in_lib_symbols=True))
                else:
                    new_children.append(child)
            return SExpr(name=expr.name, children=new_children)

        if expr.name == "symbol":
            if in_lib_symbols:
                # This is a symbol definition in lib_symbols - rename it
                return self._transform_symbol_definition(expr)
            else:
                # This is a symbol instance - update lib_id
                return self._transform_symbol_instance(expr)

        # Recursively process children
        new_children = []
        for child in expr.children:
            if isinstance(child, SExpr):
                new_children.append(self._transform_schematic_expr(child, in_lib_symbols))
            else:
                new_children.append(child)

        return SExpr(name=expr.name, children=new_children)

    def _transform_symbol_definition(self, expr: SExpr) -> SExpr:
        """Transform a symbol definition in lib_symbols to use new name."""
        new_children = []
        old_name = ""

        for i, child in enumerate(expr.children):
            if i == 0 and isinstance(child, str):
                # First child is the symbol name (e.g., "connectors:Keystone-1052")
                old_name = str(child)
                new_name = self.symbol_map.get(old_name, old_name)
                # lib_symbols uses the full lib_id including library prefix
                new_children.append(_preserve_quoting(child, new_name))
            elif isinstance(child, SExpr):
                # Recursively process nested symbols (for multi-unit symbols)
                if child.name == "symbol":
                    new_children.append(self._transform_nested_symbol_definition(child, old_name))
                else:
                    new_children.append(child)
            else:
                new_children.append(child)

        return SExpr(name="symbol", children=new_children)

    def _transform_nested_symbol_definition(self, expr: SExpr, parent_name: str) -> SExpr:
        """Transform nested symbol definitions (unit definitions like Symbol_1_0)."""
        new_children = []

        # Get the old and new parent names
        old_parent = str(parent_name)
        new_parent = self.symbol_map.get(old_parent, old_parent)

        # Extract symbol name without library prefix for matching
        # e.g., "connectors:Keystone-1052" -> "Keystone-1052"
        old_symbol_name = old_parent.split(":", 1)[1] if ":" in old_parent else old_parent
        new_symbol_name = new_parent.split(":", 1)[1] if ":" in new_parent else new_parent

        for i, child in enumerate(expr.children):
            if i == 0 and isinstance(child, str):
                # First child is the nested symbol name (e.g., "Keystone-1052_1_0")
                # Nested symbols typically don't have library prefix
                old_nested = str(child)
                # Replace the symbol name part of the nested name
                if old_nested.startswith(old_symbol_name):
                    new_nested = new_symbol_name + old_nested[len(old_symbol_name):]
                else:
                    new_nested = old_nested
                new_children.append(_preserve_quoting(child, new_nested))
            else:
                new_children.append(child)

        return SExpr(name="symbol", children=new_children)

    def _transform_symbol_instance(self, expr: SExpr) -> SExpr:
        """Transform a symbol instance to use local library."""
        new_children = []

        for child in expr.children:
            if isinstance(child, SExpr):
                if child.name == "lib_id" and child.children:
                    # Update lib_id reference
                    old_ref = child.children[0]
                    new_ref = self.symbol_map.get(str(old_ref), str(old_ref))
                    new_ref = _preserve_quoting(old_ref, new_ref)
                    new_children.append(SExpr(name="lib_id", children=[new_ref]))
                elif child.name == "property":
                    # Update footprint property
                    new_children.append(self._transform_property(child))
                else:
                    new_children.append(child)
            else:
                new_children.append(child)

        return SExpr(name="symbol", children=new_children)

    def _transform_property(self, expr: SExpr) -> SExpr:
        """Transform a property expression."""
        if len(expr.children) >= 2:
            prop_name = expr.children[0]
            prop_value = expr.children[1]

            if str(prop_name) == "Footprint" and isinstance(prop_value, str):
                # Update footprint reference
                new_value = self.footprint_map.get(str(prop_value), str(prop_value))
                new_value = _preserve_quoting(prop_value, new_value)
                new_children = [prop_name, new_value] + list(expr.children[2:])
                return SExpr(name="property", children=new_children)

        return expr

    def transform_pcb(self, path: Path) -> SExpr:
        """Transform a PCB file to use local references.

        Args:
            path: Path to the PCB file

        Returns:
            Transformed S-expression
        """
        tree = parse_file(path)
        return self._transform_pcb_expr(tree)

    def _transform_pcb_expr(self, expr: SExpr) -> SExpr:
        """Recursively transform PCB expressions."""
        if expr.name == "footprint":
            return self._transform_footprint_instance(expr)

        # Recursively process children
        new_children = []
        for child in expr.children:
            if isinstance(child, SExpr):
                new_children.append(self._transform_pcb_expr(child))
            else:
                new_children.append(child)

        return SExpr(name=expr.name, children=new_children)

    def _transform_footprint_instance(self, expr: SExpr) -> SExpr:
        """Transform a footprint instance to use local library."""
        new_children = []

        for i, child in enumerate(expr.children):
            if i == 0 and isinstance(child, str):
                # First child is the lib_id
                new_ref = self.footprint_map.get(str(child), str(child))
                new_ref = _preserve_quoting(child, new_ref)
                new_children.append(new_ref)
            elif isinstance(child, SExpr):
                if child.name == "model":
                    # Update 3D model path
                    new_children.append(self._transform_model(child))
                elif child.name == "property":
                    # Update property references
                    new_children.append(self._transform_property(child))
                else:
                    # Recursively transform other children
                    new_children.append(self._transform_pcb_expr(child))
            else:
                new_children.append(child)

        return SExpr(name="footprint", children=new_children)

    def _transform_model(self, expr: SExpr) -> SExpr:
        """Transform a 3D model reference to use local path."""
        if not expr.children:
            return expr

        first_child = expr.children[0]
        if isinstance(first_child, str):
            # Update model path
            new_path = self.model_map.get(str(first_child), str(first_child))
            new_path = _preserve_quoting(first_child, new_path)
            new_children = [new_path] + list(expr.children[1:])
            return SExpr(name="model", children=new_children)

        return expr

    def transform_footprint_file(self, path: Path) -> SExpr:
        """Transform a footprint file to use local 3D model paths.

        Args:
            path: Path to the footprint file

        Returns:
            Transformed S-expression
        """
        tree = parse_file(path)
        return self._transform_footprint_expr(tree)

    def _transform_footprint_expr(self, expr: SExpr) -> SExpr:
        """Recursively transform footprint expressions."""
        if expr.name == "model":
            return self._transform_model(expr)

        # Recursively process children
        new_children = []
        for child in expr.children:
            if isinstance(child, SExpr):
                new_children.append(self._transform_footprint_expr(child))
            else:
                new_children.append(child)

        return SExpr(name=expr.name, children=new_children)

    def rename_footprint(self, expr: SExpr, new_name: str) -> SExpr:
        """Rename a footprint in its S-expression.

        Args:
            expr: The footprint S-expression
            new_name: The new footprint name

        Returns:
            S-expression with updated name
        """
        new_children = []

        for i, child in enumerate(expr.children):
            if i == 0 and isinstance(child, str):
                # First child is the footprint name - preserve quoting
                new_name_quoted = _preserve_quoting(child, new_name)
                new_children.append(new_name_quoted)
            elif isinstance(child, SExpr):
                new_children.append(self._transform_footprint_expr(child))
            else:
                new_children.append(child)

        return SExpr(name="footprint", children=new_children)

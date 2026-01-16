"""Parser for KiCad schematic files (.kicad_sch).

Extracts symbol references, sheet references (for hierarchical designs),
and footprint associations from schematic files.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Union

from .sexpr import SExpr, parse_file


@dataclass
class SymbolInstance:
    """A symbol instance placed in the schematic."""

    lib_id: str  # Format: "LibraryName:SymbolName"
    uuid: str
    reference: str  # e.g., "R1", "U2"
    value: str
    footprint: str  # Format: "LibraryName:FootprintName" or empty
    unit: int = 1

    @property
    def lib_name(self) -> str:
        """Extract library name from lib_id."""
        if ":" in self.lib_id:
            return self.lib_id.split(":")[0]
        return ""

    @property
    def symbol_name(self) -> str:
        """Extract symbol name from lib_id."""
        if ":" in self.lib_id:
            return self.lib_id.split(":", 1)[1]
        return self.lib_id


@dataclass
class SheetInstance:
    """A hierarchical sheet reference."""

    name: str
    file_path: str  # Relative path to the sheet file
    uuid: str


class SchematicParser:
    """Parser for .kicad_sch schematic files."""

    def __init__(self, path: Union[str, Path]):
        self.path = Path(path)
        self.tree: SExpr = None
        self._symbols: list[SymbolInstance] = None
        self._sheets: list[SheetInstance] = None

    def parse(self) -> "SchematicParser":
        """Parse the schematic file."""
        self.tree = parse_file(self.path)
        return self

    @property
    def symbols(self) -> list[SymbolInstance]:
        """Get all symbol instances in the schematic."""
        if self._symbols is None:
            self._symbols = self._extract_symbols()
        return self._symbols

    @property
    def sheets(self) -> list[SheetInstance]:
        """Get all hierarchical sheet references."""
        if self._sheets is None:
            self._sheets = self._extract_sheets()
        return self._sheets

    def _extract_symbols(self) -> list[SymbolInstance]:
        """Extract all symbol instances from the schematic."""
        symbols = []

        for sym_expr in self.tree.get_all("symbol"):
            lib_id = ""
            uuid = ""
            reference = ""
            value = ""
            footprint = ""
            unit = 1

            # Get lib_id from the symbol expression
            lib_id_node = sym_expr["lib_id"]
            if lib_id_node and lib_id_node.children:
                lib_id = lib_id_node.children[0]

            # Skip power symbols if they're built-in
            if lib_id.startswith("power:"):
                # Still include them, they may need to be localized
                pass

            # Get uuid
            uuid_node = sym_expr["uuid"]
            if uuid_node and uuid_node.children:
                uuid = uuid_node.children[0]

            # Get unit
            unit_node = sym_expr["unit"]
            if unit_node and unit_node.children:
                try:
                    unit = int(unit_node.children[0])
                except (ValueError, TypeError):
                    unit = 1

            # Get properties (reference, value, footprint)
            for prop in sym_expr.get_all("property"):
                if prop.children:
                    prop_name = prop.children[0] if prop.children else ""
                    prop_value = prop.children[1] if len(prop.children) > 1 else ""

                    if prop_name == "Reference":
                        reference = prop_value
                    elif prop_name == "Value":
                        value = prop_value
                    elif prop_name == "Footprint":
                        footprint = prop_value

            if lib_id:  # Only add if we have a valid lib_id
                symbols.append(
                    SymbolInstance(
                        lib_id=lib_id,
                        uuid=uuid,
                        reference=reference,
                        value=value,
                        footprint=footprint,
                        unit=unit,
                    )
                )

        return symbols

    def _extract_sheets(self) -> list[SheetInstance]:
        """Extract all hierarchical sheet references."""
        sheets = []

        for sheet_expr in self.tree.get_all("sheet"):
            name = ""
            file_path = ""
            uuid = ""

            # Get uuid
            uuid_node = sheet_expr["uuid"]
            if uuid_node and uuid_node.children:
                uuid = uuid_node.children[0]

            # Get properties
            for prop in sheet_expr.get_all("property"):
                if prop.children:
                    prop_name = prop.children[0] if prop.children else ""
                    prop_value = prop.children[1] if len(prop.children) > 1 else ""

                    if prop_name == "Sheetname":
                        name = prop_value
                    elif prop_name == "Sheetfile":
                        file_path = prop_value

            if file_path:  # Only add if we have a valid file path
                sheets.append(
                    SheetInstance(name=name, file_path=file_path, uuid=uuid)
                )

        return sheets

    def get_unique_symbol_refs(self) -> set[str]:
        """Get unique symbol library references (LibName:SymbolName)."""
        return {s.lib_id for s in self.symbols}

    def get_unique_footprint_refs(self) -> set[str]:
        """Get unique footprint references from symbols."""
        return {s.footprint for s in self.symbols if s.footprint}

    def get_all_sheet_files(self) -> list[Path]:
        """Get paths to all hierarchical sheet files, resolved relative to this schematic."""
        base_dir = self.path.parent
        return [base_dir / sheet.file_path for sheet in self.sheets]

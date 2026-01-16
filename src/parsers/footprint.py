"""Parser for KiCad footprint files (.kicad_mod).

Extracts footprint definitions and 3D model references from footprint library files.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Union

from .sexpr import SExpr, parse_file


@dataclass
class Model3DRef:
    """A 3D model reference within a footprint."""

    path: str  # May contain variables like ${KICAD9_3DMODEL_DIR}
    offset: tuple[float, float, float] = (0.0, 0.0, 0.0)
    scale: tuple[float, float, float] = (1.0, 1.0, 1.0)
    rotate: tuple[float, float, float] = (0.0, 0.0, 0.0)
    raw_expr: SExpr = None


@dataclass
class FootprintDefinition:
    """A footprint definition from a library."""

    name: str
    description: str
    tags: str
    models: list[Model3DRef]
    raw_expr: SExpr


class FootprintParser:
    """Parser for .kicad_mod footprint files."""

    def __init__(self, path: Union[str, Path]):
        self.path = Path(path)
        self.tree: SExpr = None
        self._footprint: FootprintDefinition = None

    def parse(self) -> "FootprintParser":
        """Parse the footprint file."""
        self.tree = parse_file(self.path)
        return self

    @property
    def footprint(self) -> FootprintDefinition:
        """Get the footprint definition."""
        if self._footprint is None:
            self._footprint = self._extract_footprint()
        return self._footprint

    def _extract_footprint(self) -> FootprintDefinition:
        """Extract the footprint definition from the file."""
        if self.tree.name != "footprint":
            raise ValueError(f"Expected 'footprint' root, got '{self.tree.name}'")

        # First child is the footprint name
        name = ""
        if self.tree.children and isinstance(self.tree.children[0], str):
            name = self.tree.children[0]

        # Extract description
        description = ""
        descr_node = self.tree["descr"]
        if descr_node and descr_node.children:
            description = descr_node.children[0]

        # Extract tags
        tags = ""
        tags_node = self.tree["tags"]
        if tags_node and tags_node.children:
            tags = tags_node.children[0]

        # Extract 3D models
        models = self._extract_models()

        return FootprintDefinition(
            name=name,
            description=description,
            tags=tags,
            models=models,
            raw_expr=self.tree,
        )

    def _extract_models(self) -> list[Model3DRef]:
        """Extract all 3D model references from the footprint."""
        models = []

        for model_expr in self.tree.get_all("model"):
            if not model_expr.children:
                continue

            # First child is the model path
            path = model_expr.children[0]
            if isinstance(path, SExpr):
                continue

            offset = (0.0, 0.0, 0.0)
            scale = (1.0, 1.0, 1.0)
            rotate = (0.0, 0.0, 0.0)

            # Parse offset
            offset_node = model_expr["offset"]
            if offset_node:
                xyz_node = offset_node["xyz"]
                if xyz_node and len(xyz_node.children) >= 3:
                    try:
                        offset = (
                            float(xyz_node.children[0]),
                            float(xyz_node.children[1]),
                            float(xyz_node.children[2]),
                        )
                    except (ValueError, TypeError):
                        pass

            # Parse scale
            scale_node = model_expr["scale"]
            if scale_node:
                xyz_node = scale_node["xyz"]
                if xyz_node and len(xyz_node.children) >= 3:
                    try:
                        scale = (
                            float(xyz_node.children[0]),
                            float(xyz_node.children[1]),
                            float(xyz_node.children[2]),
                        )
                    except (ValueError, TypeError):
                        pass

            # Parse rotate
            rotate_node = model_expr["rotate"]
            if rotate_node:
                xyz_node = rotate_node["xyz"]
                if xyz_node and len(xyz_node.children) >= 3:
                    try:
                        rotate = (
                            float(xyz_node.children[0]),
                            float(xyz_node.children[1]),
                            float(xyz_node.children[2]),
                        )
                    except (ValueError, TypeError):
                        pass

            models.append(
                Model3DRef(
                    path=path,
                    offset=offset,
                    scale=scale,
                    rotate=rotate,
                    raw_expr=model_expr,
                )
            )

        return models

    def get_3d_model_paths(self) -> list[str]:
        """Get all 3D model paths referenced by this footprint."""
        return [model.path for model in self.footprint.models]

    def update_model_paths(self, path_map: dict[str, str]) -> SExpr:
        """Create a new footprint expression with updated model paths.

        Args:
            path_map: Mapping from old paths to new paths

        Returns:
            New footprint S-expression with updated paths
        """
        return self._update_expr_models(self.tree, path_map)

    def _update_expr_models(self, expr: SExpr, path_map: dict[str, str]) -> SExpr:
        """Recursively update model paths in an S-expression."""
        if expr.name == "model":
            # Update the model path
            if expr.children and isinstance(expr.children[0], str):
                old_path = expr.children[0]
                new_path = path_map.get(old_path, old_path)
                new_children = [new_path] + list(expr.children[1:])
                return SExpr(name="model", children=new_children)
            return expr

        # Recursively process children
        new_children = []
        for child in expr.children:
            if isinstance(child, SExpr):
                new_children.append(self._update_expr_models(child, path_map))
            else:
                new_children.append(child)

        return SExpr(name=expr.name, children=new_children)

    def rename_footprint(self, new_name: str) -> SExpr:
        """Create a new footprint expression with an updated name.

        Args:
            new_name: The new footprint name

        Returns:
            New footprint S-expression with updated name
        """
        new_children = []
        for i, child in enumerate(self.tree.children):
            if i == 0 and isinstance(child, str):
                new_children.append(new_name)
            else:
                new_children.append(child)

        return SExpr(name="footprint", children=new_children)

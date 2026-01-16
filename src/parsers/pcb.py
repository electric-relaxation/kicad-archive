"""Parser for KiCad PCB files (.kicad_pcb).

Extracts footprint references and 3D model paths from PCB layout files.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Union

from .sexpr import SExpr, parse_file


@dataclass
class FootprintInstance:
    """A footprint instance placed on the PCB."""

    lib_id: str  # Format: "LibraryName:FootprintName"
    reference: str  # e.g., "R1", "U2"
    value: str
    uuid: str
    layer: str  # e.g., "F.Cu", "B.Cu"
    position: tuple[float, float, float] = (0.0, 0.0, 0.0)  # x, y, rotation

    @property
    def lib_name(self) -> str:
        """Extract library name from lib_id."""
        if ":" in self.lib_id:
            return self.lib_id.split(":")[0]
        return ""

    @property
    def footprint_name(self) -> str:
        """Extract footprint name from lib_id."""
        if ":" in self.lib_id:
            return self.lib_id.split(":", 1)[1]
        return self.lib_id


@dataclass
class Model3D:
    """A 3D model reference within a footprint."""

    path: str  # May contain variables like ${KICAD9_3DMODEL_DIR}
    offset: tuple[float, float, float] = (0.0, 0.0, 0.0)
    scale: tuple[float, float, float] = (1.0, 1.0, 1.0)
    rotate: tuple[float, float, float] = (0.0, 0.0, 0.0)


class PCBParser:
    """Parser for .kicad_pcb PCB layout files."""

    def __init__(self, path: Union[str, Path]):
        self.path = Path(path)
        self.tree: SExpr = None
        self._footprints: list[FootprintInstance] = None

    def parse(self) -> "PCBParser":
        """Parse the PCB file."""
        self.tree = parse_file(self.path)
        return self

    @property
    def footprints(self) -> list[FootprintInstance]:
        """Get all footprint instances on the PCB."""
        if self._footprints is None:
            self._footprints = self._extract_footprints()
        return self._footprints

    def _extract_footprints(self) -> list[FootprintInstance]:
        """Extract all footprint instances from the PCB."""
        footprints = []

        for fp_expr in self.tree.get_all("footprint"):
            # First child is the lib_id
            lib_id = fp_expr.children[0] if fp_expr.children else ""
            if isinstance(lib_id, SExpr):
                lib_id = ""

            uuid = ""
            reference = ""
            value = ""
            layer = ""
            position = (0.0, 0.0, 0.0)

            # Get layer
            layer_node = fp_expr["layer"]
            if layer_node and layer_node.children:
                layer = layer_node.children[0]

            # Get uuid
            uuid_node = fp_expr["uuid"]
            if uuid_node and uuid_node.children:
                uuid = uuid_node.children[0]

            # Get position (at x y [angle])
            at_node = fp_expr["at"]
            if at_node and len(at_node.children) >= 2:
                try:
                    x = float(at_node.children[0])
                    y = float(at_node.children[1])
                    angle = float(at_node.children[2]) if len(at_node.children) > 2 else 0.0
                    position = (x, y, angle)
                except (ValueError, TypeError):
                    pass

            # Get properties (reference, value)
            for prop in fp_expr.get_all("property"):
                if prop.children:
                    prop_name = prop.children[0] if prop.children else ""
                    prop_value = prop.children[1] if len(prop.children) > 1 else ""

                    if prop_name == "Reference":
                        reference = prop_value
                    elif prop_name == "Value":
                        value = prop_value

            # Also check fp_text for reference and value (older format)
            for fp_text in fp_expr.get_all("fp_text"):
                if fp_text.children:
                    text_type = fp_text.children[0]
                    text_value = fp_text.children[1] if len(fp_text.children) > 1 else ""

                    if text_type == "reference" and not reference:
                        reference = text_value
                    elif text_type == "value" and not value:
                        value = text_value

            if lib_id:  # Only add if we have a valid lib_id
                footprints.append(
                    FootprintInstance(
                        lib_id=lib_id,
                        reference=reference,
                        value=value,
                        uuid=uuid,
                        layer=layer,
                        position=position,
                    )
                )

        return footprints

    def get_unique_footprint_refs(self) -> set[str]:
        """Get unique footprint library references (LibName:FootprintName)."""
        return {fp.lib_id for fp in self.footprints}

    def get_3d_models_for_footprint(self, fp_expr: SExpr) -> list[Model3D]:
        """Extract 3D model references from a footprint expression."""
        models = []

        for model_expr in fp_expr.get_all("model"):
            if not model_expr.children:
                continue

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

            models.append(Model3D(path=path, offset=offset, scale=scale, rotate=rotate))

        return models

    def get_all_3d_model_paths(self) -> set[str]:
        """Get all unique 3D model paths referenced in the PCB."""
        paths = set()

        for fp_expr in self.tree.get_all("footprint"):
            for model in self.get_3d_models_for_footprint(fp_expr):
                paths.add(model.path)

        return paths

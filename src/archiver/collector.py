"""Component collector for KiCad projects."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Set

from ..parsers.schematic import SchematicParser, SymbolInstance
from ..parsers.pcb import PCBParser, FootprintInstance


@dataclass
class CollectedComponents:
    """All components collected from a project."""
    symbols: Dict[str, List[SymbolInstance]] = field(default_factory=dict)
    footprints: Dict[str, List[FootprintInstance]] = field(default_factory=dict)
    schematic_files: List[Path] = field(default_factory=list)
    pcb_file: Optional[Path] = None

    @property
    def unique_symbol_refs(self) -> Set[str]:
        return set(self.symbols.keys())

    @property
    def unique_footprint_refs(self) -> Set[str]:
        return set(self.footprints.keys())

    @property
    def symbol_count(self) -> int:
        return sum(len(instances) for instances in self.symbols.values())

    @property
    def footprint_count(self) -> int:
        return sum(len(instances) for instances in self.footprints.values())


class ComponentCollector:
    """Collects all components used in a KiCad project."""

    def __init__(self, progress_callback: Callable[[str], None] = None):
        self.progress_callback = progress_callback or (lambda x: None)
        self._processed_schematics: Set[Path] = set()

    def collect(self, project_dir: Path) -> CollectedComponents:
        result = CollectedComponents()
        self._processed_schematics.clear()

        root_sch = self._find_root_schematic(project_dir)
        if root_sch:
            self.progress_callback(f"Processing schematic: {root_sch.name}")
            self._collect_from_schematic(root_sch, result)

        pcb_file = self._find_pcb_file(project_dir)
        if pcb_file:
            self.progress_callback(f"Processing PCB: {pcb_file.name}")
            self._collect_from_pcb(pcb_file, result)

        return result

    def _find_root_schematic(self, project_dir: Path) -> Optional[Path]:
        pro_files = list(project_dir.glob("*.kicad_pro"))
        if pro_files:
            project_name = pro_files[0].stem
            sch_file = project_dir / f"{project_name}.kicad_sch"
            if sch_file.exists():
                return sch_file

        sch_files = list(project_dir.glob("*.kicad_sch"))
        if sch_files:
            return sch_files[0]

        return None

    def _find_pcb_file(self, project_dir: Path) -> Optional[Path]:
        pro_files = list(project_dir.glob("*.kicad_pro"))
        if pro_files:
            project_name = pro_files[0].stem
            pcb_file = project_dir / f"{project_name}.kicad_pcb"
            if pcb_file.exists():
                return pcb_file

        pcb_files = list(project_dir.glob("*.kicad_pcb"))
        if pcb_files:
            return pcb_files[0]

        return None

    def _collect_from_schematic(self, sch_path: Path, result: CollectedComponents):
        sch_path = sch_path.resolve()
        if sch_path in self._processed_schematics:
            return
        self._processed_schematics.add(sch_path)

        if not sch_path.exists():
            return

        try:
            parser = SchematicParser(sch_path).parse()
        except Exception as e:
            self.progress_callback(f"Warning: Failed to parse {sch_path}: {e}")
            return

        result.schematic_files.append(sch_path)

        for symbol in parser.symbols:
            if symbol.lib_id not in result.symbols:
                result.symbols[symbol.lib_id] = []
            result.symbols[symbol.lib_id].append(symbol)

        for sheet_path in parser.get_all_sheet_files():
            self.progress_callback(f"Processing sheet: {sheet_path.name}")
            self._collect_from_schematic(sheet_path, result)

    def _collect_from_pcb(self, pcb_path: Path, result: CollectedComponents):
        if not pcb_path.exists():
            return

        try:
            parser = PCBParser(pcb_path).parse()
        except Exception as e:
            self.progress_callback(f"Warning: Failed to parse {pcb_path}: {e}")
            return

        result.pcb_file = pcb_path

        for footprint in parser.footprints:
            if footprint.lib_id not in result.footprints:
                result.footprints[footprint.lib_id] = []
            result.footprints[footprint.lib_id].append(footprint)

    def collect_footprints_from_schematics(self, result: CollectedComponents) -> Set[str]:
        footprint_refs = set()

        for instances in result.symbols.values():
            for symbol in instances:
                if symbol.footprint:
                    footprint_refs.add(symbol.footprint)

        return footprint_refs

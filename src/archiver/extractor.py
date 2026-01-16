"""Component extractor for KiCad projects."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Set

from ..parsers.sexpr import SExpr
from ..parsers.symbol_lib import SymbolLibParser, SymbolDefinition
from ..parsers.footprint import FootprintParser, FootprintDefinition
from ..parsers.lib_table import LibraryEntry, load_combined_lib_table
from ..utils.paths import PathResolver, find_related_3d_models


@dataclass
class ExtractedSymbol:
    """A symbol extracted from its source library."""
    original_lib_id: str
    new_name: str
    definition: SymbolDefinition
    source_library: str


@dataclass
class ExtractedFootprint:
    """A footprint extracted from its source library."""
    original_lib_id: str
    new_name: str
    definition: FootprintDefinition
    source_path: Path
    model_paths: List[str] = field(default_factory=list)


@dataclass
class ExtractedModel:
    """A 3D model to be copied to the archive."""
    original_path: str
    resolved_path: Path
    new_path: str
    related_files: List[Path] = field(default_factory=list)


@dataclass
class ExtractionResult:
    """Results of the extraction process."""
    symbols: List[ExtractedSymbol] = field(default_factory=list)
    footprints: List[ExtractedFootprint] = field(default_factory=list)
    models: List[ExtractedModel] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    symbol_name_map: Dict[str, str] = field(default_factory=dict)
    footprint_name_map: Dict[str, str] = field(default_factory=dict)
    model_path_map: Dict[str, str] = field(default_factory=dict)


class ComponentExtractor:
    """Extracts components from source libraries."""

    def __init__(self, path_resolver: PathResolver, progress_callback: Callable[[str], None] = None):
        self.path_resolver = path_resolver
        self.progress_callback = progress_callback or (lambda x: None)
        self._symbol_lib_cache: Dict[str, SymbolLibParser] = {}
        self._footprint_cache: Dict[str, FootprintParser] = {}
        self._symbol_lib_entries: Dict[str, LibraryEntry] = {}
        self._footprint_lib_entries: Dict[str, LibraryEntry] = {}

    def load_library_tables(
        self,
        global_sym_lib: Optional[Path],
        project_sym_lib: Optional[Path],
        global_fp_lib: Optional[Path],
        project_fp_lib: Optional[Path],
    ):
        sym_entries = load_combined_lib_table(global_sym_lib, project_sym_lib)
        self._symbol_lib_entries = {e.name: e for e in sym_entries}

        fp_entries = load_combined_lib_table(global_fp_lib, project_fp_lib)
        self._footprint_lib_entries = {e.name: e for e in fp_entries}

    def extract(self, symbol_refs: Set[str], footprint_refs: Set[str]) -> ExtractionResult:
        result = ExtractionResult()

        for ref in symbol_refs:
            self._extract_symbol(ref, result)

        for ref in footprint_refs:
            self._extract_footprint(ref, result)

        self._extract_models(result)

        return result

    def _extract_symbol(self, lib_id: str, result: ExtractionResult):
        if ":" not in lib_id:
            result.warnings.append(f"Invalid symbol reference: {lib_id}")
            return

        lib_name, symbol_name = lib_id.split(":", 1)

        lib_entry = self._symbol_lib_entries.get(lib_name)
        if not lib_entry:
            result.warnings.append(f"Symbol library not found: {lib_name}")
            return

        lib_path = self.path_resolver.resolve(lib_entry.uri)
        if not lib_path or not lib_path.exists():
            result.warnings.append(f"Symbol library file not found: {lib_entry.uri}")
            return

        try:
            parser = self._get_symbol_lib(lib_path)
        except Exception as e:
            result.warnings.append(f"Failed to parse symbol library {lib_path}: {e}")
            return

        symbol_def = parser.get_symbol(symbol_name)
        if not symbol_def:
            result.warnings.append(f"Symbol not found: {lib_id}")
            return

        new_name = f"{lib_name}_{symbol_name}"

        result.symbols.append(ExtractedSymbol(
            original_lib_id=lib_id,
            new_name=new_name,
            definition=symbol_def,
            source_library=lib_name,
        ))
        result.symbol_name_map[lib_id] = f"archive:{new_name}"

        if symbol_def.extends:
            parent_lib_id = f"{lib_name}:{symbol_def.extends}"
            if parent_lib_id not in result.symbol_name_map:
                self._extract_symbol(parent_lib_id, result)

        self.progress_callback(f"Extracted symbol: {lib_id}")

    def _extract_footprint(self, lib_id: str, result: ExtractionResult):
        if ":" not in lib_id:
            result.warnings.append(f"Invalid footprint reference: {lib_id}")
            return

        lib_name, fp_name = lib_id.split(":", 1)

        lib_entry = self._footprint_lib_entries.get(lib_name)
        if not lib_entry:
            result.warnings.append(f"Footprint library not found: {lib_name}")
            return

        lib_path = self.path_resolver.resolve(lib_entry.uri)
        if not lib_path or not lib_path.exists():
            result.warnings.append(f"Footprint library not found: {lib_entry.uri}")
            return

        fp_path = lib_path / f"{fp_name}.kicad_mod"
        if not fp_path.exists():
            result.warnings.append(f"Footprint file not found: {fp_path}")
            return

        try:
            parser = FootprintParser(fp_path).parse()
        except Exception as e:
            result.warnings.append(f"Failed to parse footprint {fp_path}: {e}")
            return

        new_name = f"{lib_name}_{fp_name}"

        result.footprints.append(ExtractedFootprint(
            original_lib_id=lib_id,
            new_name=new_name,
            definition=parser.footprint,
            source_path=fp_path,
            model_paths=parser.get_3d_model_paths(),
        ))
        result.footprint_name_map[lib_id] = f"archive:{new_name}"

        self.progress_callback(f"Extracted footprint: {lib_id}")

    def _extract_models(self, result: ExtractionResult):
        seen_paths: Set[str] = set()

        for fp in result.footprints:
            for model_path in fp.model_paths:
                if model_path in seen_paths:
                    continue
                seen_paths.add(model_path)

                # Skip embedded models (kicad-embed:// URLs)
                # These are stored inside the footprint file and don't need copying
                if model_path.startswith("kicad-embed://"):
                    self.progress_callback(f"Skipping embedded model: {model_path}")
                    # Keep the path as-is in the map so references are preserved
                    result.model_path_map[model_path] = model_path
                    continue

                resolved = self.path_resolver.resolve(model_path)
                if not resolved or not resolved.exists():
                    result.warnings.append(f"3D model not found: {model_path}")
                    continue

                related = find_related_3d_models(resolved)
                new_name = resolved.name
                new_path = f"${{KIPRJMOD}}/3dmodels/{new_name}"

                result.models.append(ExtractedModel(
                    original_path=model_path,
                    resolved_path=resolved,
                    new_path=new_path,
                    related_files=related,
                ))
                result.model_path_map[model_path] = new_path

                self.progress_callback(f"Found 3D model: {resolved.name}")

    def _get_symbol_lib(self, path: Path) -> SymbolLibParser:
        path_str = str(path)
        if path_str not in self._symbol_lib_cache:
            self._symbol_lib_cache[path_str] = SymbolLibParser(path).parse()
        return self._symbol_lib_cache[path_str]

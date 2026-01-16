"""Main orchestration class for KiCad project archiving."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional

from ..utils.paths import PathResolver
from ..utils.config import KiCadConfig, detect_kicad_version
from .collector import ComponentCollector, CollectedComponents
from .extractor import ComponentExtractor, ExtractionResult
from .transformer import ReferenceTransformer
from .writer import ArchiveWriter


@dataclass
class ArchiveResult:
    """Result of an archive operation."""
    success: bool
    archive_path: Optional[Path]
    symbol_count: int = 0
    footprint_count: int = 0
    model_count: int = 0
    warnings: List[str] = field(default_factory=list)
    error: Optional[str] = None


class ProjectArchiver:
    """Main class for archiving KiCad projects."""

    def __init__(self, progress_callback: Callable[[str], None] = None):
        self.progress_callback = progress_callback or (lambda x: None)

    def archive(
        self,
        project_path: Path,
        output_dir: Optional[Path] = None,
        dry_run: bool = False,
    ) -> ArchiveResult:
        try:
            project_path = Path(project_path).resolve()
            if project_path.is_file():
                project_dir = project_path.parent
                project_name = project_path.stem
            else:
                project_dir = project_path
                pro_files = list(project_dir.glob("*.kicad_pro"))
                if pro_files:
                    project_name = pro_files[0].stem
                else:
                    project_name = project_dir.name

            self.progress_callback(f"Archiving project: {project_name}")

            if output_dir is None:
                output_dir = self._get_archive_path(project_dir, project_name)
            else:
                output_dir = Path(output_dir).resolve()

            if dry_run:
                self.progress_callback("DRY RUN - no files will be written")

            kicad_version = detect_kicad_version(project_dir)
            config = KiCadConfig(kicad_version)
            path_resolver = PathResolver(
                project_dir=project_dir,
                env_vars=config.get_env_vars(),
            )

            # Phase 1: Collect components
            self.progress_callback("Collecting components...")
            collector = ComponentCollector(progress_callback=self.progress_callback)
            collected = collector.collect(project_dir)

            all_footprint_refs = collected.unique_footprint_refs.copy()
            all_footprint_refs.update(collector.collect_footprints_from_schematics(collected))

            self.progress_callback(
                f"Found {len(collected.unique_symbol_refs)} symbols, "
                f"{len(all_footprint_refs)} footprints"
            )

            # Phase 2: Extract components
            self.progress_callback("Extracting components...")
            extractor = ComponentExtractor(
                path_resolver=path_resolver,
                progress_callback=self.progress_callback,
            )
            extractor.load_library_tables(
                global_sym_lib=config.global_sym_lib_table,
                project_sym_lib=project_dir / "sym-lib-table",
                global_fp_lib=config.global_fp_lib_table,
                project_fp_lib=project_dir / "fp-lib-table",
            )

            extraction = extractor.extract(
                symbol_refs=collected.unique_symbol_refs,
                footprint_refs=all_footprint_refs,
            )

            self.progress_callback(
                f"Extracted {len(extraction.symbols)} symbols, "
                f"{len(extraction.footprints)} footprints, "
                f"{len(extraction.models)} 3D models"
            )

            if dry_run:
                return ArchiveResult(
                    success=True,
                    archive_path=output_dir,
                    symbol_count=len(extraction.symbols),
                    footprint_count=len(extraction.footprints),
                    model_count=len(extraction.models),
                    warnings=extraction.warnings,
                )

            # Phase 3: Transform references
            self.progress_callback("Transforming references...")
            transformer = ReferenceTransformer(
                symbol_map=extraction.symbol_name_map,
                footprint_map=extraction.footprint_name_map,
                model_map=extraction.model_path_map,
            )

            # Phase 4: Write archive
            self.progress_callback("Writing archive...")
            writer = ArchiveWriter(
                archive_dir=output_dir,
                progress_callback=self.progress_callback,
            )

            writer.create_archive_structure()
            writer.write_symbol_library(extraction.symbols, extraction.symbol_name_map)
            writer.write_footprint_library(extraction.footprints, transformer)
            writer.write_3d_models(extraction)
            writer.write_library_tables()
            writer.copy_project_files(
                source_dir=project_dir,
                transformer=transformer,
                schematic_files=collected.schematic_files,
                pcb_file=collected.pcb_file,
            )
            writer.write_log(extraction.warnings)

            self.progress_callback(f"Archive complete: {output_dir}")

            return ArchiveResult(
                success=True,
                archive_path=output_dir,
                symbol_count=len(extraction.symbols),
                footprint_count=len(extraction.footprints),
                model_count=len(extraction.models),
                warnings=extraction.warnings,
            )

        except Exception as e:
            import traceback
            return ArchiveResult(
                success=False,
                archive_path=None,
                error=f"{str(e)}\n\n{traceback.format_exc()}",
            )

    def _get_archive_path(self, project_dir: Path, project_name: str) -> Path:
        parent = project_dir.parent
        base_name = f"{project_name}-archive"

        archive_path = parent / base_name
        if not archive_path.exists():
            return archive_path

        counter = 2
        while True:
            archive_path = parent / f"{base_name}-{counter}"
            if not archive_path.exists():
                return archive_path
            counter += 1

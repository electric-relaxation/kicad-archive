"""Archive writer for KiCad projects."""

import shutil
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional

from ..parsers.sexpr import SExpr, QuotedString
from ..parsers.lib_table import LibraryEntry, LibTableParser
from .extractor import ExtractionResult, ExtractedSymbol, ExtractedFootprint
from .transformer import ReferenceTransformer


class ArchiveWriter:
    """Writes archive files to disk."""

    def __init__(self, archive_dir: Path, progress_callback: Callable[[str], None] = None):
        self.archive_dir = archive_dir
        self.progress_callback = progress_callback or (lambda x: None)
        self.log_entries: List[str] = []

    def _log(self, message: str):
        self.log_entries.append(message)
        self.progress_callback(message)

    def create_archive_structure(self):
        self.archive_dir.mkdir(parents=True, exist_ok=True)
        (self.archive_dir / "footprints.pretty").mkdir(exist_ok=True)
        (self.archive_dir / "3dmodels").mkdir(exist_ok=True)
        self._log(f"Created archive directory: {self.archive_dir}")

    def write_symbol_library(self, symbols: List[ExtractedSymbol], name_map: Dict[str, str]):
        if not symbols:
            self._log("No symbols to write")
            return

        lib_expr = SExpr(
            name="kicad_symbol_lib",
            children=[
                SExpr(name="version", children=[QuotedString("20231120")]),
                SExpr(name="generator", children=[QuotedString("kicad_archive")]),
                SExpr(name="generator_version", children=[QuotedString("1.0")]),
            ],
        )

        added = set()
        for sym in symbols:
            if sym.new_name in added:
                continue
            added.add(sym.new_name)

            sym_expr = self._rename_symbol_expr(sym.definition.raw_expr, sym.new_name, name_map)
            lib_expr.children.append(sym_expr)

        lib_path = self.archive_dir / "symbols.kicad_sym"
        lib_path.write_text(lib_expr.to_string(), encoding="utf-8")
        self._log(f"Wrote symbol library: {lib_path.name} ({len(added)} symbols)")

    def _rename_symbol_expr(self, expr: SExpr, new_name: str, name_map: Dict[str, str]) -> SExpr:
        new_children = []

        for i, child in enumerate(expr.children):
            if i == 0 and isinstance(child, str):
                # Preserve quoting when renaming
                if isinstance(child, QuotedString):
                    new_children.append(QuotedString(new_name))
                else:
                    new_children.append(new_name)
            elif isinstance(child, SExpr):
                if child.name == "extends" and child.children:
                    old_parent = child.children[0]
                    for old_ref, new_ref in name_map.items():
                        if old_ref.endswith(f":{str(old_parent)}"):
                            new_parent = new_ref.split(":")[-1]
                            # Preserve quoting for extends value
                            if isinstance(old_parent, QuotedString):
                                new_children.append(SExpr(name="extends", children=[QuotedString(new_parent)]))
                            else:
                                new_children.append(SExpr(name="extends", children=[new_parent]))
                            break
                    else:
                        new_children.append(child)
                else:
                    new_children.append(child)
            else:
                new_children.append(child)

        return SExpr(name="symbol", children=new_children)

    def write_footprint_library(self, footprints: List[ExtractedFootprint], transformer: ReferenceTransformer):
        if not footprints:
            self._log("No footprints to write")
            return

        fp_dir = self.archive_dir / "footprints.pretty"
        count = 0

        for fp in footprints:
            transformed = transformer.transform_footprint_file(fp.source_path)
            renamed = transformer.rename_footprint(transformed, fp.new_name)

            fp_path = fp_dir / f"{fp.new_name}.kicad_mod"
            fp_path.write_text(renamed.to_string(), encoding="utf-8")
            count += 1

        self._log(f"Wrote footprint library: footprints.pretty ({count} footprints)")

    def write_3d_models(self, extraction_result: ExtractionResult):
        if not extraction_result.models:
            self._log("No 3D models to copy")
            return

        models_dir = self.archive_dir / "3dmodels"
        count = 0

        for model in extraction_result.models:
            for file_path in model.related_files:
                if file_path.exists():
                    dest = models_dir / file_path.name
                    if not dest.exists():
                        shutil.copy2(file_path, dest)
                        count += 1

        self._log(f"Copied 3D models: {count} files")

    def write_library_tables(self):
        sym_entry = LibraryEntry(
            name="archive",
            lib_type="KiCad",
            uri="${KIPRJMOD}/symbols.kicad_sym",
            options="",
            descr="Project archive symbol library",
        )
        sym_table = LibTableParser.create_symbol_lib_table([sym_entry])
        sym_path = self.archive_dir / "sym-lib-table"
        sym_path.write_text(sym_table.to_string(), encoding="utf-8")

        fp_entry = LibraryEntry(
            name="archive",
            lib_type="KiCad",
            uri="${KIPRJMOD}/footprints.pretty",
            options="",
            descr="Project archive footprint library",
        )
        fp_table = LibTableParser.create_footprint_lib_table([fp_entry])
        fp_path = self.archive_dir / "fp-lib-table"
        fp_path.write_text(fp_table.to_string(), encoding="utf-8")

        self._log("Wrote library tables")

    def copy_project_files(
        self,
        source_dir: Path,
        transformer: ReferenceTransformer,
        schematic_files: List[Path],
        pcb_file: Optional[Path],
    ):
        for sch_path in schematic_files:
            if sch_path.exists():
                transformed = transformer.transform_schematic(sch_path)
                rel_path = sch_path.relative_to(source_dir)
                dest_path = self.archive_dir / rel_path
                dest_path.parent.mkdir(parents=True, exist_ok=True)
                dest_path.write_text(transformed.to_string(), encoding="utf-8")
                self._log(f"Copied schematic: {rel_path}")

        if pcb_file and pcb_file.exists():
            transformed = transformer.transform_pcb(pcb_file)
            rel_path = pcb_file.relative_to(source_dir)
            dest_path = self.archive_dir / rel_path
            dest_path.write_text(transformed.to_string(), encoding="utf-8")
            self._log(f"Copied PCB: {rel_path}")

        self._copy_other_files(source_dir)

    def _copy_other_files(self, source_dir: Path):
        copy_patterns = ["*.kicad_pro", "*.kicad_dru", "*.kicad_wks"]
        skip_patterns = ["*-bak*", "*-backups*", "*.kicad_sch", "*.kicad_pcb"]

        for pattern in copy_patterns:
            for file_path in source_dir.glob(pattern):
                if any(file_path.match(skip) for skip in skip_patterns if "*bak*" in skip):
                    continue

                rel_path = file_path.relative_to(source_dir)
                dest_path = self.archive_dir / rel_path
                if not dest_path.exists():
                    shutil.copy2(file_path, dest_path)
                    self._log(f"Copied: {rel_path}")

        for item in source_dir.iterdir():
            if item.is_dir():
                if "backup" in item.name.lower() or item.name in ["footprints.pretty", "3dmodels"]:
                    continue

                dest_dir = self.archive_dir / item.name
                if not dest_dir.exists():
                    shutil.copytree(item, dest_dir, ignore=shutil.ignore_patterns("*backup*", "*-bak*"))
                    self._log(f"Copied directory: {item.name}")

    def write_log(self, warnings: List[str]):
        log_path = self.archive_dir / "archive.log"

        with open(log_path, "w", encoding="utf-8") as f:
            f.write("KiCad Project Archive Log\n")
            f.write("=" * 50 + "\n\n")
            f.write(f"Created: {datetime.now().isoformat()}\n")
            f.write(f"Archive: {self.archive_dir}\n\n")

            f.write("Operations:\n")
            f.write("-" * 30 + "\n")
            for entry in self.log_entries:
                f.write(f"  {entry}\n")
            f.write("\n")

            if warnings:
                f.write("Warnings:\n")
                f.write("-" * 30 + "\n")
                for warning in warnings:
                    f.write(f"  WARNING: {warning}\n")
                f.write("\n")

            f.write(f"Total warnings: {len(warnings)}\n")

        self._log(f"Wrote archive log: archive.log")

"""Parser for KiCad library table files."""

from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Union

from .sexpr import SExpr, QuotedString, parse_file


@dataclass
class LibraryEntry:
    """An entry in a library table."""
    name: str
    lib_type: str
    uri: str
    options: str
    descr: str


class LibTableParser:
    """Parser for sym-lib-table and fp-lib-table files."""

    def __init__(self, path: Union[str, Path]):
        self.path = Path(path)
        self.tree: SExpr = None
        self._entries: Optional[List[LibraryEntry]] = None

    def parse(self) -> "LibTableParser":
        self.tree = parse_file(self.path)
        return self

    @property
    def table_type(self) -> str:
        return self.tree.name if self.tree else ""

    @property
    def entries(self) -> List[LibraryEntry]:
        if self._entries is None:
            self._entries = self._extract_entries()
        return self._entries

    def _extract_entries(self) -> List[LibraryEntry]:
        entries = []

        for lib_expr in self.tree.get_all("lib"):
            name = ""
            lib_type = "KiCad"
            uri = ""
            options = ""
            descr = ""

            for child in lib_expr.children:
                if not isinstance(child, SExpr):
                    continue

                if child.name == "name" and child.children:
                    name = child.children[0]
                elif child.name == "type" and child.children:
                    lib_type = child.children[0]
                elif child.name == "uri" and child.children:
                    uri = child.children[0]
                elif child.name == "options" and child.children:
                    options = child.children[0]
                elif child.name == "descr" and child.children:
                    descr = child.children[0]

            if name:
                entries.append(LibraryEntry(name=name, lib_type=lib_type, uri=uri, options=options, descr=descr))

        return entries

    def get_library(self, name: str) -> Optional[LibraryEntry]:
        for entry in self.entries:
            if entry.name == name:
                return entry
        return None

    def get_library_path(self, name: str) -> Optional[str]:
        entry = self.get_library(name)
        return entry.uri if entry else None

    @staticmethod
    def create_symbol_lib_table(entries: List[LibraryEntry]) -> SExpr:
        return LibTableParser._create_lib_table("sym_lib_table", entries)

    @staticmethod
    def create_footprint_lib_table(entries: List[LibraryEntry]) -> SExpr:
        return LibTableParser._create_lib_table("fp_lib_table", entries)

    @staticmethod
    def _create_lib_table(table_name: str, entries: List[LibraryEntry]) -> SExpr:
        # Version must be an unquoted number
        children = [SExpr(name="version", children=["7"])]

        for entry in entries:
            lib_children = [
                SExpr(name="name", children=[QuotedString(entry.name)]),
                SExpr(name="type", children=[QuotedString(entry.lib_type)]),
                SExpr(name="uri", children=[QuotedString(entry.uri)]),
                SExpr(name="options", children=[QuotedString(entry.options)]),
                SExpr(name="descr", children=[QuotedString(entry.descr)]),
            ]
            children.append(SExpr(name="lib", children=lib_children))

        return SExpr(name=table_name, children=children)


def load_combined_lib_table(global_path: Optional[Path], project_path: Optional[Path]) -> List[LibraryEntry]:
    entries_by_name = {}

    if global_path and global_path.exists():
        global_table = LibTableParser(global_path).parse()
        for entry in global_table.entries:
            entries_by_name[entry.name] = entry

    if project_path and project_path.exists():
        project_table = LibTableParser(project_path).parse()
        for entry in project_table.entries:
            entries_by_name[entry.name] = entry

    return list(entries_by_name.values())

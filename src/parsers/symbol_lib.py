"""Parser for KiCad symbol library files (.kicad_sym)."""

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Union

from .sexpr import SExpr, parse_file


@dataclass
class SymbolDefinition:
    """A symbol definition in a library."""
    name: str
    extends: str
    raw_expr: SExpr

    @property
    def is_derived(self) -> bool:
        return bool(self.extends)


class SymbolLibParser:
    """Parser for .kicad_sym symbol library files."""

    def __init__(self, path: Union[str, Path]):
        self.path = Path(path)
        self.tree: SExpr = None
        self._symbols: Optional[Dict[str, SymbolDefinition]] = None
        self._version: str = ""
        self._generator: str = ""

    def parse(self) -> "SymbolLibParser":
        self.tree = parse_file(self.path)
        self._extract_metadata()
        return self

    def _extract_metadata(self):
        version_node = self.tree["version"]
        if version_node and version_node.children:
            self._version = version_node.children[0]

        generator_node = self.tree["generator"]
        if generator_node and generator_node.children:
            self._generator = generator_node.children[0]

    @property
    def version(self) -> str:
        return self._version

    @property
    def generator(self) -> str:
        return self._generator

    @property
    def symbols(self) -> Dict[str, SymbolDefinition]:
        if self._symbols is None:
            self._symbols = self._extract_symbols()
        return self._symbols

    def _extract_symbols(self) -> Dict[str, SymbolDefinition]:
        symbols = {}

        for sym_expr in self.tree.get_all("symbol"):
            if not sym_expr.children:
                continue

            name = sym_expr.children[0]
            if isinstance(name, SExpr):
                continue

            extends = ""
            extends_node = sym_expr["extends"]
            if extends_node and extends_node.children:
                extends = extends_node.children[0]

            symbols[name] = SymbolDefinition(name=name, extends=extends, raw_expr=sym_expr)

        return symbols

    def get_symbol(self, name: str) -> Optional[SymbolDefinition]:
        return self.symbols.get(name)

    def get_symbol_with_dependencies(self, name: str) -> List[SymbolDefinition]:
        result = []
        seen = set()

        def add_with_deps(sym_name: str):
            if sym_name in seen:
                return
            seen.add(sym_name)

            sym = self.symbols.get(sym_name)
            if sym is None:
                return

            if sym.extends:
                add_with_deps(sym.extends)

            result.append(sym)

        add_with_deps(name)
        return result

    def get_symbol_names(self) -> List[str]:
        return list(self.symbols.keys())

    def create_library_with_symbols(self, symbol_names: List[str], new_names: Dict[str, str] = None) -> SExpr:
        if new_names is None:
            new_names = {}

        lib_expr = SExpr(
            name="kicad_symbol_lib",
            children=[
                SExpr(name="version", children=[self._version or "20231120"]),
                SExpr(name="generator", children=["kicad_archive"]),
                SExpr(name="generator_version", children=["1.0"]),
            ],
        )

        added = set()
        for name in symbol_names:
            for sym in self.get_symbol_with_dependencies(name):
                if sym.name in added:
                    continue
                added.add(sym.name)

                new_name = new_names.get(sym.name, sym.name)
                renamed_expr = self._rename_symbol(sym.raw_expr, new_name, new_names)
                lib_expr.children.append(renamed_expr)

        return lib_expr

    def _rename_symbol(self, sym_expr: SExpr, new_name: str, name_map: Dict[str, str]) -> SExpr:
        new_children = []

        for i, child in enumerate(sym_expr.children):
            if i == 0 and isinstance(child, str):
                new_children.append(new_name)
            elif isinstance(child, SExpr):
                if child.name == "extends":
                    if child.children:
                        old_parent = child.children[0]
                        new_parent = name_map.get(old_parent, old_parent)
                        new_children.append(SExpr(name="extends", children=[new_parent]))
                    else:
                        new_children.append(child)
                else:
                    new_children.append(child)
            else:
                new_children.append(child)

        return SExpr(name="symbol", children=new_children)

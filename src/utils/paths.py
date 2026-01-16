"""Path resolution utilities for KiCad files."""

import os
import re
from pathlib import Path
from typing import Dict, List, Optional


class PathResolver:
    """Resolves KiCad path variables to actual filesystem paths."""

    VAR_PATTERN = re.compile(r"\$\{([^}]+)\}")

    def __init__(self, project_dir: Path = None, env_vars: Dict[str, str] = None):
        self.project_dir = project_dir
        self._env_vars = env_vars or {}
        self._cache: Dict[str, Optional[Path]] = {}

    def set_project_dir(self, project_dir: Path):
        self.project_dir = project_dir
        self._cache.clear()

    def add_env_var(self, name: str, value: str):
        self._env_vars[name] = value
        self._cache.clear()

    def add_env_vars(self, env_vars: Dict[str, str]):
        self._env_vars.update(env_vars)
        self._cache.clear()

    def resolve(self, path_str: str) -> Optional[Path]:
        if path_str in self._cache:
            return self._cache[path_str]

        resolved = self._resolve_vars(path_str)
        if resolved is None:
            self._cache[path_str] = None
            return None

        path = Path(resolved)
        if not path.is_absolute():
            if self.project_dir:
                path = self.project_dir / path

        self._cache[path_str] = path
        return path

    def _resolve_vars(self, path_str: str) -> Optional[str]:
        result = path_str
        matches = list(self.VAR_PATTERN.finditer(path_str))

        for match in reversed(matches):
            var_name = match.group(1)
            var_value = self._get_var_value(var_name)

            if var_value is None:
                return None

            start, end = match.span()
            result = result[:start] + var_value + result[end:]

        return result

    def _get_var_value(self, var_name: str) -> Optional[str]:
        if var_name == "KIPRJMOD":
            if self.project_dir:
                return str(self.project_dir)
            return None

        if var_name in self._env_vars:
            return self._env_vars[var_name]

        return os.environ.get(var_name)

    def get_unresolved_vars(self, path_str: str) -> List[str]:
        unresolved = []
        for match in self.VAR_PATTERN.finditer(path_str):
            var_name = match.group(1)
            if self._get_var_value(var_name) is None:
                unresolved.append(var_name)
        return unresolved

    def list_known_vars(self) -> Dict[str, str]:
        result = dict(self._env_vars)
        if self.project_dir:
            result["KIPRJMOD"] = str(self.project_dir)
        return result


def find_related_3d_models(model_path: Path) -> List[Path]:
    if not model_path.exists():
        return []

    parent = model_path.parent
    stem = model_path.stem
    extensions = [".step", ".stp", ".wrl", ".wrz", ".stl", ".iges", ".igs"]

    related = []
    for ext in extensions:
        candidate = parent / (stem + ext)
        if candidate.exists():
            related.append(candidate)
        candidate_upper = parent / (stem + ext.upper())
        if candidate_upper.exists() and candidate_upper not in related:
            related.append(candidate_upper)

    return related


def make_relative_path(path: Path, base: Path) -> str:
    try:
        rel = path.relative_to(base)
        return str(rel).replace("\\", "/")
    except ValueError:
        return str(path).replace("\\", "/")


def normalize_library_name(name: str) -> str:
    result = name.replace(":", "_")
    result = result.replace("/", "_")
    result = result.replace("\\", "_")
    result = result.replace(" ", "_")
    return result

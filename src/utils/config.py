"""KiCad configuration file reader."""

import json
import os
import platform
from pathlib import Path
from typing import Dict, Optional


class KiCadConfig:
    """Reads KiCad configuration files and environment variables."""

    def __init__(self, kicad_version: int = 9):
        self.kicad_version = kicad_version
        self._config_dir: Optional[Path] = None
        self._env_vars: Optional[Dict[str, str]] = None

    @property
    def config_dir(self) -> Optional[Path]:
        if self._config_dir is None:
            self._config_dir = self._find_config_dir()
        return self._config_dir

    def _find_config_dir(self) -> Optional[Path]:
        system = platform.system()
        version = self.kicad_version

        if system == "Darwin":
            base = Path.home() / "Library" / "Preferences" / "kicad"
            # Try versioned folder first
            config_dir = base / f"{version}.0"
            if config_dir.exists():
                return config_dir
            # Fall back to unversioned
            if base.exists():
                return base

        elif system == "Windows":
            appdata = os.environ.get("APPDATA", "")
            if appdata:
                base = Path(appdata) / "kicad"
                config_dir = base / f"{version}.0"
                if config_dir.exists():
                    return config_dir
                if base.exists():
                    return base

        else:  # Linux
            xdg_config = os.environ.get("XDG_CONFIG_HOME", "")
            if xdg_config:
                base = Path(xdg_config) / "kicad"
            else:
                base = Path.home() / ".config" / "kicad"

            config_dir = base / f"{version}.0"
            if config_dir.exists():
                return config_dir
            if base.exists():
                return base

        return None

    @property
    def global_sym_lib_table(self) -> Optional[Path]:
        if self.config_dir:
            path = self.config_dir / "sym-lib-table"
            if path.exists():
                return path
        return None

    @property
    def global_fp_lib_table(self) -> Optional[Path]:
        if self.config_dir:
            path = self.config_dir / "fp-lib-table"
            if path.exists():
                return path
        return None

    def get_env_vars(self) -> Dict[str, str]:
        if self._env_vars is not None:
            return self._env_vars

        self._env_vars = {}
        self._add_default_paths()
        self._load_kicad_common()

        for key, value in os.environ.items():
            if key.startswith("KICAD"):
                self._env_vars[key] = value

        return self._env_vars

    def _add_default_paths(self):
        system = platform.system()
        version = self.kicad_version

        if system == "Darwin":
            kicad_app = Path("/Applications/KiCad/KiCad.app")
            share_dir = kicad_app / "Contents/SharedSupport"

            if share_dir.exists():
                self._env_vars[f"KICAD{version}_SYMBOL_DIR"] = str(share_dir / "symbols")
                self._env_vars[f"KICAD{version}_FOOTPRINT_DIR"] = str(share_dir / "footprints")
                self._env_vars[f"KICAD{version}_3DMODEL_DIR"] = str(share_dir / "3dmodels")
                self._env_vars[f"KICAD{version}_TEMPLATE_DIR"] = str(share_dir / "template")

        elif system == "Windows":
            program_files = os.environ.get("PROGRAMFILES", "C:\\Program Files")
            kicad_dir = Path(program_files) / "KiCad" / f"{version}.0"

            if kicad_dir.exists():
                share_dir = kicad_dir / "share" / "kicad"
                self._env_vars[f"KICAD{version}_SYMBOL_DIR"] = str(share_dir / "symbols")
                self._env_vars[f"KICAD{version}_FOOTPRINT_DIR"] = str(share_dir / "footprints")
                self._env_vars[f"KICAD{version}_3DMODEL_DIR"] = str(share_dir / "3dmodels")
                self._env_vars[f"KICAD{version}_TEMPLATE_DIR"] = str(share_dir / "template")

        else:  # Linux
            share_dir = Path("/usr/share/kicad")
            if share_dir.exists():
                self._env_vars[f"KICAD{version}_SYMBOL_DIR"] = str(share_dir / "symbols")
                self._env_vars[f"KICAD{version}_FOOTPRINT_DIR"] = str(share_dir / "footprints")
                self._env_vars[f"KICAD{version}_3DMODEL_DIR"] = str(share_dir / "3dmodels")
                self._env_vars[f"KICAD{version}_TEMPLATE_DIR"] = str(share_dir / "template")

    def _load_kicad_common(self):
        if not self.config_dir:
            return

        common_file = self.config_dir / "kicad_common.json"
        if not common_file.exists():
            return

        try:
            with open(common_file, "r", encoding="utf-8") as f:
                data = json.load(f)

            env_section = data.get("environment", {})
            vars_section = env_section.get("vars", {})

            for var_name, var_value in vars_section.items():
                self._env_vars[var_name] = var_value

        except (json.JSONDecodeError, IOError):
            pass

    def get_3d_model_dir(self) -> Optional[Path]:
        env_vars = self.get_env_vars()
        key = f"KICAD{self.kicad_version}_3DMODEL_DIR"
        if key in env_vars:
            path = Path(env_vars[key])
            if path.exists():
                return path
        return None

    def get_symbol_dir(self) -> Optional[Path]:
        env_vars = self.get_env_vars()
        key = f"KICAD{self.kicad_version}_SYMBOL_DIR"
        if key in env_vars:
            path = Path(env_vars[key])
            if path.exists():
                return path
        return None

    def get_footprint_dir(self) -> Optional[Path]:
        env_vars = self.get_env_vars()
        key = f"KICAD{self.kicad_version}_FOOTPRINT_DIR"
        if key in env_vars:
            path = Path(env_vars[key])
            if path.exists():
                return path
        return None


def detect_kicad_version(project_file: Path) -> int:
    """Detect KiCad version.
    
    Note: The .kicad_pro meta.version is the FILE FORMAT version (1-3),
    not the KiCad application version (6-9). We default to 9 for modern files.
    """
    # For KiCad 6+, the file format is S-expression based
    # Just default to KiCad 9 as that's the current version
    return 9

# KiCad Project Archiver

A KiCad plugin that creates standalone project archives with all dependencies (symbols, footprints, 3D models) copied locally. Archives can be shared or stored without relying on external library paths.

## Features

- Copies all used symbols into a local `symbols.kicad_sym` library
- Copies all used footprints into a local `footprints.pretty` folder
- Copies all 3D models into a local `3dmodels` folder
- Updates all references in schematic and PCB files to use local libraries
- Generates library tables (`sym-lib-table`, `fp-lib-table`) for the archive
- Creates an `archive.log` with details and any warnings

## Installation

Copy this project to your KiCad scripting plugins directory. The minimal set of files needed are the src/ directory and \_\_init\_\_.py file.

```bash
# macOS
cp -r . ~/Documents/KiCad/9.0/scripting/plugins/kicad_archive/

# Windows
xcopy /E /I . %USERPROFILE%\Documents\KiCad\9.0\scripting\plugins\kicad_archive\

# Linux
cp -r . ~/Documents/KiCad/9.0/scripting/plugins/kicad_archive/
```

Restart KiCad after installation.

## Usage

1. Open your project in KiCad PCB Editor
2. Open the PCB file
3. Go to **Tools > External Plugins > Project Archiver**
4. The plugin will create a new folder named `<project>-archive` alongside your project

## Requirements

- KiCad 9.0 (may work on earlier versions, but not tested)
- Python 3.9+

## License

MIT

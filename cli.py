#!/usr/bin/env python3
"""KiCad Project Archiver - Command Line Interface.

Archives a KiCad project with all components (symbols, footprints, 3D models)
made local, eliminating external library dependencies.

Usage:
    python cli.py /path/to/project.kicad_pro
    python cli.py /path/to/project/directory

Options:
    --output-dir    Override output location
    --verbose       Show detailed progress
    --dry-run       Show what would be done without writing files
    --version       Show version information
"""

import argparse
import sys
from pathlib import Path

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from src import __version__
from src.archiver import ProjectArchiver


def main():
    parser = argparse.ArgumentParser(
        description="Archive a KiCad project with all components made local.",
        epilog="Example: python cli.py /path/to/MyProject.kicad_pro",
    )
    parser.add_argument(
        "project",
        type=Path,
        help="Path to .kicad_pro file or project directory",
    )
    parser.add_argument(
        "--output-dir",
        "-o",
        type=Path,
        default=None,
        help="Output directory for archive (default: {project}-archive)",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Show detailed progress messages",
    )
    parser.add_argument(
        "--dry-run",
        "-n",
        action="store_true",
        help="Show what would be done without making changes",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"KiCad Project Archiver {__version__}",
    )

    args = parser.parse_args()

    # Validate project path
    project_path = args.project.resolve()
    if not project_path.exists():
        print(f"Error: Project not found: {project_path}", file=sys.stderr)
        sys.exit(1)

    # Progress callback
    def progress(message: str):
        if args.verbose:
            print(f"  {message}")

    # Run archiver
    archiver = ProjectArchiver(progress_callback=progress)

    print(f"KiCad Project Archiver v{__version__}")
    print(f"Project: {project_path}")
    if args.dry_run:
        print("Mode: DRY RUN (no files will be written)")
    print()

    result = archiver.archive(
        project_path=project_path,
        output_dir=args.output_dir,
        dry_run=args.dry_run,
    )

    if result.success:
        print()
        print("Archive Summary")
        print("-" * 40)
        print(f"  Output:     {result.archive_path}")
        print(f"  Symbols:    {result.symbol_count}")
        print(f"  Footprints: {result.footprint_count}")
        print(f"  3D Models:  {result.model_count}")
        print(f"  Warnings:   {len(result.warnings)}")

        if result.warnings and args.verbose:
            print()
            print("Warnings:")
            for warning in result.warnings:
                print(f"  - {warning}")

        print()
        if args.dry_run:
            print("DRY RUN complete. No files were written.")
        else:
            print("Archive complete!")
        sys.exit(0)
    else:
        print(f"Error: {result.error}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()

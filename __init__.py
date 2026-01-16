"""KiCad Project Archiver Plugin.

Installation:
    Copy this entire directory to your KiCad plugins folder:
    - macOS: ~/Documents/KiCad/9.0/scripting/plugins/kicad_archive/
    - Windows: %USERPROFILE%/Documents/KiCad/9.0/scripting/plugins/kicad_archive/
    - Linux: ~/Documents/KiCad/9.0/scripting/plugins/kicad_archive/

    Then restart KiCad. The plugin will appear in Tools > External Plugins.
"""

import sys
from pathlib import Path

plugin_dir = Path(__file__).parent
if str(plugin_dir) not in sys.path:
    sys.path.insert(0, str(plugin_dir))

def reload_modules():
    """Force reload all our modules."""
    to_reload = [key for key in sys.modules.keys() if key.startswith('src.')]
    for mod_name in to_reload:
        del sys.modules[mod_name]

try:
    import pcbnew
    import wx

    class ProjectArchiverAction(pcbnew.ActionPlugin):
        def defaults(self):
            self.name = "Project Archiver"
            self.category = "Project Tools"
            self.description = "Create a standalone archive with local libraries."
            self.show_toolbar_button = True
            self.icon_file_name = ""

        def Run(self):
            reload_modules()

            board = pcbnew.GetBoard()
            if board is None:
                wx.MessageBox("No board is currently open.", "Project Archiver", wx.OK | wx.ICON_ERROR)
                return

            board_path = board.GetFileName()
            if not board_path:
                wx.MessageBox("Please save the project before archiving.", "Project Archiver", wx.OK | wx.ICON_ERROR)
                return

            project_dir = Path(board_path).parent

            try:
                from src.archiver import ProjectArchiver
            except ImportError as e:
                import traceback
                wx.MessageBox(f"Failed to load archiver:\n{e}\n\n{traceback.format_exc()}", "Project Archiver", wx.OK | wx.ICON_ERROR)
                return

            progress_dlg = wx.ProgressDialog(
                "Project Archiver",
                "Initializing...",
                maximum=100,
                style=wx.PD_APP_MODAL | wx.PD_AUTO_HIDE | wx.PD_CAN_ABORT
            )

            def progress_callback(message):
                display_msg = message[:70] + "..." if len(message) > 70 else message
                progress_dlg.Pulse(display_msg)

            try:
                archiver = ProjectArchiver(progress_callback=progress_callback)
                result = archiver.archive(project_dir)
                progress_dlg.Destroy()

                if result.success:
                    summary = f"Archive created successfully!\n\nLocation:\n{result.archive_path}\n\nSymbols: {result.symbol_count}\nFootprints: {result.footprint_count}\n3D Models: {result.model_count}"
                    if result.warnings:
                        summary += f"\nWarnings: {len(result.warnings)}\n\nSee archive.log for details."
                    wx.MessageBox(summary, "Project Archiver", wx.OK | wx.ICON_INFORMATION)
                else:
                    wx.MessageBox(f"Archive failed:\n{result.error}", "Project Archiver", wx.OK | wx.ICON_ERROR)
            except Exception as e:
                progress_dlg.Destroy()
                import traceback
                wx.MessageBox(f"Exception:\n{e}\n\n{traceback.format_exc()}", "Project Archiver", wx.OK | wx.ICON_ERROR)

    ProjectArchiverAction().register()

except ImportError:
    pass

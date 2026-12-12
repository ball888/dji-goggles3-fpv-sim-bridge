"""Frozen-build entry point (PyInstaller) for the Dark-UI app.

One bundled exe plays two roles so the app and its engine can ship as a single
onedir build:

* **GUI** - launched with no arguments (double-click): opens the pywebview window.
* **Engine** - launched *with* arguments: the GUI spawns this same exe as a
  subprocess (``engine.py`` -> ``[sys.executable, "--cli", ...]``) and the
  dispatcher hands those arguments to the Shramko Goggles Link launcher's
  ``run()``. The launcher is frozen-aware (orchestrator/_paths.py) and finds the
  bundled ffmpeg.exe / adb.exe / goggles-mods/dist by itself.

Part of the FPV Sim -> DJI Goggles 3 bridge (AGPL-3.0-or-later).
"""
import multiprocessing
import sys


def main():
    # Must run before anything else: lets PyInstaller handle multiprocessing
    # child bootstraps (they re-launch this exe with their own argv) and return.
    multiprocessing.freeze_support()

    # Engine mode: any argument means the GUI (or a report call) spawned us to
    # run the launcher. The GUI itself is always started with no arguments.
    if len(sys.argv) > 1:
        import shramko_goggles_link as _engine
        sys.exit(_engine.run())

    # GUI mode.
    from app.main import main as _gui_main
    sys.exit(_gui_main())


if __name__ == "__main__":
    main()

# Building the standalone app (no-Python bundle)

This produces a self-contained **onedir** build of the Dark-UI app that bundles
Python, ffmpeg (NVENC), adb and the on-goggles receiver — so end users just
double-click one exe, with nothing to install.

> This is **our app's** build. The upstream engine's own full installer uses
> `packaging/ShramkoGogglesLink-Setup.spec` + `scripts/build_onefile.ps1`
> (heavier: it also bundles the Goggles 2 bridge, the 360 player and N3). Ours
> only bundles the Goggles 3 path.

## Requirements (build machine)

- Windows 10/11, 64-bit, an **NVIDIA** GPU
- Python 3.11+ with: `pip install pyinstaller pywebview pyusb pillow`
- **ffmpeg.exe** with `h264_nvenc` + `ddagrab` on PATH (or point `SHRAMKO_FFMPEG` at it)
- `tools/platform-tools/` with `adb.exe`, `AdbWinApi.dll`, `AdbWinUsbApi.dll`
- `goggles-mods/dist/` present (the receiver; built by `goggles-mods/build.sh`)

## Build

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build_app.ps1
```

Output: `installer-out\app-dist\FPV-Sim-DJI-Goggles-3\` (~256 MB).
Run `FPV-Sim-DJI-Goggles-3.exe` in that folder to launch the GUI.

## How the single exe does two jobs

`packaging/app_entry.py` is the entry point:

- **no arguments** (double-click) → opens the pywebview GUI (`app/main.py`)
- **with arguments** → runs the Shramko Goggles Link launcher's `run()`

The GUI spawns *this same exe* with `--cli …` to drive the engine
(`app/backend/engine.py`, frozen branch). The launcher is already frozen-aware
(`orchestrator/_paths.py`) and finds the bundled ffmpeg / adb / receiver under
`_internal/` by itself.

## Verify without goggles

```powershell
$exe = "installer-out\app-dist\FPV-Sim-DJI-Goggles-3\FPV-Sim-DJI-Goggles-3.exe"
& $exe --cli --no-update-check --list-monitors   # should list your monitor
& $exe --cli --no-update-check --selfcheck        # ffmpeg / adb / receiver = PASS
```

## Share

- **Portable zip:** `scripts\build_app.ps1` leaves the folder in `installer-out\`;
  zip it (`FPV-Sim-DJI-Goggles-3-portable.zip`) and share — users extract and run the exe.
- **Proper Setup.exe** (per-user install, no admin; Start Menu + optional Desktop
  shortcut): install Inno Setup 6, then compile `packaging\installer.iss`:
  ```powershell
  & "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe" packaging\installer.iss
  ```
  Output: `installer-out\setup\FPV-Sim-DJI-Goggles-3-Setup-<ver>.exe` (~66 MB).

`installer-out/` is git-ignored — distribute the zip via a GitHub Release, not the repo.

# -*- mode: python ; coding: utf-8 -*-
# Lean onedir build of the Dark-UI app "FPV Sim -> DJI Goggles 3".
#
# One exe, two roles (see packaging/app_entry.py): no args -> GUI window;
# with args -> the Shramko Goggles Link launcher's run() (spawned by the GUI).
# Only the Goggles 3 path is bundled - no Goggles 2 bridge, no 360 player, no N3.
#
# Build from the repo root:
#   powershell -ExecutionPolicy Bypass -File scripts\build_app.ps1
#
# Needs in the build Python: PyInstaller 6.x, pywebview, pyusb, Pillow.
# Bundled next to the app (separate processes, not linked):
#   SHRAMKO_FFMPEG  ffmpeg.exe with h264_nvenc + ddagrab (a GPL build)
#   tools/platform-tools  adb.exe + AdbWinApi.dll + AdbWinUsbApi.dll
#   goggles-mods/dist     the on-goggles receiver (built by goggles-mods/build.sh)
# Part of the FPV Sim -> DJI Goggles 3 bridge (AGPL-3.0-or-later).
import os
from PyInstaller.utils.hooks import collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, '..'))
NAME = 'FPV-Sim-DJI-Goggles-3'

FFMPEG = os.environ.get('SHRAMKO_FFMPEG')
if not FFMPEG or not os.path.isfile(FFMPEG):
    raise SystemExit('build stopped: set SHRAMKO_FFMPEG to an ffmpeg.exe with h264_nvenc + ddagrab')
ADB_DIR = os.path.join(ROOT, 'tools', 'platform-tools')
for _f in ('adb.exe', 'AdbWinApi.dll', 'AdbWinUsbApi.dll'):
    if not os.path.isfile(os.path.join(ADB_DIR, _f)):
        raise SystemExit('build stopped: %s not found in tools/platform-tools' % _f)

# Only the modules the Goggles 3 report + stream path can reach. Many are imported
# lazily or via __import__, so PyInstaller cannot see them without this list.
hiddenimports = [
    'shramko_goggles_link',
    '_paths', 'goggles_usb', 'deploy_goggles3', 'duml', 'eyepiece_pc', 'ep_protocol',
    'annexb', 'winpnp', 'winreg', 'deadman', 'update_notice',
    'device_profiles', 'instance_guard', 'notices',
    'autotune', 'gpu_probe', 'settings', 'capture_base', 'capture_win',
    'latency', 'health', 'tinkerglass_guard', 'hand_over', 'simcaps', 'nvcap',
    'feedback', 'foreground', 'timeline',
    # our app package
    'app', 'app.main', 'app.backend', 'app.backend.engine', 'app.backend.display',
    'app.backend.settings_map',
]
hiddenimports += collect_submodules('usb')
hiddenimports += collect_submodules('webview')

datas = [
    (os.path.join(ROOT, 'app', 'frontend'), 'app/frontend'),
    (os.path.join(ROOT, 'goggles-mods', 'dist'), 'goggles-mods/dist'),
    (os.path.join(ROOT, 'packaging', 'licenses'), 'licenses'),
    (os.path.join(ROOT, 'LICENSE'), '.'),
    (os.path.join(ROOT, 'NOTICE'), '.'),
    (os.path.join(ROOT, 'QUICKSTART.md'), '.'),
]
_distn3 = os.path.join(ROOT, 'goggles-mods', 'dist-n3')
if os.path.isdir(_distn3):
    datas.append((_distn3, 'goggles-mods/dist-n3'))

binaries = [
    (FFMPEG, '.'),
    (os.path.join(ADB_DIR, 'adb.exe'), '.'),
    (os.path.join(ADB_DIR, 'AdbWinApi.dll'), '.'),
    (os.path.join(ADB_DIR, 'AdbWinUsbApi.dll'), '.'),
]

a = Analysis(
    [os.path.join(ROOT, 'packaging', 'app_entry.py')],
    pathex=[ROOT, os.path.join(ROOT, 'orchestrator'), os.path.join(ROOT, 'eyepiece-pc')],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', 'matplotlib', 'numpy.testing'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=os.path.join(ROOT, 'packaging', 'icon', 'shramko-goggles-link.ico'),
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name=NAME,
)

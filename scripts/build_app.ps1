# Build the onedir app: installer-out\app-dist\FPV-Sim-DJI-Goggles-3\
# Run from anywhere:
#   powershell -ExecutionPolicy Bypass -File scripts\build_app.ps1
# Needs Python with PyInstaller 6.x, pywebview, pyusb, Pillow, and an ffmpeg.exe
# with h264_nvenc + ddagrab (set SHRAMKO_FFMPEG, or it is taken from PATH).
# Part of the FPV Sim -> DJI Goggles 3 bridge (AGPL-3.0-or-later).
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$py = $env:SHRAMKO_PY
if (-not $py) { $py = 'python' }

# Resolve ffmpeg (prefer SHRAMKO_FFMPEG, else the one on PATH).
if (-not $env:SHRAMKO_FFMPEG) {
    $ff = (Get-Command ffmpeg -ErrorAction SilentlyContinue).Source
    if (-not $ff) { throw 'ffmpeg not found on PATH; set SHRAMKO_FFMPEG to an NVENC+ddagrab build' }
    $env:SHRAMKO_FFMPEG = $ff
}
Write-Host ('ffmpeg : {0}' -f $env:SHRAMKO_FFMPEG)

& $py -m PyInstaller --noconfirm --clean `
    --distpath (Join-Path $root 'installer-out\app-dist') `
    --workpath (Join-Path $root 'installer-out\app-build') `
    (Join-Path $root 'packaging\fpv-app.spec')
if ($LASTEXITCODE -ne 0) { throw ('PyInstaller failed with code {0}' -f $LASTEXITCODE) }

$outdir = Join-Path $root 'installer-out\app-dist\FPV-Sim-DJI-Goggles-3'
$exe = Join-Path $outdir 'FPV-Sim-DJI-Goggles-3.exe'
if (-not (Test-Path $exe)) { throw ('expected {0}' -f $exe) }
$size = [math]::Round(((Get-ChildItem $outdir -Recurse | Measure-Object Length -Sum).Sum / 1MB), 1)
Write-Host ('built {0}' -f $exe)
Write-Host ('folder size {0} MB' -f $size)

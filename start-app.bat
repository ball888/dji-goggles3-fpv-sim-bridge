@echo off
REM Launch the FPV Sim -> DJI Goggles 3 control app (Dark UI).
REM Portable: run from anywhere; it uses this file's own folder as the repo root.
cd /d "%~dp0"

REM Prefer the windowless interpreter (no console window), then fall back.
where pythonw >nul 2>nul && ( start "" pythonw "%~dp0app\main.py" & exit /b )
where python  >nul 2>nul && ( python  "%~dp0app\main.py" & exit /b )
py "%~dp0app\main.py"

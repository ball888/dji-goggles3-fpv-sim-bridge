@echo off
REM Double-click this to put the PC monitor back to its normal resolution
REM if the streamer left it stuck at 1920x1080.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0restore-display.ps1"
echo.
pause

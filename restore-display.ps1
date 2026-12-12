# restore-display.ps1
# Restore the PC monitor to its saved default resolution/refresh.
# Use this if the streamer left the monitor stuck at 1920x1080 after an unclean close.
# ChangeDisplaySettings(NULL, 0) reverts the primary display to the mode stored in the
# registry (your normal desktop mode), undoing a temporary (dynamic) streaming switch.

Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public class Disp {
  [DllImport("user32.dll")]
  public static extern int ChangeDisplaySettings(IntPtr devMode, int flags);
}
'@

$r = [Disp]::ChangeDisplaySettings([IntPtr]::Zero, 0)   # NULL + 0 = return to registry default
if ($r -eq 0) {
    Write-Host "Display restored to its default resolution." -ForegroundColor Green
} else {
    Write-Host "ChangeDisplaySettings returned $r (non-zero = not applied)." -ForegroundColor Yellow
    Write-Host "Open Settings > System > Display and set the resolution by hand." -ForegroundColor Yellow
}

Start-Sleep -Milliseconds 600
Add-Type -AssemblyName System.Windows.Forms
[System.Windows.Forms.Screen]::AllScreens | ForEach-Object {
    Write-Host ("Now: {0}  {1}x{2}" -f $_.DeviceName, $_.Bounds.Width, $_.Bounds.Height)
}

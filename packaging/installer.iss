; Inno Setup script for "FPV Sim -> DJI Goggles 3".
; Wraps the PyInstaller onedir build (installer-out\app-dist\FPV-Sim-DJI-Goggles-3)
; into a per-user Setup.exe: no admin, Start Menu + optional Desktop shortcut.
;
; Build:  "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" packaging\installer.iss
;         (run scripts\build_app.ps1 first so app-dist exists)
; Part of the FPV Sim -> DJI Goggles 3 bridge (AGPL-3.0-or-later).

#define MyAppName "FPV Sim to DJI Goggles 3"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "ball888"
#define MyAppURL "https://github.com/ball888/dji-goggles3-fpv-sim-bridge"
#define MyAppExeName "FPV-Sim-DJI-Goggles-3.exe"
#define MyDistDir "..\installer-out\app-dist\FPV-Sim-DJI-Goggles-3"

[Setup]
AppId={{7E3A9C21-4D6B-4F28-9A11-5C2D8E4F1A90}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
; Per-user install: no administrator rights needed.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
DefaultDirName={localappdata}\Programs\FPV-Sim-DJI-Goggles-3
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
LicenseFile=..\LICENSE
OutputDir=..\installer-out\setup
OutputBaseFilename=FPV-Sim-DJI-Goggles-3-Setup-{#MyAppVersion}
SetupIconFile=icon\shramko-goggles-link.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#MyDistDir}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent

; The setup file of StyleFrames. Built by make-setup.ps1, which passes the version.
; Installs for the current user only, so Windows asks for no administrator password. The user's scripts, pictures and
; settings are never touched, not by an update and not by removing the app.
#define App "StyleFrames"
[Setup]
AppId={{5B0E6C1D-7F3A-4C59-9A41-2E6D0C8B73F5}
AppName={#App}
AppVersion={#Version}
AppVerName={#App} {#Version}
AppPublisher=TidySweep Software
AppPublisherURL=https://tidysweepsoftware.com
AppSupportURL=https://tidysweepsoftware.com
AppCopyright=Copyright (C) 2026 TidySweep Software
VersionInfoVersion={#Version}
DefaultDirName={localappdata}\Programs\{#App}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
SetupIconFile=..\art\icon.ico
UninstallDisplayIcon={app}\{#App}.exe
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
CloseApplications=yes
RestartApplications=no
OutputDir=..\dist-setup
OutputBaseFilename={#App} Setup {#Version}

[Tasks]
Name: desktopicon; Description: "Make a shortcut on the desktop"

[InstallDelete]
; An update starts with a clean program folder, so no old part of the app is left behind.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist-setup\StyleFrames\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "..\vendor\ffmpeg.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\vendor\FFMPEG-LICENSE.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "THIRD-PARTY-NOTICES.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#App}"; Filename: "{app}\{#App}.exe"
Name: "{autodesktop}\{#App}"; Filename: "{app}\{#App}.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\{#App}.exe"; Description: "Start {#App}"; Flags: nowait postinstall skipifsilent

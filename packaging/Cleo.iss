#define CleoVersion "1.0.0"
#define CleoSourceDir GetEnv("CLEO_BUILD_DIR")

[Setup]
AppId={{A54012ED-96C8-4EB3-9D65-6433D0156C52}
AppName=Cleo Voice Assistant
AppVersion={#CleoVersion}
AppPublisher=Cleo
DefaultDirName={localappdata}\Programs\Cleo
DefaultGroupName=Cleo
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist\installer
OutputBaseFilename=CleoSetup-1.0.0
SetupIconFile=cleo.ico
UninstallDisplayIcon={app}\Cleo.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "{#CleoSourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Cleo"; Filename: "{app}\Cleo.exe"; WorkingDir: "{app}"
Name: "{autoprograms}\Download Cleo conversation model"; Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\setup_local_model.ps1"""; WorkingDir: "{app}"
Name: "{autodesktop}\Cleo"; Filename: "{app}\Cleo.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\Cleo.exe"; Description: "Launch Cleo"; Flags: nowait postinstall skipifsilent

; Lancé par build.py. Installe pour l'utilisateur courant, sans droits administrateur.
#define App "Local Memories"
#ifndef Compress
  #define Compress "lzma2/max"
#endif

[Setup]
; Ne jamais changer AppId : c'est lui qui permet à une nouvelle version de remplacer l'ancienne.
AppId={{6E0C5B0A-3C0B-4E57-9B59-1D7C6F3E2A41}
AppName={#App}
AppVersion={#Version}
AppVerName={#App} {#Version}
DefaultDirName={autopf}\{#App}
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
DisableDirPage=auto
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir={#Out}
OutputBaseFilename=Local-Memories-Setup-{#Version}
SetupIconFile=..\app\icon.ico
UninstallDisplayIcon={app}\{#App}.exe
UninstallDisplayName={#App}
Compression={#Compress}
SolidCompression=yes
LZMANumBlockThreads=4
WizardStyle=modern
CloseApplications=force
RestartApplications=no

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; Mise à jour : retire les fichiers de l'ancienne version. Les souvenirs et les réglages sont ailleurs.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#Dist}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\{#App}"; Filename: "{app}\{#App}.exe"
Name: "{autodesktop}\{#App}"; Filename: "{app}\{#App}.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\{#App}.exe"; Description: "{cm:LaunchProgram,{#App}}"; Flags: nowait postinstall skipifsilent
; Mise à jour depuis l'application, ou mini-installateur : on ouvre l'application à la fin.
Filename: "{app}\{#App}.exe"; Flags: nowait; Check: Relaunch

[Code]
function Relaunch: Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:RELAUNCH|0}') = '1');
end;

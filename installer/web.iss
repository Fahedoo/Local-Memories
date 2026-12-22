; Mini-installateur, lancé par build.py : télécharge la dernière version publiée, la vérifie, puis l'installe.
; Il ne contient aucune version de l'application : le même fichier reste valable pour les suivantes.
#define App "Local Memories"

[Setup]
AppName={#App}
AppVersion=1.0
AppVerName={#App}
VersionInfoVersion=1.0
CreateAppDir=no
Uninstallable=no
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
MinVersion=10.0.17763
OutputDir={#Out}
OutputBaseFilename=Installer-Local-Memories
SetupIconFile=..\app\icon.ico
WizardStyle=modern
DisableFinishedPage=yes

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
fr.DownTitle=Téléchargement de Local Memories
fr.DownText=La dernière version est en cours de téléchargement (environ 160 Mo).
fr.DownError=Le téléchargement a échoué. Vérifie ta connexion à Internet, puis réessaie.
fr.RunError=L'installation n'est pas allée au bout.
en.DownTitle=Downloading Local Memories
en.DownText=The latest version is being downloaded (about 160 MB).
en.DownError=The download failed. Check your Internet connection, then try again.
en.RunError=The installation did not complete.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Code]
var
  Page: TDownloadWizardPage;

procedure InitializeWizard;
begin
  Page := CreateDownloadPage(CustomMessage('DownTitle'), CustomMessage('DownText'), nil);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Ini, Url, Sha, Tasks: String;
  Code: Integer;
begin
  Result := '';
  try
    DownloadTemporaryFile('{#Base}latest/download/latest.ini', 'latest.ini', '', nil);
    Ini := ExpandConstant('{tmp}\latest.ini');
    Url := GetIniString('latest', 'url', '', Ini);
    Sha := GetIniString('latest', 'sha256', '', Ini);
    { sans empreinte valable ni adresse attendue, on n'exécute rien }
    if (Pos('{#Base}download/', Url) <> 1) or (Length(Sha) <> 64) then
      RaiseException('latest.ini');
    Page.Clear;
    Page.Add(Url, 'setup.exe', Sha);
    Page.Show;
    try
      Page.Download;
    finally
      Page.Hide;
    end;
  except
    Log('Echec : ' + GetExceptionMessage);
    Result := CustomMessage('DownError');
    Exit;
  end;
  if WizardIsTaskSelected('desktopicon') then Tasks := 'desktopicon' else Tasks := '';
  if not Exec(ExpandConstant('{tmp}\setup.exe'), '/SILENT /SUPPRESSMSGBOXES /NORESTART /CURRENTUSER /RELAUNCH=1 /LANG=' +
      ActiveLanguage + ' /TASKS="' + Tasks + '"' + ' ' + ExpandConstant('{param:SETUPARGS|}'), '', SW_SHOW, ewWaitUntilTerminated, Code)
      or (Code <> 0) then
    Result := CustomMessage('RunError');
end;

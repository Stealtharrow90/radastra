; Installateur Windows de Radastra (Inno Setup 6).
;
; Installation pour l'utilisateur seul, sans droits d'administrateur, dans
; %LOCALAPPDATA%\Programs\Radastra. Raccourci « Radastra » dans le menu Démarrer
; (et sur le bureau si on le coche), commande `radastra` ajoutée au PATH de
; l'utilisateur pour Claude Code et le terminal. La désinstallation retire le
; programme, les raccourcis et l'entrée du PATH ; la configuration
; (%APPDATA%\Radastra) et le coffre de notes ne sont jamais touchés.
;
; Construction : packaging\windows\build.ps1 (qui passe /DAppVersion=…).

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6F1C2E4A-3B7D-4E8F-9A21-5C0D7B3E9F14}
AppName=Radastra
AppVersion={#AppVersion}
AppPublisher=Radastra
AppCopyright=Copyright (C) 2026 Stealtharrow90 - AGPL-3.0-or-later
VersionInfoVersion={#AppVersion}
DefaultDirName={autopf}\Radastra
DefaultGroupName=Radastra
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
LicenseFile=..\..\LICENSE
OutputDir=Output
OutputBaseFilename=Radastra-Setup-{#AppVersion}
SetupIconFile=radastra.ico
UninstallDisplayIcon={app}\radastra-ui.exe
UninstallDisplayName=Radastra
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ChangesEnvironment=yes
CloseApplications=yes

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "dist\Radastra\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\..\THIRD-PARTY.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion

[InstallDelete]
; Une mise à jour remplace tout le programme : aucun ancien fichier ne reste.
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{autoprograms}\Radastra"; Filename: "{app}\radastra-ui.exe"
Name: "{autodesktop}\Radastra"; Filename: "{app}\radastra-ui.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\radastra-ui.exe"; Description: "{cm:LaunchProgram,Radastra}"; Flags: nowait postinstall skipifsilent

[Code]
const
  EnvKey = 'Environment';

{ Le dossier du programme est-il déjà dans le PATH de l'utilisateur ? }
function PathHasApp(const Path, Dir: string): Boolean;
begin
  Result := Pos(';' + Uppercase(Dir) + ';', ';' + Uppercase(Path) + ';') > 0;
end;

procedure AddToPath(const Dir: string);
var
  Path: string;
begin
  if not RegQueryStringValue(HKCU, EnvKey, 'Path', Path) then
    Path := '';
  if PathHasApp(Path, Dir) then
    exit;
  if (Path <> '') and (Copy(Path, Length(Path), 1) <> ';') then
    Path := Path + ';';
  RegWriteExpandStringValue(HKCU, EnvKey, 'Path', Path + Dir);
end;

procedure RemoveFromPath(const Dir: string);
var
  Path: string;
  P: Integer;
begin
  if not RegQueryStringValue(HKCU, EnvKey, 'Path', Path) then
    exit;
  Path := ';' + Path + ';';
  P := Pos(';' + Uppercase(Dir) + ';', Uppercase(Path));
  if P = 0 then
    exit;
  Delete(Path, P, Length(Dir) + 1);
  Path := Copy(Path, 2, Length(Path) - 2);
  RegWriteExpandStringValue(HKCU, EnvKey, 'Path', Path);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
    AddToPath(ExpandConstant('{app}'));
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    RemoveFromPath(ExpandConstant('{app}'));
end;

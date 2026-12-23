; Instalador de AeonCrop para Windows (Inno Setup 6).
;   iscc /DAppVersion=1.1.90 tools\windows\installer.iss
#ifndef AppVersion
  #define AppVersion "dev"
#endif

[Setup]
AppId={{7C1B9E52-3E1A-4C55-9F1E-6A3B2D9F0E11}
AppName=AeonCrop
AppVersion={#AppVersion}
AppPublisher=AeonCrop
DefaultDirName={localappdata}\Programs\AeonCrop
DefaultGroupName=AeonCrop
PrivilegesRequired=lowest
OutputDir=..\..\dist
OutputBaseFilename=AeonCrop-{#AppVersion}-Windows
SetupIconFile=aeoncrop.ico
UninstallDisplayIcon={app}\AeonCrop.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "Crear un acceso directo en el escritorio"; GroupDescription: "Accesos directos:"

; Se instala encima de la versión anterior (mismo AppId): se quitan su programa y sus accesos.
[InstallDelete]
Type: files; Name: "{app}\PhenoRubus.exe"
Type: files; Name: "{autodesktop}\PhenoRubus.lnk"
Type: files; Name: "{userprograms}\PhenoRubus\PhenoRubus.lnk"
Type: dirifempty; Name: "{userprograms}\PhenoRubus"

[Files]
Source: "..\..\dist\AeonCrop\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\AeonCrop"; Filename: "{app}\AeonCrop.exe"
Name: "{autodesktop}\AeonCrop"; Filename: "{app}\AeonCrop.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\AeonCrop.exe"; Description: "Abrir AeonCrop"; Flags: nowait postinstall skipifsilent

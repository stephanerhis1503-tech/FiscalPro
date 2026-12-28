#define MyAppName "FiscalPro SPED XML - Teste"
#define MyAppVersion "18.2.32-sped-teste"
#define MyAppExeName "FiscalPro_SPED_Teste.exe"

[Setup]
AppId={{D7D38605-F59C-48DB-B28A-E73B8C018AD7}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=FiscalPro
DefaultDirName={localappdata}\Programs\FiscalPro_SPED_XML_Teste
DefaultGroupName=FiscalPro SPED XML Teste
OutputDir=saida_sped_teste
OutputBaseFilename=FiscalPro_SPED_XML_Teste_Setup
PrivilegesRequired=lowest
CloseApplications=yes
RestartApplications=no
Compression=lzma
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\{#MyAppExeName}
UsePreviousAppDir=no
DisableDirPage=no
SetupLogging=yes

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Files]
Source: "..\dist_sped_teste\FiscalPro_SPED_Teste\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\FiscalPro SPED XML - Teste"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\FiscalPro SPED XML - Teste"; Filename: "{app}\{#MyAppExeName}"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Abrir gerador SPED XML (teste isolado)"; Flags: nowait postinstall skipifsilent

; Inno Setup 6 script - Public Edition installer (relative to this .iss file)
#define MyAppName "RouterOS Alert Public Edition"
#define MyAppVersion "2026.12.25"
#define MyAppPublisher "Xinyue Technology"
#define MyExeName "RouterOS-Alert-Public-Setup"

[Setup]
AppId={{8F3C7A21-5B4E-4D9A-9C12-7E4A1B0D6F30}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\RouterOS-Alert-Public
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=dist
OutputBaseFilename={#MyExeName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\logo.png
LicenseFile=LICENSE

[Languages]
Name: "chinese"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"

[Files]
; SourcePath defaults to the directory containing this script (relative, relocatable)
Source: "*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs; Excludes: ".git\*,.gitignore,backups\*,dist\*,__pycache__\*,*.pyc,*.db,*.bak_*,iploc_enhance.json,安装器.iss,一键打包.bat,package_public.py"

[Icons]
Name: "{group}\首次安装配置"; Filename: "{app}\首次安装配置.bat"
Name: "{group}\启动主服务"; Filename: "{app}\启动主服务.bat"
Name: "{group}\停止主服务"; Filename: "{app}\停止主服务.bat"
Name: "{autodesktop}\首次安装配置"; Filename: "{app}\首次安装配置.bat"

[Run]
Filename: "{app}\首次安装配置.bat"; Description: "立即运行首次安装配置向导"; Flags: nowait postinstall skipifsilent

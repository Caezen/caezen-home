; Inno Setup 6 script for Caezen Home. Build: iscc /DAppVersion=1.0.0 /DSourceDir="<dist>\Caezen Home" /DOutputDir="<dist>" caezen-home.iss
; The AppId below identifies this program to Windows for upgrades and uninstall. Never change it.
#ifndef AppVersion
  #error Pass /DAppVersion=<semver>, for example /DAppVersion=1.0.0
#endif
#ifndef SourceDir
  #define SourceDir "..\dist\Caezen Home"
#endif
#ifndef OutputDir
  #define OutputDir "..\dist"
#endif
; 1.0.0-rc.1 -> 1.0.0 (Windows version resources are numeric only)
#define NumericVersion Copy(AppVersion, 1, Pos("-", AppVersion + "-") - 1)
#define AppUserModelID "Caezen.Home"
#define AppMutexName "CaezenHomeSingleInstance"

[Setup]
AppId={{552689F7-CB3F-4E64-82A5-A609FA024E10}
AppName=Caezen Home
AppVersion={#AppVersion}
AppPublisher=Caezen Ltd
AppPublisherURL=https://github.com/Caezen/caezen-home
VersionInfoVersion={#NumericVersion}.0
DefaultDirName={localappdata}\Programs\Caezen Home
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
SetupIconFile=..\caezen.ico
UninstallDisplayIcon={app}\app\caezen.ico
UninstallDisplayName=Caezen Home
LicenseFile=..\LICENSE
Compression=lzma2/max
SolidCompression=yes
OutputDir={#OutputDir}
OutputBaseFilename=CaezenHome-Setup-{#AppVersion}
AppMutex={#AppMutexName}
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; An upgrade replaces both folders wholesale, so a module removed in a new version does not linger.
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\app"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Caezen Home"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app\caezen_app.py"""; WorkingDir: "{app}\app"; IconFilename: "{app}\app\caezen.ico"; AppUserModelID: "{#AppUserModelID}"
Name: "{autodesktop}\Caezen Home"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app\caezen_app.py"""; WorkingDir: "{app}\app"; IconFilename: "{app}\app\caezen.ico"; AppUserModelID: "{#AppUserModelID}"; Tasks: desktopicon

[Run]
; Finish page tick box (not shown in a silent install).
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app\caezen_app.py"""; WorkingDir: "{app}\app"; Description: "Launch Caezen Home"; Flags: nowait postinstall skipifsilent
; The in-app updater runs a silent install with /LAUNCHAFTER to start the new version straight away.
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app\caezen_app.py"""; WorkingDir: "{app}\app"; Flags: nowait runasoriginaluser; Check: LaunchAfterRequested

[UninstallDelete]
; Only the install folder (also removes files the app wrote beside its code). The data folder
; %USERPROFILE%\.claude\caezen is outside {app} and is never touched.
Type: filesandordirs; Name: "{app}"

[Code]
function LaunchAfterRequested: Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
    if CompareText(ParamStr(I), '/LAUNCHAFTER') = 0 then
      Result := True;
end;

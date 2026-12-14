; Inno Setup 6 script for Caezen. Build: iscc /DAppVersion=1.0.0 /DSourceDir="<dist>\Caezen" /DOutputDir="<dist>" caezen-home.iss
; The AppId below identifies this program to Windows for upgrades and uninstall. Never change it.
#ifndef AppVersion
  #error Pass /DAppVersion=<semver>, for example /DAppVersion=1.0.0
#endif
#ifndef SourceDir
  #define SourceDir "..\dist\Caezen"
#endif
#ifndef OutputDir
  #define OutputDir "..\dist"
#endif
; 1.0.0-rc.1 -> 1.0.0 (Windows version resources are numeric only)
#define NumericVersion Copy(AppVersion, 1, Pos("-", AppVersion + "-") - 1)
#define AppUserModelID "Caezen.Home"
#define AppMutexName "CaezenHomeSingleInstance"
; -E ignores PYTHON* environment variables and -s the user site-packages, so the installed app only sees its own packages.
#define PyFlags "-E -s"

[Setup]
AppId={{552689F7-CB3F-4E64-82A5-A609FA024E10}
AppName=Caezen
AppVersion={#AppVersion}
AppPublisher=Caezen Ltd
AppPublisherURL=https://github.com/Caezen/caezen-home
VersionInfoVersion={#NumericVersion}.0
DefaultDirName={localappdata}\Programs\Caezen
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
SetupIconFile=..\caezen.ico
UninstallDisplayIcon={app}\app\caezen.ico
UninstallDisplayName=Caezen
LicenseFile=..\LICENSE
Compression=lzma2/max
SolidCompression=yes
OutputDir={#OutputDir}
OutputBaseFilename=Caezen-Setup-{#AppVersion}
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
Name: "{autoprograms}\Caezen"; Filename: "{app}\python\pythonw.exe"; Parameters: "{#PyFlags} ""{app}\app\caezen_app.py"""; WorkingDir: "{app}\app"; IconFilename: "{app}\app\caezen.ico"; AppUserModelID: "{#AppUserModelID}"
Name: "{autodesktop}\Caezen"; Filename: "{app}\python\pythonw.exe"; Parameters: "{#PyFlags} ""{app}\app\caezen_app.py"""; WorkingDir: "{app}\app"; IconFilename: "{app}\app\caezen.ico"; AppUserModelID: "{#AppUserModelID}"; Tasks: desktopicon

[Run]
; Finish page tick box (not shown in a silent install).
Filename: "{app}\python\pythonw.exe"; Parameters: "{#PyFlags} ""{app}\app\caezen_app.py"""; WorkingDir: "{app}\app"; Description: "Launch Caezen"; Flags: nowait postinstall skipifsilent
; The in-app updater runs a silent install with /LAUNCHAFTER to start the new version straight away.
Filename: "{app}\python\pythonw.exe"; Parameters: "{#PyFlags} ""{app}\app\caezen_app.py"""; WorkingDir: "{app}\app"; Flags: nowait runasoriginaluser; Check: LaunchAfterRequested

[UninstallDelete]
; Only the two folders this installer creates (including files the app wrote inside them), never {app} itself: a
; /DIR pointing at a folder with other things in it must not lose them. The data folder %USERPROFILE%\.claude\caezen
; is outside {app} and is never touched.
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\app"
; The "Start with Windows" shortcut the app makes; it points into {app}.
Type: files; Name: "{userstartup}\Caezen.lnk"
; The name it had before the product was renamed (harmless when absent).
Type: files; Name: "{userstartup}\Caezen Home.lnk"

[Code]
const
  AppMutexName = '{#AppMutexName}';
  WebView2Key = 'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  WebView2Url = 'https://developer.microsoft.com/microsoft-edge/webview2/';

function OpenMutexW(DesiredAccess: Cardinal; InheritHandle: Boolean; Name: string): THandle;
  external 'OpenMutexW@kernel32.dll stdcall';
function CloseHandle(Handle: THandle): Boolean;
  external 'CloseHandle@kernel32.dll stdcall';

function AppMutexHeld: Boolean;
var
  H: THandle;
begin
  H := OpenMutexW($00100000, False, AppMutexName);  // SYNCHRONIZE
  Result := H <> 0;
  if Result then
    CloseHandle(H);
end;

function LaunchAfterRequested: Boolean;
var
  I: Integer;
begin
  // Only a silent install relaunches: an interactive one has the finish-page tick box instead.
  Result := False;
  if WizardSilent then
    for I := 1 to ParamCount do
      if CompareText(ParamStr(I), '/LAUNCHAFTER') = 0 then
        Result := True;
end;

function HasWebView2Value(RootKey: Integer; const SubKey: string): Boolean;
var
  Version: string;
begin
  Result := RegQueryStringValue(RootKey, SubKey, 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0');
end;

function WebView2Installed: Boolean;
begin
  Result := HasWebView2Value(HKLM64, WebView2Key) or HasWebView2Value(HKLM32, WebView2Key) or
            HasWebView2Value(HKCU, WebView2Key);
end;

// Waits up to 30 s for the window to release its single-instance mutex (the in-app updater starts a silent install
// and quits). Silent: carry on afterwards; the caller then stops anything still running from the install folder.
// Interactive: say that Caezen will be closed and let the user back out. False means the user chose Cancel.
function WaitForAppToClose(Silent: Boolean): Boolean;
var
  Waited: Integer;
begin
  Result := True;
  Waited := 0;
  while AppMutexHeld and (Waited < 30000) do
  begin
    Sleep(500);
    Waited := Waited + 500;
  end;
  if AppMutexHeld then
  begin
    if Silent then
      Log('Caezen still holds its mutex after 30 s; it will be closed from the install folder.')
    else if MsgBox('Caezen is running. It will be closed now so this can continue.' + #13#10#13#10 +
                   'Choose OK to close it, or Cancel to stop.', mbConfirmation, MB_OKCANCEL) = IDCANCEL then
      Result := False;
  end;
end;

function InitializeSetup: Boolean;
begin
  Result := WaitForAppToClose(WizardSilent);

  if Result and (not WebView2Installed) then
  begin
    Log('The Microsoft Edge WebView2 Runtime was not found.');
    if not WizardSilent then
      if MsgBox('Caezen needs the Microsoft Edge WebView2 Runtime, which was not found on this PC. ' +
                'Windows 11 and up-to-date Windows 10 normally have it.' + #13#10#13#10 +
                'You can download it from' + #13#10 + WebView2Url + #13#10#13#10 +
                'Install Caezen anyway?', mbConfirmation, MB_YESNO) = IDNO then
        Result := False;
  end;
end;

procedure StopProcessesUnder(const Folder: string);
var
  ResultCode: Integer;
  Script: string;
begin
  // Claude Code runs the local-llm MCP server with python\python.exe, so more than the window can hold files here.
  // Only processes whose program file is inside Folder are stopped.
  Script := '$d = ''' + Folder + '\''; ' +
    'Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith($d, ''OrdinalIgnoreCase'') } | ' +
    'ForEach-Object { Stop-Process -Id $_.ProcessId -Force }';
  if Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'), '-NoProfile -NonInteractive -Command "' + Script + '"',
          '', SW_HIDE, ewWaitUntilTerminated, ResultCode) then
    Log('Stopped processes running from ' + Folder + ' (exit ' + IntToStr(ResultCode) + ')')
  else
    Log('Could not run PowerShell to stop processes under ' + Folder);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Dir: string;
begin
  Result := '';
  Dir := RemoveBackslash(ExpandConstant('{app}'));
  // A /DIR must still end in "Caezen": upgrade and uninstall delete folders inside it.
  if CompareText(ExtractFileName(Dir), 'Caezen') <> 0 then
  begin
    Result := 'The install folder must be named "Caezen" (it was ' + Dir + ').';
    Exit;
  end;
  if Pos('''', Dir) > 0 then
  begin
    Result := 'The install folder name cannot contain an apostrophe.';
    Exit;
  end;
  if DirExists(Dir + '\python') then
    StopProcessesUnder(Dir + '\python');
end;

function InitializeUninstall: Boolean;
var
  Dir: string;
begin
  Dir := RemoveBackslash(ExpandConstant('{app}'));
  Result := WaitForAppToClose(UninstallSilent);
  if Result and (Pos('''', Dir) = 0) and DirExists(Dir + '\python') then
    StopProcessesUnder(Dir + '\python');
end;

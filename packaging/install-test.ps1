<#
.SYNOPSIS
  Installs the built installer silently, checks the layout, runs the app's smoke test from the installed copy,
  then uninstalls and checks the data folder survived.

.NOTES
  This installs for real (per-user, into %LOCALAPPDATA%\Programs\Caezen), starts and kills processes from the
  install folder, and writes a sentinel file into the REAL %USERPROFILE%\.claude\caezen. It is meant for a disposable CI
  runner. Do not run it on a machine that has Caezen installed.
  The smoke run uses the "smoke" variant with throwaway profile and data folders, so it never touches real data.
#>
param(
    [Parameter(Mandatory)][string]$Installer,
    [Parameter(Mandatory)][string]$Version,
    [int]$SmokeTimeoutSeconds = 120
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

function Assert-That([bool]$Condition, [string]$Message) {
    if (-not $Condition) { throw "FAILED: $Message" }
    Write-Host "ok: $Message"
}

function Wait-Until([scriptblock]$Condition, [int]$Seconds = 90) {
    $end = (Get-Date).AddSeconds($Seconds)
    while (-not (& $Condition)) {
        if ((Get-Date) -gt $end) { return $false }
        Start-Sleep -Seconds 1
    }
    return $true
}

function Invoke-Installer([string[]]$Arguments) {
    # Not Start-Process -Wait: that also waits for the app the installer launches (/LAUNCHAFTER).
    $p = Start-Process -FilePath $Installer -ArgumentList $Arguments -PassThru
    if (-not $p.WaitForExit(300000)) { $p.Kill(); throw 'the installer did not finish in 5 minutes' }
    if ($p.ExitCode -ne 0) { throw "installer exited with $($p.ExitCode)" }
}

function Get-InstalledProcesses {
    # Every process whose program file is inside <install>\python (the window, MCP servers, test sleepers).
    $prefix = (Join-Path $install 'python') + '\'
    @(Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith($prefix, 'OrdinalIgnoreCase') })
}

function Stop-InstalledProcesses {
    Get-InstalledProcesses | ForEach-Object { taskkill /T /F /PID $_.ProcessId 2>&1 | Out-Null }
    Wait-Until { @(Get-InstalledProcesses).Count -eq 0 } 30 | Out-Null
}

function Set-ThrowawayEnvironment {
    $script:savedEnv = @{}
    foreach ($k in $throwaway.Keys) {
        $script:savedEnv[$k] = [Environment]::GetEnvironmentVariable($k)
        [Environment]::SetEnvironmentVariable($k, $throwaway[$k])
    }
}

function Restore-Environment {
    foreach ($k in $script:savedEnv.Keys) { [Environment]::SetEnvironmentVariable($k, $script:savedEnv[$k]) }
}

function Start-InstalledApp {
    # Exactly what the Start Menu shortcut runs.
    (Start-Process -FilePath (Join-Path $install 'python\pythonw.exe') -WorkingDirectory $app -PassThru `
        -ArgumentList @('-E', '-s', "`"$app\caezen_app.py`"")).Id
}

function Test-AppMutexHeld {
    $m = $null
    if ([System.Threading.Mutex]::TryOpenExisting('CaezenHomeSingleInstance', [ref]$m)) { $m.Dispose(); return $true }
    return $false
}

$Installer = (Resolve-Path $Installer).Path
$install = Join-Path $env:LOCALAPPDATA 'Programs\Caezen'
$work = Join-Path $env:RUNNER_TEMP 'caezen-install-test'
if (-not $env:RUNNER_TEMP) { $work = Join-Path $env:TEMP 'caezen-install-test' }
if (Test-Path $work) { Remove-Item -Recurse -Force $work }
$data = Join-Path $work 'data'
New-Item -ItemType Directory -Force -Path $data | Out-Null
Set-Content -Path (Join-Path $data 'keep-me.txt') -Value 'user data'
Assert-That (-not (Test-Path $install)) 'no install folder before the test'
$realData = Join-Path $env:USERPROFILE '.claude\caezen'
New-Item -ItemType Directory -Force -Path $realData | Out-Null
$sentinel = Join-Path $realData 'installer-test-sentinel.txt'
Set-Content -Path $sentinel -Value 'user data'

# Install
Write-Host '== Install'
$silent = @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', "/LOG=$work\install.log")
Invoke-Installer $silent
$py = Join-Path $install 'python\python.exe'
$app = Join-Path $install 'app'
foreach ($rel in 'python\python.exe', 'python\pythonw.exe', 'app\caezen_app.py', 'app\caezen.ico', 'app\ui\index.html',
                 'app\INSTALLED.json', 'app\LICENSE', 'unins000.exe') {
    Assert-That (Test-Path (Join-Path $install $rel)) "installed: $rel"
}
$info = Get-Content (Join-Path $app 'INSTALLED.json') -Raw | ConvertFrom-Json
Assert-That ($info.version -eq $Version) "INSTALLED.json version is $Version (found $($info.version))"
Assert-That ($info.commit -match '^[0-9a-f]{40}$') 'INSTALLED.json has a commit sha'
Assert-That (-not (Test-Path (Join-Path $app 'test_caezen_app.py'))) 'tests are not shipped'

$lnk = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Caezen.lnk'
Assert-That (Test-Path $lnk) 'Start Menu shortcut exists'
Assert-That ((Split-Path -Leaf $lnk) -ceq 'Caezen.lnk') 'Start Menu shortcut is named Caezen.lnk'
$programs = Split-Path -Parent $lnk
Assert-That (-not (Test-Path (Join-Path $programs 'Caezen Home.lnk'))) 'no Caezen Home.lnk in the Start Menu'
$target = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
Assert-That ($target.TargetPath -eq (Join-Path $install 'python\pythonw.exe')) 'shortcut starts pythonw.exe from the install'
Assert-That ($target.Arguments -eq "-E -s `"$app\caezen_app.py`"") "shortcut arguments are -E -s and the app (found $($target.Arguments))"
Assert-That ($target.WorkingDirectory -eq $app) 'shortcut works in app\'
$aumid = & $py -I -c "import sys; sys.path.insert(0, sys.argv[1]); import set_shortcut_appid as s; print(s.read_app_id(s.Path(sys.argv[2])))" $app $lnk
Assert-That ($aumid -eq 'Caezen.Home') "shortcut AppUserModelID is Caezen.Home (found $aumid)"

# Smoke test from the installed copy: the real window, off-screen, on throwaway profile and data folders.
Write-Host '== Smoke test'
$home2 = Join-Path $work 'home'
$proj = Join-Path $work 'proj'
foreach ($d in "$home2\.claude\agents", "$home2\.claude\projects\smoke-proj", $proj, "$work\appdata", "$work\local", "$work\tmp") {
    New-Item -ItemType Directory -Force -Path $d | Out-Null
}
$projects = @(
    @{ key = 'smoke'; name = 'Smoke Project'; path = $proj; color = '#5b96ad'; keywords = @('smoke') },
    @{ key = 'misc'; name = 'Misc'; path = ''; color = '#888888'; keywords = @(); misc = $true })
ConvertTo-Json -InputObject $projects | Set-Content -Encoding utf8NoBOM (Join-Path $data 'projects.json')
'{}' | Set-Content -Encoding utf8NoBOM "$home2\.claude\settings.json"
"---`nname: smoke-agent`ndescription: A throwaway agent`nmodel: sonnet`n---`nDo nothing.`n" |
    Set-Content -Encoding utf8NoBOM "$home2\.claude\agents\smoke-agent.md"
# One chat transcript (compact JSON: the chat scanner looks for "type":"user" literally).
$chat = [ordered]@{ type = 'user'; message = @{ role = 'user'; content = 'hello' }; cwd = $proj
                    timestamp = '2026-01-01T00:00:00Z'; sessionId = '0000' }
ConvertTo-Json -InputObject $chat -Depth 5 -Compress | Set-Content -Encoding utf8NoBOM "$home2\.claude\projects\smoke-proj\0000.jsonl"
$trust = @{ projects = @{ $proj = @{ hasTrustDialogAccepted = $true } } }
$trust | ConvertTo-Json -Depth 5 | Set-Content -Encoding utf8NoBOM "$home2\.claude.json"

$throwaway = @{ USERPROFILE = $home2; HOME = $home2; APPDATA = "$work\appdata"; LOCALAPPDATA = "$work\local"; TEMP = "$work\tmp"
                TMP = "$work\tmp"; CAEZEN_HOME_DATA = $data; PYTHONDONTWRITEBYTECODE = '1'; CAEZEN_SMOKE = '1' }
Set-ThrowawayEnvironment
$report = Join-Path $work 'report.json'
$out = Join-Path $work 'smoke-output.txt'
try {
    $p = Start-Process -FilePath $py -WorkingDirectory $app -PassThru -RedirectStandardOutput $out -RedirectStandardError "$out.err" `
        -ArgumentList @('-E', '-s', "`"$app\caezen_app.py`"", '--variant', 'smoke', '--smoke-report', "`"$report`"", '--smoke-timeout', $SmokeTimeoutSeconds)
    if (-not $p.WaitForExit(($SmokeTimeoutSeconds + 60) * 1000)) {
        taskkill /T /F /PID $p.Id | Out-Null
        throw 'the smoke run did not finish in time'
    }
    $code = $p.ExitCode
} finally {
    Restore-Environment
}
foreach ($f in $out, "$out.err") { if (Test-Path $f) { Get-Content $f | Write-Host } }
Assert-That (Test-Path $report) "smoke report written (exit $code)"
$r = Get-Content $report -Raw | ConvertFrom-Json
$failed = @($r.checks | Where-Object { -not $_.ok })
$failed | ForEach-Object { Write-Host "failed check: $($_.name) $($_.detail)" }
Assert-That ([bool]$r.ok -and $failed.Count -eq 0 -and $r.checks.Count -ge 10) "smoke checks pass ($($r.checks.Count) checks)"
Assert-That ($code -eq 0) 'smoke run exited 0'

# Upgrade while another process (Claude Code's local-llm MCP server, say) runs from python\.
Write-Host '== Upgrade with a process running from python\'
$sleeper = Start-Process -FilePath $py -ArgumentList '-c', '"import time; time.sleep(600)"' -PassThru
Start-Sleep -Seconds 2
Assert-That (-not $sleeper.HasExited) 'a python.exe from the install is running'
Invoke-Installer $silent
Assert-That ($sleeper.WaitForExit(30000)) 'the upgrade stopped the process running from python\'
Assert-That (Test-Path $py) 'python is back after the upgrade'

# The in-app updater: silent upgrade with its exact flags. /LAUNCHAFTER starts the app again.
$updater = @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/CLOSEAPPLICATIONS', '/LAUNCHAFTER', "/LOG=$work\updater.log")

Write-Host '== Updater flags, app not running'
Set-ThrowawayEnvironment
try {
    Invoke-Installer $updater
    Assert-That (Wait-Until { @(Get-InstalledProcesses | Where-Object Name -eq 'pythonw.exe').Count -ge 1 } 60) '/LAUNCHAFTER started pythonw.exe from the install'
} finally { Restore-Environment }
Stop-InstalledProcesses
Assert-That (-not (Test-AppMutexHeld)) 'the app mutex is free after stopping the app'

Write-Host '== Updater flags, app running'
Set-ThrowawayEnvironment
try {
    $oldPid = Start-InstalledApp
    Assert-That (Wait-Until { Test-AppMutexHeld } 90) 'the running app holds its single-instance mutex'
    Invoke-Installer $updater
    Assert-That ($null -eq (Get-Process -Id $oldPid -ErrorAction SilentlyContinue)) 'the old app process was closed by the upgrade'
    Assert-That (Wait-Until { @(Get-InstalledProcesses | Where-Object { $_.Name -eq 'pythonw.exe' -and $_.ProcessId -ne $oldPid }).Count -ge 1 } 60) 'the app was relaunched'
} finally { Restore-Environment }
Stop-InstalledProcesses

# A silent install without /LAUNCHAFTER must not start the app.
Invoke-Installer $silent
Start-Sleep -Seconds 5
Assert-That (@(Get-InstalledProcesses).Count -eq 0) 'a silent install without /LAUNCHAFTER does not start the app'

# Upgrade: a module that is no longer shipped must not survive a reinstall.
Write-Host '== Reinstall over the top'
Set-Content (Join-Path $app 'stale_module.py') 'x = 1'
Set-Content (Join-Path $install 'python\stale.txt') 'x'
Invoke-Installer $silent
Assert-That (-not (Test-Path (Join-Path $app 'stale_module.py'))) 'old app files are removed on upgrade'
Assert-That (-not (Test-Path (Join-Path $install 'python\stale.txt'))) 'old python files are removed on upgrade'
Assert-That (Test-Path $py) 'python is back after upgrade'

# Uninstall
Write-Host '== Uninstall with a process running from python\'
# The "Start with Windows" shortcut the app makes in the Startup folder; uninstall must remove it.
$startupLnk = Join-Path ([Environment]::GetFolderPath('Startup')) 'Caezen.lnk'
Copy-Item -Force $lnk $startupLnk
Assert-That (Test-Path $startupLnk) 'a Startup shortcut exists before uninstall'
$sleeper = Start-Process -FilePath $py -ArgumentList '-c', '"import time; time.sleep(600)"' -PassThru
Start-Sleep -Seconds 2
Assert-That (-not $sleeper.HasExited) 'a python.exe from the install is running before uninstall'
$p = Start-Process -FilePath (Join-Path $install 'unins000.exe') -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART' -Wait -PassThru
Assert-That ($p.ExitCode -eq 0) 'uninstaller exited 0'
Assert-That (Wait-Until { -not (Test-Path $install) }) 'install folder is gone'
Assert-That ($sleeper.WaitForExit(30000)) 'the uninstaller stopped the process running from python\'
Assert-That (-not (Test-Path $lnk)) 'Start Menu shortcut is gone'
Assert-That (-not (Test-Path $startupLnk)) 'the Startup shortcut Caezen.lnk is gone'
Assert-That (Test-Path (Join-Path $data 'keep-me.txt')) 'the throwaway data folder survived'
Assert-That (Test-Path $sentinel) 'the real data folder (~\.claude\caezen) survived'
Remove-Item -Force $sentinel
Write-Host 'Install test passed.'

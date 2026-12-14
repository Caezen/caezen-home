<#
.SYNOPSIS
  Assembles the Caezen Home install folder: a relocatable Python 3.13 with the app's packages, plus the app code.

.DESCRIPTION
  Output is <OutDir>\Caezen Home\{python, app}. The Inno Setup script (caezen-home.iss) packs that folder.
  Needs: PowerShell 7, git, and uv on the PATH. Nothing is installed on this machine; Python is unpacked into a
  scratch folder and copied.

.EXAMPLE
  pwsh packaging/build.ps1 -Version 1.0.0 -OutDir dist
#>
param(
    [Parameter(Mandatory)][ValidatePattern('^\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?$')][string]$Version,
    [string]$OutDir = (Join-Path $PSScriptRoot '..\dist'),
    [string]$PythonVersion = '3.13.16'  # the one place the bundled Python is pinned (full patch version)
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

function Invoke-Native([string]$What, [scriptblock]$Command) {
    & $Command
    if ($LASTEXITCODE -ne 0) { throw "$What failed (exit $LASTEXITCODE)" }
}

$repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$OutDir = (Resolve-Path $OutDir).Path
$bundle = Join-Path $OutDir 'Caezen Home'
$scratch = Join-Path $OutDir '_scratch'
foreach ($p in $bundle, $scratch) { if (Test-Path $p) { Remove-Item -Recurse -Force $p } }
New-Item -ItemType Directory -Force -Path $bundle, $scratch | Out-Null

# 1. Python: a standalone CPython build from uv (python-build-standalone), not the embeddable zip.
Write-Host "== Python $PythonVersion"
$env:UV_PYTHON_INSTALL_DIR = Join-Path $scratch 'uvpython'
Invoke-Native 'uv python install' { uv python install $PythonVersion }
$found = (uv python find $PythonVersion --managed-python).Trim()
if (-not (Test-Path $found)) { throw "uv did not report a Python at '$found'" }
$pySrc = Split-Path $found
$py = Join-Path $bundle 'python'
Copy-Item -Recurse -Force $pySrc $py
# uv bookkeeping and the marker that blocks installing into this Python.
Remove-Item -Force -ErrorAction SilentlyContinue (Join-Path $py 'EXTERNALLY-MANAGED'), (Join-Path $py '.lock')
Get-ChildItem $py -Force -Filter '.*' -File | Remove-Item -Force
Get-ChildItem (Join-Path $py 'Lib') -Filter 'EXTERNALLY-MANAGED' -ErrorAction SilentlyContinue | Remove-Item -Force

Write-Host '== Packages'
Invoke-Native 'uv pip install' {
    uv pip install --python (Join-Path $py 'python.exe') --no-cache --require-hashes -r (Join-Path $PSScriptRoot 'requirements.lock')
}
# Scripts\*.exe launchers hold absolute paths, so they break when the folder moves; nothing uses them.
Remove-Item -Recurse -Force -ErrorAction SilentlyContinue (Join-Path $py 'Scripts')
# Parts of the standard library the app never uses (checked by the smoke test).
foreach ($d in 'Lib\test', 'Lib\idlelib', 'Lib\turtledemo') { Remove-Item -Recurse -Force -ErrorAction SilentlyContinue (Join-Path $py $d) }
Get-ChildItem $py -Recurse -Directory -Filter '__pycache__' | Remove-Item -Recurse -Force

# 2. The app: the tracked files at HEAD, minus tests and dev-only files.
Write-Host '== App'
$app = Join-Path $bundle 'app'
New-Item -ItemType Directory -Force -Path $app | Out-Null
$zip = Join-Path $scratch 'app.zip'
Invoke-Native 'git archive' { git -C $repo archive --format=zip -o $zip HEAD }
Expand-Archive -Path $zip -DestinationPath $app
$drop = @('test_*.py', 'conftest.py', 'local_ai_fakes.py', 'pytest.ini', 'requirements-dev.txt', 'make_icon.py',
          '.gitattributes', '.gitignore', 'CONTRIBUTING.md', 'SECURITY.md')
foreach ($pattern in $drop) { Get-ChildItem $app -File -Filter $pattern | Remove-Item -Force }
foreach ($dir in '.github', 'uitests', 'fixtures', 'claude-theme', 'assets') {
    Remove-Item -Recurse -Force -ErrorAction SilentlyContinue (Join-Path $app $dir)
}
Remove-Item -Force -ErrorAction SilentlyContinue (Join-Path $app 'scripts\merge-ready.sh')

$commit = (git -C $repo rev-parse HEAD).Trim()
[ordered]@{
    version  = $Version
    commit   = $commit
    built_at = [DateTime]::UtcNow.ToString("yyyy-MM-dd'T'HH:mm:ss'Z'")
} | ConvertTo-Json | Set-Content -Encoding utf8NoBOM (Join-Path $app 'INSTALLED.json')

# 3. Verify the bundle with its own interpreter, in isolated mode (no user site, no PYTHON* variables).
Write-Host '== Verify'
$bundledPy = Join-Path $py 'python.exe'
foreach ($f in 'python.exe', 'pythonw.exe') { if (-not (Test-Path (Join-Path $py $f))) { throw "$f is missing from the bundle" } }
$imports = "import webview, winpty, win32api, winotify, websockets, mcp; print('ok')"
Invoke-Native 'package import check' { & $bundledPy -I -c $imports }
Push-Location $app
try {
    Invoke-Native 'app import check' { & $bundledPy -I -c "import sys; sys.path.insert(0, '.'); import caezen_main, caezen_win; print('app ok')" }
} finally { Pop-Location }
Get-ChildItem $bundle -Recurse -Directory -Filter '__pycache__' | Remove-Item -Recurse -Force

Remove-Item -Recurse -Force $scratch
$mb = [math]::Round((Get-ChildItem $bundle -Recurse -File | Measure-Object Length -Sum).Sum / 1MB, 1)
Write-Host "Built $bundle ($mb MB), version $Version, commit $commit"

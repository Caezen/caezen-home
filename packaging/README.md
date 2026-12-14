# Windows installer

`CaezenHome-Setup-<version>.exe` installs Caezen Home for the current user (no admin) into
`%LOCALAPPDATA%\Programs\Caezen Home`:

```
python\            a relocatable CPython 3.13 with the packages from requirements.txt
app\               the repository's files at the tagged commit (no tests), plus INSTALLED.json
```

The Start Menu shortcut runs `python\pythonw.exe app\caezen_app.py` with the AppUserModelID `Caezen.Home`.
The uninstaller removes the install folder only; your data in `%USERPROFILE%\.claude\caezen` is never touched.

## Files

- `build.ps1` builds `dist\Caezen Home\` (needs PowerShell 7, git, uv) and checks that the bundle imports.
- `caezen-home.iss` is the Inno Setup 6 script. The `AppId` GUID in it must never change.
- `install-test.ps1` installs the result on a CI runner, runs the app's smoke test from the installed copy,
  reinstalls over the top, uninstalls, and checks the data folder survived. Do not run it on a machine that has
  Caezen Home installed.

## Build locally (without installing)

```powershell
pwsh packaging/build.ps1 -Version 1.0.0 -OutDir dist
iscc /DAppVersion=1.0.0 "/DSourceDir=$PWD\dist\Caezen Home" "/DOutputDir=$PWD\dist" packaging\caezen-home.iss
```

## Updater switches

`Setup.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS /LAUNCHAFTER` upgrades in place and starts
the new version when it finishes. `/LAUNCHAFTER` is ours; without it a silent install does not launch the app.

## The workflow (`.github/workflows/release.yml`)

- Push a tag `vX.Y.Z` (or `vX.Y.Z-rc.1`): build, test-install, then create a **draft** GitHub release with the
  installer and a `.sha256` file (marked pre-release when the version has a `-` part). You publish it by hand.
- Run it manually (Actions, release, Run workflow, give a version): same build and tests, installer kept as a
  workflow artifact only.
- Pull requests that change `packaging/` or the workflow run the build and tests too.

## Signing

Signing is off until these exist in the repository settings; with any missing, the log says signing was skipped and
the installer is unsigned:

- secrets `AZURE_TENANT_ID`, `AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET`
- variables `TRUSTED_SIGNING_ENDPOINT`, `TRUSTED_SIGNING_ACCOUNT`, `TRUSTED_SIGNING_PROFILE`

Only the installer is signed (with `azure/trusted-signing-action`); the uninstaller stays unsigned.

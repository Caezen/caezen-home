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
- `bump_requirements.py` and `uv-requirements.lock` support the refresh workflow and the pinned, hashed uv install.
- `requirements.lock` is `requirements.txt` with every dependency pinned and hashed; the build installs from it
  with `--require-hashes`. Python is pinned to a full version (`$PythonVersion` in `build.ps1`) and CI installs a hash-pinned uv.
- `install-test.ps1` installs the result on a CI runner and checks: layout and shortcut, the app's smoke test from
  the installed copy, upgrade with a process running from `python\`, the updater's exact flags with the app running
  and not running, reinstall over the top, uninstall, and that your data survived (it writes a sentinel into the
  real `%USERPROFILE%\.claude\caezen`). Only run it on a disposable machine.

## Build locally (without installing)

```powershell
pwsh packaging/build.ps1 -Version 1.0.0 -OutDir dist
iscc /DAppVersion=1.0.0 "/DSourceDir=$PWD\dist\Caezen Home" "/DOutputDir=$PWD\dist" packaging\caezen-home.iss
```

## Refreshing the lock file

When `requirements.txt` changes, regenerate the lock (CI fails if it is stale):

```powershell
uv pip compile requirements.txt --generate-hashes --python-version 3.13 --python-platform x86_64-pc-windows-msvc -o packaging/requirements.lock
```

Use the uv version in `packaging/uv-requirements.lock` (installed with `--require-hashes` in CI) so the file
comes out byte-identical. To change that uv version, regenerate that file the same way (`echo uv==X.Y.Z | uv pip
compile - --generate-hashes --python-version 3.13 --python-platform x86_64-pc-windows-msvc -o packaging/uv-requirements.lock`).

### Keeping dependencies current (no Dependabot for pip)

Dependabot cannot regenerate a `uv pip compile` lock, so a pip bump from it would fail the stale-lock check forever.
Instead:

- The `refresh-requirements` workflow runs monthly (and on demand): it raises every pin in `requirements.txt`,
  regenerates the lock and opens a pull request.
- Security: Dependabot security alerts still open a PR that changes `requirements.txt`. On that PR, run the
  `refresh-requirements` workflow by hand with the PR's branch name in `branch`; it regenerates the lock on that branch.
- Pull requests and commits made by workflows with the built-in token do not start CI. Close and reopen the PR to run
  the checks. The repository setting "Allow GitHub Actions to create and approve pull requests" must be on.

## Updater switches

`Setup.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS /LAUNCHAFTER` upgrades in place and starts
the new version when it finishes. `/LAUNCHAFTER` is ours and only acts in a silent install (an interactive one has
the finish-page tick box); without it a silent install does not launch the app. Setup waits up to 30 s for the old
window to release its single-instance mutex, then stops any process running from `python\` (the uninstaller does the same) (Claude Code's
`local-llm` MCP server also uses that Python). The install folder must be named `Caezen Home`, even with `/DIR`.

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

Signing only happens on tag builds; pull requests and manual runs never receive the secrets. Only the installer is signed (with `azure/trusted-signing-action`); the uninstaller stays unsigned.

## Known leftover on uninstall

If you registered the `local-llm` MCP server in Claude Code from the installed app, that registration points at
`python\python.exe` inside the install folder. Uninstalling removes the folder but not the registration, so Claude
Code will show that server as failing until it is removed or re-registered.

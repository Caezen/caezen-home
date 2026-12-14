# Releasing Caezen Home

How to cut a release. The build, the test install and the draft release are done by
`.github/workflows/release.yml`. You only tag, check and publish.

## Cut a release

1. Merge everything for the release into `main`. Check that CI on `main` is green.
2. Tag the commit on `main` and push the tag:

       git checkout main
       git pull
       git tag v1.0.0
       git push origin v1.0.0

   Use `vX.Y.Z` for a normal release and `vX.Y.Z-rc.N` (for example `v1.1.0-rc.1`) for a pre-release. The workflow
   refuses a tag that is not on `main`.
3. The workflow builds the installer, test-installs it on a runner (install, smoke test, upgrade, uninstall, data
   kept), signs it if signing is set up, writes the `.sha256` file and creates a **draft** release. It never
   publishes by itself. A tag with a `-` in it is marked as a pre-release.
4. Open the draft on the [releases page](https://github.com/Caezen/caezen-home/releases). Check:
   - the assets: `CaezenHome-Setup-<version>.exe` and `CaezenHome-Setup-<version>.exe.sha256`;
   - the notes (they are generated from the pull requests; edit them so a new user can read them);
   - the hash: `Get-FileHash` on the downloaded `.exe` matches the `.sha256` file.
5. Publish it: **Publish release** in the GitHub UI, or

       gh release edit v1.0.0 --draft=false

6. Installed copies find it within 6 hours (they check every 6 hours). A stable release reaches everyone. A
   pre-release reaches only people who turned on **Get pre-release versions** in Settings.

Update `CHANGELOG.md` before you tag: rename `unreleased` to the date.

## Version numbers

The version comes only from the tag. Nothing in the code holds it. The workflow writes it into the installer and
into `INSTALLED.json` inside the install. Do not edit a version number by hand anywhere.

## Signing

Signing is off until the Azure Trusted Signing secrets and variables exist in the repository settings. With any
missing, the workflow logs that it skipped signing and the installer is unsigned, so Windows SmartScreen warns
people. The names and the steps are in [packaging/README.md](../packaging/README.md#signing). Signing only
happens on tag builds.

## When requirements.txt changes

The installer is built from `packaging/requirements.lock`, and CI fails if it is stale. Regenerate it with the
command in [packaging/README.md](../packaging/README.md#refreshing-the-lock-file), using the uv version pinned in
`release.yml`, and commit it with the change.

## Pulling a bad release

Installed copies only move forward. They never go back to an older version.

- Edit the release and tick **Set as a pre-release**, or delete it. Copies that have not updated yet then stop
  being offered it (stable-channel copies ignore pre-releases). Copies that already updated keep it.
- Fix the problem, then tag a **higher** version (`v1.0.1`) and publish that. This is the only way to move people
  off a bad version.
- Do not reuse or move a tag.

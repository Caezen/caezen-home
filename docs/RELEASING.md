# Releasing Caezen Home

How to cut a release. The build, the test install and the draft release are done by
`.github/workflows/release.yml`. You only tag, check and publish.

## Cut a release

1. Merge everything for the release into `main`, including any open `refresh-requirements` pull request (see
   below). Check that CI on `main` is green.
2. In `CHANGELOG.md`, rename `## [Unreleased]` to `## [1.0.0] - YYYY-MM-DD` (the real version and date), add a fresh
   empty `## [Unreleased]` above it, and merge that.
3. Tag the commit on `main` and push the tag:

       git checkout main
       git pull
       git tag v1.0.0
       git push origin v1.0.0

   Use `vX.Y.Z` for a normal release and `vX.Y.Z-rc.N` (for example `v1.1.0-rc.1`) for a pre-release. The workflow
   refuses a tag that is not on `main`.
4. The workflow builds the installer, test-installs it on a runner (install, smoke test, upgrade, uninstall, data
   kept), signs it if signing is set up, writes the `.sha256` file and creates a **draft** release. It never
   publishes by itself. A tag with a `-` in it is marked as a pre-release.
5. Open the draft on the [releases page](https://github.com/Caezen/caezen-home/releases). Check:
   - the assets: `CaezenHome-Setup-<version>.exe` and `CaezenHome-Setup-<version>.exe.sha256`;
   - the notes (they are generated from the pull requests; edit them so a new user can read them);
   - the hash: `Get-FileHash` on the downloaded `.exe` matches the `.sha256` file.
6. Publish it: **Publish release** in the GitHub UI, or

       gh release edit v1.0.0 --draft=false

7. Running installed copies with update checks on see it within 6 hours. Others see it 30 seconds after their next
   start. A stable release reaches everyone. A pre-release reaches only people who turned on **Get pre-release
   versions** in Settings.

### Dry run

Actions > release > Run workflow, with a version. It does the same build and test install, but keeps the installer
as a workflow artifact only and makes no release. Use it to check a change to `packaging/` or the workflow.

### If the tag build fails

No release exists, so nothing has been published. Fix the problem on `main`, delete the unpublished tag
(`git push origin :refs/tags/v1.0.0` and `git tag -d v1.0.0`) and tag again. The rule below, never to reuse or move
a tag, applies to published releases only.

## Version numbers

The version comes only from the tag. Nothing in the code holds it. The workflow writes it into the installer and
into `INSTALLED.json` inside the install. Do not edit a version number by hand anywhere.

## Signing

Signing is off until the Azure Trusted Signing secrets and variables exist in the repository settings. With any
missing, the workflow logs that it skipped signing and the installer is unsigned, so Windows SmartScreen warns
people. The names and the steps are in [packaging/README.md](../packaging/README.md#signing). Signing only
happens on tag builds.

## When requirements.txt changes

The installer is built from `packaging/requirements.lock`, and a stale lock fails the tag build. Do not edit it
by hand. The `refresh-requirements` workflow keeps both files in step:

- It runs on the 3rd of each month, or by hand (Actions > refresh-requirements > Run workflow). It raises every pin
  in `requirements.txt`, regenerates the hashed lock and opens a pull request named
  `chore/refresh-requirements-YYYYMMDD`.
- For a Dependabot security pull request that changed `requirements.txt`, run it by hand with that PR's branch name in
  `branch`. It then only regenerates the lock on that branch.
- Pull requests and pushes made by the workflow do not start CI. Close and reopen the pull request, or push an empty
  commit, to get the checks.
- The repository setting "Allow GitHub Actions to create and approve pull requests" must be on.
- Merge the refresh before you cut a release.

The details, and the manual command, are in
[packaging/README.md](../packaging/README.md#refreshing-the-lock-file). The uv version used is pinned in
`packaging/uv-requirements.lock`, which CI installs with `--require-hashes`.

## Pulling a bad release

Installed copies only move forward. They never go back to an older version.

- Edit the release and tick **Set as a pre-release**, or delete it. Copies that have not updated yet then stop
  being offered it (stable-channel copies ignore pre-releases). Copies that already updated keep it.
- Fix the problem, then tag a **higher** version (`v1.0.1`) and publish that. This is the only way to move people
  off a bad version.
- Do not reuse or move the tag of a published release.

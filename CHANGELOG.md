# Changelog

All notable changes to Caezen. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Fixed

- Chats, and the window Restart opens, now get the PATH as Windows has it, so a tool installed while Caezen is running
  is found without quitting the app.
- The Usage page now weights Claude Opus 5.6 and Sonnet 5.6 at their own prices, so their cache reads no longer count
  for 2.5 and 2 times too much.

## [1.0.0] - 2026-12-14

The first public release, for Windows 10 and 11 (64-bit).

### Added

- Your Claude Code chats grouped under projects you set up, with open, rename, archive and search.
- Terminal tabs inside the app for the chats you have open, so they stay in one window.
- A Settings page for themes, notifications, usage alerts, new-chat defaults and your Projects folder.
- Local AI (optional): hand bulky reading to a model on your own computer, through a setup wizard in Settings.
- Sync of your project list between computers through a claude-memory repository (optional).
- A Windows installer. It installs for your user, needs no admin rights and includes its own Python.
- In-app updates for installed copies: a banner offers new releases and installs one when you press **Update now**.
  Downloads come only from GitHub, are checked against the release's SHA-256 file (which catches corrupt or altered
  downloads, not a replaced release) and have their Windows signature checked: valid or unsigned is allowed for
  now, anything else is refused. You can turn the checks off, or opt in to pre-release versions, in Settings.

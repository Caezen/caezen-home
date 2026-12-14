"""How this copy of Caezen Home was put on the computer, and its version.

  installed  laid down by the installer: <app>/INSTALLED.json holds {"version", "commit", "built_at"} and there is no .git
  git        a git checkout (the developer's way): updates itself from GitHub
  plain      neither (a downloaded zip, say)

Installed mode turns off everything that changes the app's own files or packages: the git auto-update, the "new code"
banner and the package installs. A new version arrives as a new installer instead; `updates_from_installer()` is the one
question the updater asks, and `self_modifying()` is the one every other switch asks.

parse_version is semver 2.0: 1.0.0-rc.1 sorts before 1.0.0, build metadata (+x) is ignored, a leading "v" is allowed.
"""
import functools
import json
import logging
import re
import subprocess
from pathlib import Path
from typing import NamedTuple

log = logging.getLogger("caezen_app")

INSTALLED_FILE = "INSTALLED.json"
UNKNOWN = "unknown"
INSTALLED, GIT, PLAIN = "installed", "git", "plain"
INSTALLED_NOTE = "This copy was installed with the installer, so new versions come as a new installer, not from GitHub."

_NUM = r"(0|[1-9]\d*)"
_ID = r"(?:0|[1-9]\d*|\d*[A-Za-z-][0-9A-Za-z-]*)"
_SEMVER = re.compile(rf"^v?{_NUM}\.{_NUM}\.{_NUM}(?:-({_ID}(?:\.{_ID})*))?(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$")


class Version(NamedTuple):
    major: int
    minor: int
    patch: int
    pre: tuple = ()  # the pre-release identifiers: ints and strings; empty for a release

    def _key(self):
        # a release outranks any of its pre-releases; numeric identifiers rank below text ones; a longer list wins a tie
        pre = (1, ()) if not self.pre else (0, tuple((0, p, "") if isinstance(p, int) else (1, 0, p) for p in self.pre))
        return (self.major, self.minor, self.patch, pre)

    def __lt__(self, other):  # tuple's own comparisons would compare the fields, so all four are spelled out
        return self._key() < other._key()

    def __gt__(self, other):
        return self._key() > other._key()

    def __le__(self, other):
        return self._key() <= other._key()

    def __ge__(self, other):
        return self._key() >= other._key()

    def __eq__(self, other):
        return isinstance(other, Version) and self._key() == other._key()

    __hash__ = tuple.__hash__

    def __str__(self):
        core = f"{self.major}.{self.minor}.{self.patch}"
        return core + ("-" + ".".join(str(p) for p in self.pre) if self.pre else "")


def parse_version(text) -> Version:
    """The Version for a semver string; ValueError when it isn't one."""
    match = _SEMVER.match(text.strip()) if isinstance(text, str) else None
    if not match:
        raise ValueError(f"not a semantic version: {text!r}")
    major, minor, patch, pre = match.groups("")[0:4]
    ids = tuple(int(p) if p.isdigit() else p for p in pre.split(".")) if pre else ()
    return Version(int(major), int(minor), int(patch), ids)


def parse_version_or_oldest(text) -> Version:
    """parse_version, except that anything that isn't a version (such as "unknown") ranks below every release."""
    try:
        return parse_version(text)
    except ValueError:
        return Version(0, 0, 0, (0,))


class InstallInfo(NamedTuple):
    mode: str      # installed | git | plain
    version: str   # installed: INSTALLED.json's; otherwise `git describe` text, or "unknown"
    commit: str    # installed: INSTALLED.json's; git: HEAD; else ""
    app_dir: Path


def _app_dir(app_dir) -> Path:
    return Path(app_dir) if app_dir is not None else Path(__file__).resolve().parent


def _read_installed(app_dir: Path):
    """The parsed INSTALLED.json as a dict, or None when there is no such file. A file that is there but can't be read,
    parsed or has no semver version still means an installed copy (fail safe: never self-modify), with version "unknown"."""
    path = app_dir / INSTALLED_FILE
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))  # an installer tool may write a BOM
        parse_version(data["version"])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        log.warning("%s is unreadable (%s); treating this copy as installed, version unknown", path, exc)
        return {"version": UNKNOWN, "commit": ""}
    return data


def install_mode(app_dir=None) -> str:
    """installed, git or plain; reads two paths and one small file, runs nothing."""
    folder = _app_dir(app_dir)
    if (folder / ".git").exists():  # a directory, or the file a worktree has
        return GIT
    return INSTALLED if _read_installed(folder) is not None else PLAIN


def install_info(app_dir=None, run=subprocess.run, with_commit=False) -> InstallInfo:
    """Mode, version and commit. Git and plain mode run git (up to 5 s): call this off the UI thread. Installed mode's commit
    is free; git mode's costs one more git call, so it is only read with with_commit."""
    folder = _app_dir(app_dir)
    mode = install_mode(folder)
    if mode == INSTALLED:
        data = _read_installed(folder)
        return InstallInfo(mode, str(data["version"]).strip(), str(data.get("commit") or ""), folder)
    from caezen_settings import app_version  # late: caezen_settings is large and install_mode must stay cheap
    commit = ""
    if mode == GIT and with_commit:
        try:
            done = run(["git", "-C", str(folder), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=5,
                       stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            commit = (done.stdout or "").strip() if done.returncode == 0 else ""
        except (OSError, subprocess.SubprocessError):
            pass
    return InstallInfo(mode, app_version(folder, run), commit, folder)


@functools.lru_cache(maxsize=1)
def _this_mode() -> str:
    return install_mode()


def current_mode() -> str:
    """The mode of the folder this code runs from, read once."""
    return _this_mode()


def self_modifying() -> bool:
    """May this copy change its own files or packages (git pull, package installs, the new-code banner)? Not when installed."""
    return _this_mode() != INSTALLED


def updates_from_installer() -> bool:
    """True when new versions arrive as a new installer. The updater that downloads and runs one hooks in here."""
    return _this_mode() == INSTALLED

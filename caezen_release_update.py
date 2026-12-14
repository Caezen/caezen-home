"""Finding, downloading and starting a new installer for an installed copy of Caezen Home (see caezen_install).

The contract with the installer: releases on github.com/Caezen/caezen-home are tagged v<semver> and carry the assets
CaezenHome-Setup-<version>.exe and CaezenHome-Setup-<version>.exe.sha256 (content "<64 hex>  <file name>"). This module
does the work that has no window or settings in it, so it can be tested with a fake `opener` (no network):

  check(current, prerelease, opener)       -> {"state": uptodate|available|failed, "message", "release"}
  download_installer(release, opener, ...)  -> Path of a verified installer in a fresh temp folder; ReleaseError otherwise
  installer_command(path)                   -> the exact silent-upgrade command line

An `opener(url, headers, timeout)` returns a response with .status, .headers, .url (after redirects) and .read(n), and
works as a context manager; HTTP errors are raised as urllib.error.HTTPError. Nothing here installs anything.
"""
import hashlib
import json
import logging
import re
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import NamedTuple
from urllib.parse import urlparse

from caezen_install import Version, parse_version

log = logging.getLogger("caezen_app")

REPO = "Caezen/caezen-home"
API = f"https://api.github.com/repos/{REPO}"
LATEST_URL = f"{API}/releases/latest"
LIST_URL = f"{API}/releases?per_page=10"
RELEASE_PAGE = f"https://github.com/{REPO}/"
DOWNLOAD_PREFIX = f"https://github.com/{REPO}/releases/download/"
TIMEOUT = 10
MAX_INSTALLER_BYTES = 300 * 1024 * 1024
MAX_HASH_BYTES = 4096
SILENT_FLAGS = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS", "/LAUNCHAFTER"]
DETACHED = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
_HEX64 = re.compile(r"^[0-9a-fA-F]{64}$")


UNKNOWN = Version(0, 0, 0, (0,))  # a copy whose version can't be read (a damaged INSTALLED.json): older than every release


class ReleaseError(Exception):
    """A plain-English reason an update could not be checked, downloaded or started. Nothing was applied."""


class Release(NamedTuple):
    version: Version
    tag: str
    html_url: str
    installer_name: str
    installer_url: str
    installer_size: int
    sha_url: str


def user_agent(current: str) -> str:
    return f"CaezenHome/{current}"


def trusted_host(url: str, final: bool = False) -> bool:
    """https only; github.com always, and GitHub's own file hosts once a download has been redirected there."""
    parts = urlparse(url)
    host = (parts.hostname or "").lower()
    if parts.scheme != "https":
        return False
    if host == "github.com":
        return True
    return final and (host.endswith(".githubusercontent.com") or host == "githubusercontent.com")


def trusted_page(url) -> bool:
    return isinstance(url, str) and url.startswith(RELEASE_PAGE) and trusted_host(url)


class _SafeRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not trusted_host(newurl, final=True):
            raise urllib.error.URLError(f"redirected to an untrusted address: {urlparse(newurl).hostname}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def default_opener(url: str, headers: dict, timeout: float = TIMEOUT):
    request = urllib.request.Request(url, headers=headers)
    return urllib.request.build_opener(_SafeRedirects).open(request, timeout=timeout)


def _headers(current: str, accept: str) -> dict:
    return {"User-Agent": user_agent(current), "Accept": accept}


def _get_json(url: str, current: str, opener):
    try:
        with opener(url, _headers(current, "application/vnd.github+json"), TIMEOUT) as resp:
            return json.loads(resp.read(5 * 1024 * 1024).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 429):
            raise ReleaseError("GitHub is limiting requests right now; will try again later.") from exc
        raise ReleaseError(f"GitHub answered {exc.code}.") from exc
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        raise ReleaseError("Couldn't reach GitHub; will try again later.") from exc
    except ValueError as exc:
        raise ReleaseError("GitHub's answer wasn't readable.") from exc


def release_from(data) -> "Release | None":
    """The Release for one GitHub release object, or None when it is a draft, has no valid v<semver> tag, a link we won't
    follow, or lacks either asset under exactly the contract's names."""
    if not isinstance(data, dict) or data.get("draft"):
        return None
    tag = data.get("tag_name")
    if not isinstance(tag, str) or not tag.startswith("v"):
        return None
    try:
        version = parse_version(tag)
    except ValueError:
        return None
    name = f"CaezenHome-Setup-{tag[1:]}.exe"
    assets = {a.get("name"): a for a in data.get("assets") or [] if isinstance(a, dict)}
    exe, sha = assets.get(name), assets.get(name + ".sha256")
    page = data.get("html_url")
    if not exe or not sha or not trusted_page(page):
        return None
    urls = (exe.get("browser_download_url"), sha.get("browser_download_url"))
    if not all(isinstance(u, str) and u.startswith(DOWNLOAD_PREFIX) and trusted_host(u) for u in urls):
        return None
    size = exe.get("size")
    return Release(version, tag, page, name, urls[0], size if isinstance(size, int) else 0, urls[1])


def newest(releases, current: Version, prerelease: bool) -> "Release | None":
    """The highest valid release; a pre-release only when asked for. None when nothing is newer than `current`."""
    best = None
    for data in releases:
        if not prerelease and isinstance(data, dict) and data.get("prerelease"):
            continue
        rel = release_from(data)
        if rel and (best is None or rel.version > best.version):
            best = rel
    return best if best and best.version > current else None


def check(current: str, prerelease: bool = False, opener=default_opener) -> dict:
    """One look at GitHub. {"state": "uptodate"|"available"|"failed", "message", "release": Release|None}. Never raises."""
    try:
        have = UNKNOWN if str(current).strip().lower() in ("", "unknown") else parse_version(current)
        data = _get_json(LIST_URL if prerelease else LATEST_URL, current, opener)
        found = newest(data if prerelease and isinstance(data, list) else [data], have, prerelease)
    except ReleaseError as exc:
        log.info("release check: %s", exc)
        return {"state": "failed", "message": str(exc), "release": None}
    except ValueError:
        return {"state": "failed", "message": f"This copy's version ({current}) isn't one the updater understands.", "release": None}
    except Exception:
        log.exception("release check crashed")
        return {"state": "failed", "message": "Couldn't check for updates.", "release": None}
    if found is None:
        log.info("release check: up to date (%s)", current)
        return {"state": "uptodate", "message": f"You're up to date ({current})", "release": None}
    log.info("release check: %s is available (have %s)", found.version, current)
    return {"state": "available", "message": f"Version {found.version} is available", "release": found}


def parse_hash(text: str, name: str) -> str:
    """The SHA-256 from a `<64 hex>  <file name>` line for exactly this file name; ReleaseError otherwise."""
    for line in text.splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) == 2 and parts[1].lstrip("*") == name and _HEX64.match(parts[0]):
            return parts[0].lower()
    raise ReleaseError("The checksum file doesn't match the installer, so it was not used.")


def _open_checked(url: str, current: str, opener):
    resp = opener(url, _headers(current, "application/octet-stream"), TIMEOUT)
    final = getattr(resp, "url", url)
    if not trusted_host(final, final=True):
        resp.close()
        raise ReleaseError("The download was redirected somewhere unexpected, so it was not used.")
    return resp


def _fetch_hash(release: Release, current: str, opener) -> str:
    try:
        with _open_checked(release.sha_url, current, opener) as resp:
            text = resp.read(MAX_HASH_BYTES + 1)
    except urllib.error.HTTPError as exc:
        raise ReleaseError(f"Couldn't fetch the checksum (GitHub answered {exc.code}).") from exc
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        raise ReleaseError("Couldn't fetch the checksum.") from exc
    if len(text) > MAX_HASH_BYTES:
        raise ReleaseError("The checksum file is not the size it should be.")
    return parse_hash(text.decode("utf-8", "replace"), release.installer_name)


def signature_status(path: Path, run=subprocess.run) -> str:
    """Authenticode status of the file as PowerShell reports it (Valid, NotSigned, HashMismatch, ...); "" if it can't be read."""
    cmd = ["powershell", "-NoProfile", "-NonInteractive", "-Command",
           "(Get-AuthenticodeSignature -LiteralPath $args[0]).Status", str(path)]
    try:
        done = run(cmd, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return ""
    return (done.stdout or "").strip() if done.returncode == 0 else ""


def download_installer(release: Release, current: str, opener=default_opener, progress=lambda done, total: None,
                       run=subprocess.run, cap: int = MAX_INSTALLER_BYTES, mkdtemp=tempfile.mkdtemp) -> Path:
    """Downloads the installer to a fresh temp folder and verifies it; the folder is removed again on any failure."""
    if release.installer_size > cap:
        raise ReleaseError("The installer is larger than expected, so it was not downloaded.")
    folder = Path(mkdtemp(prefix="caezen-update-"))
    try:
        expected = _fetch_hash(release, current, opener)
        target = folder / release.installer_name
        log.info("update: downloading %s", release.installer_url)
        try:
            with _open_checked(release.installer_url, current, opener) as resp:
                total = int((resp.headers.get("Content-Length") or 0)) or release.installer_size
                if total > cap:
                    raise ReleaseError("The installer is larger than expected, so it was not downloaded.")
                digest, got = hashlib.sha256(), 0
                with open(target, "wb") as out:
                    while True:
                        chunk = resp.read(256 * 1024)
                        if not chunk:
                            break
                        got += len(chunk)
                        if got > cap:
                            raise ReleaseError("The installer is larger than expected, so it was not downloaded.")
                        digest.update(chunk)
                        out.write(chunk)
                        progress(got, total)
        except urllib.error.HTTPError as exc:
            raise ReleaseError(f"The download failed (GitHub answered {exc.code}).") from exc
        except (urllib.error.URLError, OSError, TimeoutError) as exc:
            raise ReleaseError("The download was interrupted.") from exc
        if digest.hexdigest() != expected:
            raise ReleaseError("The downloaded installer doesn't match its checksum, so it was not used.")
        log.info("update: checksum verified (%s)", expected)
        status = signature_status(target, run)
        if status == "Valid":
            log.info("update: installer has a valid signature")
        elif status not in ("NotSigned", ""):
            raise ReleaseError(f"The installer's signature is not valid ({status}), so it was not used.")
        else:
            log.info("update: installer is not signed (%s)", status or "unknown")
        return target
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise


def installer_command(path) -> list:
    """The silent upgrade: Inno closes the running app (AppMutex) and starts it again after installing."""
    return [str(path), *SILENT_FLAGS]


def start_installer(path, popen=subprocess.Popen) -> None:
    """Runs the installer detached with no window of its own. ReleaseError when it can't be started."""
    try:
        popen(installer_command(path), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
              close_fds=True, creationflags=DETACHED)
    except OSError as exc:
        raise ReleaseError("Couldn't start the installer.") from exc

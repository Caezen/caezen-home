"""Tests for caezen_release_update: finding the newest release, and downloading and verifying its installer, all with a
fake HTTP layer (no network). Names and numbers are invented."""
import hashlib
import io
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

import caezen_release_update as ru
from caezen_install import parse_version

BASE = "https://github.com/Caezen/caezen-home/releases/download/"
BODY = b"installer bytes " * 100
HASH = hashlib.sha256(BODY).hexdigest()


class Resp(io.BytesIO):
    def __init__(self, data, url="", length=None):
        super().__init__(data)
        self.url = url
        self.headers = {} if length is None else {"Content-Length": str(length)}
        self.status = 200


def release(tag="v1.1.0", pre=False, draft=False, exe=True, sha=True, html=None):
    name = f"CaezenHome-Setup-{tag[1:]}.exe"
    assets = []
    if exe:
        assets.append({"name": name, "size": len(BODY), "browser_download_url": f"{BASE}{tag}/{name}"})
    if sha:
        assets.append({"name": name + ".sha256", "size": 90, "browser_download_url": f"{BASE}{tag}/{name}.sha256"})
    return {"tag_name": tag, "prerelease": pre, "draft": draft, "assets": assets,
            "html_url": html or f"https://github.com/Caezen/caezen-home/releases/tag/{tag}"}


class Net:
    """A fake opener: url -> bytes, an exception, or a (bytes, final url) pair. Records every request."""
    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def __call__(self, url, headers, timeout):
        self.calls.append((url, headers, timeout))
        what = self.routes[url]
        if isinstance(what, Exception):
            raise what
        data, final = what if isinstance(what, tuple) else (what, url)
        return Resp(data, final)


def js(obj):
    return json.dumps(obj).encode()


def http(code):
    return urllib.error.HTTPError("u", code, "x", {}, None)


def test_a_newer_stable_release_is_available_and_the_request_is_polite():
    net = Net({ru.LATEST_URL: js(release("v1.1.0"))})
    r = ru.check("1.0.0", False, net)
    assert r["state"] == "available" and r["message"] == "Version 1.1.0 is available"
    assert str(r["release"].version) == "1.1.0" and r["release"].installer_name == "CaezenHome-Setup-1.1.0.exe"
    url, headers, timeout = net.calls[0]
    assert headers == {"User-Agent": "CaezenHome/1.0.0", "Accept": "application/vnd.github+json"} and timeout == 10


@pytest.mark.parametrize("have", ["1.1.0", "2.0.0"])
def test_equal_or_older_releases_mean_up_to_date(have):
    r = ru.check(have, False, Net({ru.LATEST_URL: js(release("v1.1.0"))}))
    assert r["state"] == "uptodate" and r["message"] == f"You're up to date ({have})" and r["release"] is None


def test_prerelease_opt_in_picks_the_highest_non_draft_by_semver():
    listing = [release("v1.2.0", draft=True), release("v1.1.0-rc.1", pre=True), release("v1.1.0"), release("v1.0.5")]
    net = Net({ru.LIST_URL: js(listing)})
    assert ru.check("1.0.0", True, net)["release"].tag == "v1.1.0"
    listing = [release("v1.2.0-rc.1", pre=True), release("v1.1.0")]
    assert ru.check("1.0.0", True, Net({ru.LIST_URL: js(listing)}))["release"].tag == "v1.2.0-rc.1"
    assert ru.check("1.0.0", False, Net({ru.LATEST_URL: js(release("v1.1.0"))}))["release"].tag == "v1.1.0"


def test_stable_channel_never_takes_a_prerelease():
    r = ru.check("1.0.0", False, Net({ru.LATEST_URL: js(release("v1.2.0-rc.1", pre=True))}))
    assert r["state"] == "uptodate"


def test_an_unknown_current_version_is_older_than_any_release():
    assert ru.check("unknown", False, Net({ru.LATEST_URL: js(release("v0.0.1"))}))["state"] == "available"


@pytest.mark.parametrize("bad", [release(sha=False), release(exe=False), release(tag="1.1.0"), release(tag="vx"),
                                 release(html="https://evil.example/Caezen/caezen-home/x")])
def test_a_release_without_both_exact_assets_or_with_a_bad_link_is_never_offered(bad):
    r = ru.check("1.0.0", False, Net({ru.LATEST_URL: js(bad)}))
    assert r["state"] in ("uptodate", "pending") and r["release"] is None


def test_assets_must_match_the_contract_names_for_that_version():
    rel = release("v1.1.0")
    rel["assets"][0]["name"] = "CaezenHome-Setup-1.0.0.exe"
    assert ru.release_from(rel) is None
    rel = release("v1.1.0")
    rel["assets"][1]["browser_download_url"] = "https://evil.example/Caezen/caezen-home/releases/download/x"
    assert ru.release_from(rel) is None


@pytest.mark.parametrize("err", [http(403), http(429), http(500), urllib.error.URLError("offline"), TimeoutError()])
def test_rate_limit_and_offline_fail_quietly(err):
    r = ru.check("1.0.0", False, Net({ru.LATEST_URL: err}))
    assert r["state"] == "failed" and r["release"] is None and r["message"]


def test_unreadable_answer_fails_quietly():
    assert ru.check("1.0.0", False, Net({ru.LATEST_URL: b"<html>"}))["state"] == "failed"


def rel_and_net(body=BODY, hash_text=None, final=None, size=None):
    rel = ru.release_from(release("v1.1.0"))
    if size is not None:
        rel = rel._replace(installer_size=size)
    name = rel.installer_name
    text = hash_text if hash_text is not None else f"{hashlib.sha256(BODY).hexdigest()}  {name}\n"
    return rel, Net({rel.sha_url: text.encode(), rel.installer_url: (body, final or rel.installer_url)})


def download(rel, net, tmp_path, **kw):
    kw.setdefault("run", lambda *a, **k: type("R", (), {"returncode": 0, "stdout": "NotSigned\n"})())
    return ru.download_installer(rel, "1.0.0", net, mkdtemp=lambda prefix: str(tmp_path / "d"), **kw)


@pytest.fixture
def tmp(tmp_path):
    (tmp_path / "d").mkdir()
    return tmp_path


def test_download_verifies_the_hash_and_reports_progress(tmp):
    rel, net = rel_and_net()
    seen = []
    got = download(rel, net, tmp, progress=lambda d, t: seen.append((d, t)))
    path = got.path
    assert path.read_bytes() == BODY and path.name == rel.installer_name and got.sha256 == HASH and got.size == len(BODY)
    assert seen[-1][0] == len(BODY)


def test_wrong_hash_is_refused_and_nothing_is_left_behind(tmp):
    rel, net = rel_and_net(body=BODY + b"x")
    with pytest.raises(ru.ReleaseError, match="checksum"):
        download(rel, net, tmp)
    assert not (tmp / "d").exists()


@pytest.mark.parametrize("text", ["", "nothex  CaezenHome-Setup-1.1.0.exe", HASH + "  CaezenHome-Setup-9.9.9.exe"])
def test_a_checksum_for_another_file_or_malformed_is_refused(tmp, text):
    rel, net = rel_and_net(hash_text=text)
    with pytest.raises(ru.ReleaseError):
        download(rel, net, tmp)


def test_a_missing_checksum_file_is_refused(tmp):
    rel, net = rel_and_net()
    net.routes[rel.sha_url] = http(404)
    with pytest.raises(ru.ReleaseError, match="checksum"):
        download(rel, net, tmp)


def test_oversized_downloads_are_refused_by_header_by_api_size_and_while_streaming(tmp):
    rel, net = rel_and_net(size=10_000_000)
    with pytest.raises(ru.ReleaseError, match="larger"):
        download(rel, net, tmp, cap=1000)
    rel, net = rel_and_net(size=0)  # the API didn't say; the stream does
    with pytest.raises(ru.ReleaseError, match="larger"):
        download(rel, net, tmp, cap=len(BODY) - 1)
    assert net.calls[-1][0] == rel.installer_url  # it did start; the stream hit the cap
    assert not (tmp / "d").exists()


def test_a_redirect_to_an_untrusted_host_is_refused(tmp):
    rel, net = rel_and_net(final="https://evil.example/x.exe")
    with pytest.raises(ru.ReleaseError, match="redirected"):
        download(rel, net, tmp)
    rel, net = rel_and_net(final="http://objects.githubusercontent.com/x.exe")
    with pytest.raises(ru.ReleaseError, match="redirected"):
        download(rel, net, tmp)


def test_a_redirect_to_githubs_file_host_is_fine(tmp):
    rel, net = rel_and_net(final="https://objects.githubusercontent.com/abc")
    assert download(rel, net, tmp).path.read_bytes() == BODY


def test_hosts():
    assert ru.trusted_host("https://github.com/x") and not ru.trusted_host("http://github.com/x")
    assert not ru.trusted_host("https://objects.githubusercontent.com/x")  # only after a redirect
    assert not ru.trusted_host("https://github.com.evil.example/x", final=True)
    assert not ru.trusted_host("https://evilgithubusercontent.com/x", final=True)


def fake_run(stdout, code=0):
    return lambda *a, **k: type("R", (), {"returncode": code, "stdout": stdout})()


@pytest.mark.parametrize("status,ok", [("Valid", True), ("NotSigned", True), ("HashMismatch", False), ("NotTrusted", False),
                                       ("", False)])
def test_signature_rules(tmp, status, ok):
    rel, net = rel_and_net()
    run = fake_run(status + "\r\n")
    if ok:
        assert download(rel, net, tmp, run=run).path.exists()
    else:
        with pytest.raises(ru.ReleaseError, match="signature"):
            download(rel, net, tmp, run=run)
        assert not (tmp / "d").exists()


@pytest.mark.parametrize("bad", [subprocess.TimeoutExpired("powershell", 60), FileNotFoundError("no powershell")])
def test_a_signature_check_that_cannot_run_refuses_the_installer(tmp, bad):
    rel, net = rel_and_net()
    def run(*a, **k):
        raise bad
    with pytest.raises(ru.ReleaseError, match="Couldn't verify"):
        download(rel, net, tmp, run=run)


def test_a_failing_powershell_refuses_too(tmp):
    rel, net = rel_and_net()
    with pytest.raises(ru.ReleaseError, match="Couldn't verify"):
        download(rel, net, tmp, run=fake_run("Valid", code=1))


def test_the_signature_command_uses_the_system_powershell_and_an_env_var(tmp_path):
    seen = {}
    def run(cmd, **kw):
        seen.update(cmd=cmd, **kw)
        return type("R", (), {"returncode": 0, "stdout": "Valid\nCN=Sample Publisher\n"})()
    assert ru.signature_info(tmp_path / "a b.exe", run) == ("Valid", "CN=Sample Publisher")
    assert seen["cmd"][0].lower().endswith(r"system32\windowspowershell\v1.0\powershell.exe")
    assert seen["cmd"][1:4] == ["-NoProfile", "-NonInteractive", "-Command"] and "$env:CZ_UPDATE_FILE" in seen["cmd"][4]
    assert len(seen["cmd"]) == 5 and "a b.exe" not in seen["cmd"][4]
    assert seen["env"]["CZ_UPDATE_FILE"] == str(tmp_path / "a b.exe") and seen["timeout"] and seen["creationflags"] == getattr(subprocess, "CREATE_NO_WINDOW", 0)


def test_an_expected_signer_is_required_once_pinned(tmp, monkeypatch):
    rel, net = rel_and_net()
    run = fake_run("Valid\nCN=Someone Else\n")
    assert ru.EXPECTED_SIGNER is None
    assert download(rel, net, tmp, run=run).path.exists()
    monkeypatch.setattr(ru, "EXPECTED_SIGNER", "Sample Publisher")
    with pytest.raises(ru.ReleaseError, match="unexpected"):
        download(rel, net, tmp, run=run)


def _why(path):
    """What the real query returned, so a failure on a CI runner says why."""
    return f"{ru.signature_probe(path)!r} exists={Path(path).exists()} SystemRoot={os.environ.get('SystemRoot')!r} powershell={ru._powershell()!r}"


@pytest.mark.skipif(sys.platform != "win32", reason="Authenticode is Windows only")
def test_the_real_signature_check_on_a_signed_and_an_unsigned_file(tmp_path):
    ps = Path(ru._powershell())  # the file the check itself runs, so it exists wherever the check can run
    assert ru.signature_status(ps) == "Valid", _why(ps)
    plain = tmp_path / "plain.ps1"  # a file type PowerShell can read a signature from, with none on it
    plain.write_text("Write-Output 'sample'\n", encoding="utf-8")
    assert ru.signature_status(plain) == "NotSigned", _why(plain)


@pytest.mark.skipif(sys.platform != "win32", reason="Authenticode is Windows only")
def test_a_pwsh7_module_path_in_the_environment_does_not_break_the_check(tmp_path, monkeypatch):
    """Started from PowerShell 7 (as on the CI runner) PSModulePath lists a Core-only Security module that 5.1 cannot load."""
    mod = tmp_path / "mods" / "Microsoft.PowerShell.Security"
    mod.mkdir(parents=True)
    (mod / "Microsoft.PowerShell.Security.psd1").write_text(
        "@{ModuleVersion='7.0.0.0'; CompatiblePSEditions=@('Core'); RootModule='Microsoft.PowerShell.Security.psm1'; "
        "CmdletsToExport=@('Get-AuthenticodeSignature')}", encoding="utf-8")
    (mod / "Microsoft.PowerShell.Security.psm1").write_text("", encoding="utf-8")
    monkeypatch.setenv("PSModulePath", str(tmp_path / "mods"))
    ps = Path(ru._powershell())
    assert ru.signature_status(ps) == "Valid", _why(ps)


def test_the_powershell_environment_drops_psmodulepath_and_carries_the_file(monkeypatch):
    monkeypatch.setenv("PSModulePath", "x")
    monkeypatch.setenv("psmodulepath", "y") if os.name != "nt" else None
    env = ru._powershell_env("a.exe")
    assert not any(k.upper() == "PSMODULEPATH" for k in env) and env["CZ_UPDATE_FILE"] == "a.exe" and "PATH" in {k.upper() for k in env}


def test_an_unreadable_signature_is_logged_with_what_powershell_said(tmp_path, caplog):
    run = lambda *a, **k: type("R", (), {"returncode": 1, "stdout": "partial", "stderr": "boom " * 100})()
    with caplog.at_level("WARNING", logger="caezen_app"):
        assert ru.signature_info(tmp_path / "x.exe", run) == ("", "")
    text = caplog.text
    assert "exit 1" in text and "partial" in text and "boom" in text and "x.exe" in text and len(text) < 1000
    def timeout(*a, **k):
        raise subprocess.TimeoutExpired("powershell", 60)
    caplog.clear()
    with caplog.at_level("WARNING", logger="caezen_app"):
        assert ru.signature_info(tmp_path / "x.exe", timeout) == ("", "")
    assert "TimeoutExpired" in caplog.text and "exit None" in caplog.text


def test_the_installer_command_line_is_exact_and_detached(tmp_path):
    assert ru.installer_command(r"C:\t\CaezenHome-Setup-1.1.0.exe") == [
        r"C:\t\CaezenHome-Setup-1.1.0.exe", "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS", "/LAUNCHAFTER"]
    exe = tmp_path / "x.exe"
    exe.write_bytes(BODY)
    good = ru.Downloaded(exe, HASH, len(BODY))
    got = {}
    ru.start_installer(good, lambda cmd, **kw: got.update(cmd=cmd, **kw))
    assert got["creationflags"] == 0x208 and got["cmd"][0] == str(exe)
    with pytest.raises(ru.ReleaseError):
        ru.start_installer(good, lambda *a, **k: (_ for _ in ()).throw(OSError("no")))


def test_a_file_that_changed_after_it_was_checked_is_not_started(tmp_path):
    folder = tmp_path / "caezen-update-x"
    folder.mkdir()
    exe = folder / "x.exe"
    exe.write_bytes(BODY)
    good = ru.Downloaded(exe, HASH, len(BODY))
    for tamper in (b"Z" * len(BODY), BODY + b"!"):  # same size, different bytes; and a different size
        exe.write_bytes(tamper)
        called = []
        with pytest.raises(ru.ReleaseError, match="changed"):
            ru.start_installer(good, lambda *a, **k: called.append(1))
        assert called == [] and not folder.exists()  # and the bad download is removed
        folder.mkdir()
        exe.write_bytes(BODY)
    exe.unlink()
    with pytest.raises(ru.ReleaseError, match="changed"):
        ru.start_installer(good, lambda *a, **k: None)


def test_default_download_folder_prefix(tmp_path):
    seen = {}
    rel, net = rel_and_net()
    ru.download_installer(rel, "1.0.0", net, mkdtemp=lambda prefix: seen.setdefault("p", prefix) and str(tmp_path),
                          run=fake_run("NotSigned"))
    assert seen["p"] == "caezen-update-"


def test_the_redirect_guard_checks_every_hop():
    guard = ru._SafeRedirects()
    req = urllib.request.Request("https://github.com/Caezen/caezen-home/releases/download/v1/x.exe")
    for bad in ("https://evil.com/x", "http://objects.githubusercontent.com/x", "https://evilgithubusercontent.com/x",
                "https://github.com@evil.com/x", "https://github.com.evil.com/x", "ftp://github.com/x"):
        with pytest.raises(urllib.error.URLError):
            guard.redirect_request(req, None, 302, "Found", {}, bad)
    for good in ("https://objects.githubusercontent.com/abc?x=1", "https://github.com/Caezen/caezen-home/x",
                 "https://release-assets.githubusercontent.com/y"):
        assert guard.redirect_request(req, None, 302, "Found", {}, good).full_url == good


def test_a_checksum_file_with_a_byte_order_mark_is_read():
    assert ru.parse_hash("\ufeff" + HASH + "  CaezenHome-Setup-1.1.0.exe\n", "CaezenHome-Setup-1.1.0.exe") == HASH


def test_a_tag_with_a_prerelease_part_is_a_prerelease_even_if_the_flag_is_off():
    r = ru.check("1.0.0", False, Net({ru.LATEST_URL: js(release("v1.2.0-rc.1", pre=False))}))
    assert r["state"] == "uptodate"
    assert ru.check("1.0.0", True, Net({ru.LIST_URL: js([release("v1.2.0-rc.1", pre=False)])}))["state"] == "available"


def test_a_newer_release_without_its_assets_is_reported_as_not_ready():
    r = ru.check("1.0.0", False, Net({ru.LATEST_URL: js(release("v1.1.0", sha=False))}))
    assert r["state"] == "pending" and r["message"] == "Version 1.1.0 is out but its installer isn't available yet" and r["release"] is None
    listing = [release("v1.2.0", exe=False), release("v1.1.0")]  # an older one that is complete is still offered
    assert ru.check("1.0.0", True, Net({ru.LIST_URL: js(listing)}))["release"].tag == "v1.1.0"
    assert ru.check("1.1.0", False, Net({ru.LATEST_URL: js(release("v1.1.0", sha=False))}))["state"] == "uptodate"


def test_old_update_folders_are_swept_and_new_ones_kept(tmp_path):
    old, new, other = tmp_path / "caezen-update-old", tmp_path / "caezen-update-new", tmp_path / "other-old"
    for d in (old, new, other):
        d.mkdir()
        (d / "f").write_bytes(b"x")
    two_days = time.time() - 2 * 86400
    os.utime(old, (two_days, two_days))
    os.utime(other, (two_days, two_days))
    assert ru.sweep_old_updates(folder=tmp_path) == 1
    assert not old.exists() and new.exists() and other.exists()
    assert ru.sweep_old_updates(folder=tmp_path / "missing") == 0

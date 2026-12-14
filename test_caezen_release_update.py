"""Tests for caezen_release_update: finding the newest release, and downloading and verifying its installer, all with a
fake HTTP layer (no network). Names and numbers are invented."""
import hashlib
import io
import json
import urllib.error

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
def test_a_release_without_both_exact_assets_or_with_a_bad_link_is_ignored(bad):
    assert ru.check("1.0.0", False, Net({ru.LATEST_URL: js(bad)}))["state"] == "uptodate"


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
    path = download(rel, net, tmp, progress=lambda d, t: seen.append((d, t)))
    assert path.read_bytes() == BODY and path.name == rel.installer_name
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
    assert download(rel, net, tmp).read_bytes() == BODY


def test_hosts():
    assert ru.trusted_host("https://github.com/x") and not ru.trusted_host("http://github.com/x")
    assert not ru.trusted_host("https://objects.githubusercontent.com/x")  # only after a redirect
    assert not ru.trusted_host("https://github.com.evil.example/x", final=True)
    assert not ru.trusted_host("https://evilgithubusercontent.com/x", final=True)


@pytest.mark.parametrize("status,ok", [("Valid", True), ("NotSigned", True), ("HashMismatch", False), ("NotTrusted", False)])
def test_signature_rules(tmp, status, ok):
    rel, net = rel_and_net()
    run = lambda *a, **k: type("R", (), {"returncode": 0, "stdout": status + "\r\n"})()
    if ok:
        assert download(rel, net, tmp, run=run).exists()
    else:
        with pytest.raises(ru.ReleaseError, match="signature"):
            download(rel, net, tmp, run=run)


def test_the_installer_command_line_is_exact_and_detached():
    assert ru.installer_command(r"C:\t\CaezenHome-Setup-1.1.0.exe") == [
        r"C:\t\CaezenHome-Setup-1.1.0.exe", "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS", "/LAUNCHAFTER"]
    got = {}
    ru.start_installer("x.exe", lambda cmd, **kw: got.update(cmd=cmd, **kw))
    assert got["creationflags"] == 0x208 and got["cmd"][0] == "x.exe"
    with pytest.raises(ru.ReleaseError):
        ru.start_installer("x.exe", lambda *a, **k: (_ for _ in ()).throw(OSError("no")))


def test_default_download_folder_prefix(tmp_path):
    seen = {}
    rel, net = rel_and_net()
    ru.download_installer(rel, "1.0.0", net, mkdtemp=lambda prefix: seen.setdefault("p", prefix) and str(tmp_path),
                          run=lambda *a, **k: type("R", (), {"returncode": 0, "stdout": ""})())
    assert seen["p"] == "caezen-update-"

"""Tests for the bridge side of release updates (caezen_release_app): only in installed mode, the schedule, the manual
check, Update now, Later's source of truth, and how a failure is shown. Fake HTTP and fake processes throughout."""
import json
import threading
import time

import pytest

import caezen_install as ci
import caezen_release_app
import caezen_release_update as ru
from test_caezen_release_update import BODY, HASH, Net, js, release
from test_caezen_auto_update import make


@pytest.fixture
def installed(monkeypatch):
    monkeypatch.setattr(ci, "_this_mode", lambda: ci.INSTALLED)


def host_with(tmp_path, monkeypatch, routes, saved=None, variant=""):
    host, _ = make(tmp_path, monkeypatch, saved=saved, variant=variant)
    monkeypatch.setattr(caezen_release_app, "SETTINGS_FILE", tmp_path / "settings.json")
    host._app_version = lambda: "1.0.0"
    host._release_opener = Net(routes)
    host._release_run = lambda *a, **k: type("R", (), {"returncode": 0, "stdout": "NotSigned"})()
    host.started, host.closed = [], threading.Event()
    host._release_popen = lambda cmd, **kw: host.started.append((cmd, kw))
    host._close_window = host.closed.set
    return host


def routes(tag="v1.1.0", body=BODY):
    rel = ru.release_from(release(tag))
    return {ru.LATEST_URL: js(release(tag)), ru.LIST_URL: js([release(tag)]), rel.sha_url: f"{HASH}  {rel.installer_name}\n".encode(),
            rel.installer_url: body}


def wait_for(host, state, secs=5):
    end = time.time() + secs
    while time.time() < end:
        s = host.release_status()
        if s and s["state"] == state:
            return s
        time.sleep(0.01)
    raise AssertionError(f"never reached {state}: {host.release_status()}")


def test_manual_check_reports_available_and_up_to_date(tmp_path, monkeypatch, installed):
    host = host_with(tmp_path, monkeypatch, routes())
    assert host.update_check_now() == {"ok": True, "state": "available", "message": "Version 1.1.0 is available"}
    status = host.update_status()["release"]
    assert status["version"] == "1.1.0" and status["state"] == "available" and status["html_url"].startswith("https://github.com/Caezen/caezen-home/")
    host._app_version = lambda: "1.1.0"
    r = host.update_check_now()
    assert r == {"ok": True, "state": "uptodate", "message": "You're up to date (1.1.0)"}
    assert host.update_status()["release"] is None


def test_an_offline_check_is_a_quiet_failure(tmp_path, monkeypatch, installed):
    host = host_with(tmp_path, monkeypatch, {ru.LATEST_URL: TimeoutError()})
    r = host.update_check_now()
    assert r["ok"] is False and r["state"] == "failed" and host.update_status()["release"] is None


def test_prerelease_setting_chooses_the_list_endpoint(tmp_path, monkeypatch, installed):
    host = host_with(tmp_path, monkeypatch, routes(), saved={"prerelease_updates": True})
    host.update_check_now()
    assert host._release_opener.calls[0][0] == ru.LIST_URL
    host = host_with(tmp_path, monkeypatch, routes(), saved={"prerelease_updates": False})
    host.update_check_now()
    assert host._release_opener.calls[0][0] == ru.LATEST_URL


@pytest.mark.parametrize("mode", [ci.GIT, ci.PLAIN])
def test_nothing_runs_in_git_or_plain_mode(tmp_path, monkeypatch, mode):
    monkeypatch.setattr(ci, "_this_mode", lambda: mode)
    host = host_with(tmp_path, monkeypatch, routes())
    before = threading.active_count()
    host._start_release_watch()
    assert threading.active_count() == before
    assert host._release_check()["state"] == "skipped"
    assert host.release_install()["ok"] is False
    assert host._release_opener.calls == [] and host.update_status()["release"] is None


def test_a_variant_window_never_checks(tmp_path, monkeypatch, installed):
    host = host_with(tmp_path, monkeypatch, routes(), variant="two")
    host._start_release_watch()
    assert host.update_check_now()["ok"] is False and host._release_opener.calls == []


def test_the_schedule_checks_soon_then_repeats_and_honours_the_switch(tmp_path, monkeypatch, installed):
    assert caezen_release_app.FIRST_RELEASE_CHECK_SECONDS == 30 and caezen_release_app.RELEASE_CHECK_EVERY_SECONDS == 6 * 3600
    host = host_with(tmp_path, monkeypatch, routes())
    host._release_first = host._release_every = 0.01
    host._start_release_watch()
    end = time.time() + 5
    while len(host._release_opener.calls) < 2 and time.time() < end:
        time.sleep(0.01)
    assert len(host._release_opener.calls) >= 2
    host._stop_auto_update()
    off = host_with(tmp_path, monkeypatch, routes(), saved={"auto_update": False})
    off._release_first = off._release_every = 0.01
    off._start_release_watch()
    time.sleep(0.15)
    off._stop_auto_update()
    assert off._release_opener.calls == []


def test_update_now_downloads_verifies_runs_the_installer_and_closes(tmp_path, monkeypatch, installed):
    host = host_with(tmp_path, monkeypatch, routes())
    host.update_check_now()
    assert host.release_install() == {"ok": True, "message": ""}
    assert host.closed.wait(5)
    cmd, kw = host.started[0]
    assert cmd[1:] == ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS", "/LAUNCHAFTER"]
    assert cmd[0].endswith("CaezenHome-Setup-1.1.0.exe") and "caezen-update-" in cmd[0] and kw["creationflags"] == 0x208
    assert host.release_status()["state"] == "starting"


def test_never_installs_without_the_click(tmp_path, monkeypatch, installed):
    host = host_with(tmp_path, monkeypatch, routes())
    host.update_check_now()
    host._release_check()
    time.sleep(0.1)
    assert host.started == [] and host.release_status()["state"] == "available"
    assert host.release_install()["ok"] is True  # and only now


def test_a_bad_download_shows_an_error_and_starts_nothing(tmp_path, monkeypatch, installed):
    host = host_with(tmp_path, monkeypatch, routes(body=BODY + b"!"))
    host.update_check_now()
    host.release_install()
    s = wait_for(host, "error")
    assert "checksum" in s["message"] and s["html_url"].startswith("https://github.com/Caezen/caezen-home/")
    assert host.started == [] and not host.closed.is_set()
    assert host.release_install()["ok"] is True  # Try again is allowed from an error


def test_install_is_refused_while_a_move_runs_or_with_nothing_on_offer(tmp_path, monkeypatch, installed):
    host = host_with(tmp_path, monkeypatch, routes())
    assert host.release_install()["ok"] is False
    host.update_check_now()
    host.move_in_flight = lambda: True
    r = host.release_install()
    assert r["ok"] is False and "move" in r["message"] and host.release_status()["state"] == "available"


def test_a_second_click_during_the_download_is_ignored(tmp_path, monkeypatch, installed):
    host = host_with(tmp_path, monkeypatch, routes())
    host.update_check_now()
    gate = threading.Event()
    real = host._release_opener
    def slow(url, headers, timeout):
        if url.endswith(".exe"):
            gate.wait(5)
        return real(url, headers, timeout)
    host._release_opener = slow
    assert host.release_install()["ok"] is True
    assert host.release_install()["ok"] is False
    gate.set()
    assert host.closed.wait(5)


def test_settings_page_in_installed_mode(tmp_path, monkeypatch, installed):
    from test_caezen_settings import make_api
    monkeypatch.setattr(ci, "current_mode", lambda: "installed")
    monkeypatch.setattr(ci, "install_info", lambda folder: ci.InstallInfo("installed", "1.0.0", "abc", folder))
    api = make_api(tmp_path)
    api._version = None
    page = api._settings_page()
    rows = {r["key"]: r for s in page["sections"] for r in s["entries"]}
    assert page["about"]["version"] == "1.0.0" and page["about"]["channel"] == "stable"
    assert rows["auto_update"]["label"] == "Check for new versions" and "disabled_reason" not in rows["auto_update"]
    assert rows["auto_update"]["value"] is True and "prerelease_updates" in rows


def test_one_failing_round_does_not_end_the_schedule(tmp_path, monkeypatch, installed):
    host = host_with(tmp_path, monkeypatch, routes())
    monkeypatch.setattr(ru, "sweep_old_updates", lambda: 0)
    calls = []
    def flaky():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("sample failure")
        return {"state": "uptodate", "message": ""}
    host._release_check = flaky
    host._release_first = host._release_every = 0.01
    host._start_release_watch()
    end = time.time() + 5
    while len(calls) < 3 and time.time() < end:
        time.sleep(0.01)
    host._stop_auto_update()
    assert len(calls) >= 3


def test_start_sweeps_old_installer_folders_in_installed_mode_only(tmp_path, monkeypatch, installed):
    swept = []
    monkeypatch.setattr(ru, "sweep_old_updates", lambda: swept.append(1) or 0)
    host = host_with(tmp_path, monkeypatch, routes())
    host._release_first = 3600
    host._start_release_watch()
    end = time.time() + 5
    while not swept and time.time() < end:
        time.sleep(0.01)
    host._stop_auto_update()
    assert swept == [1]


def test_a_release_with_no_installer_yet_is_said_plainly_by_the_manual_check(tmp_path, monkeypatch, installed):
    r = routes()
    r[ru.LATEST_URL] = js(release("v1.1.0", sha=False))
    host = host_with(tmp_path, monkeypatch, r)
    out = host.update_check_now()
    assert out == {"ok": True, "state": "pending", "message": "Version 1.1.0 is out but its installer isn't available yet"}
    assert host.update_status()["release"] is None


def test_the_lazy_state_is_set_up_once_from_many_threads(tmp_path, monkeypatch, installed):
    host = host_with(tmp_path, monkeypatch, routes())
    seen = set()
    def grab():
        seen.add(id(host._release_state_()))
    threads = [threading.Thread(target=grab) for _ in range(20)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(seen) == 1


def test_an_unverifiable_signature_shows_the_error_and_starts_nothing(tmp_path, monkeypatch, installed):
    host = host_with(tmp_path, monkeypatch, routes())
    host._release_run = lambda *a, **k: type("R", (), {"returncode": 1, "stdout": ""})()
    host.update_check_now()
    host.release_install()
    s = wait_for(host, "error")
    assert "signature" in s["message"] and host.started == [] and not host.closed.is_set()

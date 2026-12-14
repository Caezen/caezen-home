"""caezen_install: installed / git / plain detection, semver parsing and ordering, and what installed mode switches off."""
import json
import subprocess
from pathlib import Path
import threading

import pytest

import caezen_app_update
import caezen_install as ci
from caezen_install import install_info, install_mode, parse_version
from test_caezen_auto_update import make
from test_caezen_deps_hook import with_deps


def write_installed(folder, **over):
    data = {"version": "1.2.3", "commit": "abc123", "built_at": "2026-01-02T03:04:05Z", **over}
    (folder / "INSTALLED.json").write_text(json.dumps(data), encoding="utf-8")


def no_git(argv, **kw):
    raise AssertionError(f"git must not run: {argv}")


def test_installed_when_the_file_is_valid_and_there_is_no_dot_git(tmp_path):
    write_installed(tmp_path, version="1.0.0-rc.1")
    info = install_info(tmp_path, run=no_git)
    assert (info.mode, info.version, info.commit, info.app_dir) == ("installed", "1.0.0-rc.1", "abc123", tmp_path)


def test_a_git_checkout_wins_even_with_an_installed_file(tmp_path):
    write_installed(tmp_path)
    (tmp_path / ".git").mkdir()
    assert install_mode(tmp_path) == "git"


def test_a_worktrees_dot_git_file_counts_as_git(tmp_path):
    (tmp_path / ".git").write_text("gitdir: elsewhere", encoding="utf-8")
    assert install_mode(tmp_path) == "git"


def test_git_mode_shows_git_describe_and_head(tmp_path):
    (tmp_path / ".git").mkdir()

    def run(argv, **kw):
        out = "v1-3-gabc123\n" if "describe" in argv else "f" * 40 + "\n"
        return subprocess.CompletedProcess(argv, 0, out, "")
    info = install_info(tmp_path, run=run, with_commit=True)
    assert (info.mode, info.version, info.commit) == ("git", "v1-3-gabc123", "f" * 40)


def test_plain_when_neither(tmp_path):
    info = install_info(tmp_path, run=lambda argv, **kw: subprocess.CompletedProcess(argv, 128, "", "fatal"), with_commit=True)
    assert (info.mode, info.version, info.commit) == ("plain", "unknown", "")


@pytest.mark.parametrize("text", ["{not json", "[]", json.dumps({"commit": "x"}), json.dumps({"version": "banana"}),
                                  json.dumps({"version": 3}), ""])
def test_a_corrupt_installed_file_fails_safe_as_installed_with_unknown_version(tmp_path, caplog, text, monkeypatch):
    (tmp_path / "INSTALLED.json").write_text(text, encoding="utf-8")
    with caplog.at_level("WARNING", logger="caezen_app"):
        info = install_info(tmp_path, run=no_git)
    assert (info.mode, info.version) == ("installed", "unknown")
    assert "INSTALLED.json" in caplog.text
    monkeypatch.setattr(ci, "_this_mode", lambda: install_mode(tmp_path))
    assert ci.self_modifying() is False


def test_a_byte_order_mark_is_tolerated(tmp_path):
    (tmp_path / "INSTALLED.json").write_bytes(b"\xef\xbb\xbf" + json.dumps({"version": "2.0.0", "commit": "c"}).encode())
    assert install_info(tmp_path, run=no_git)[:3] == ("installed", "2.0.0", "c")


def test_unknown_versions_rank_below_every_release_and_never_crash():
    assert ci.parse_version_or_oldest("unknown") < parse_version("0.0.1")
    assert ci.parse_version_or_oldest(None) < parse_version("0.0.0-1")
    assert ci.parse_version_or_oldest("1.2.3") == parse_version("1.2.3")


def test_git_commit_is_only_read_when_asked(tmp_path):
    (tmp_path / ".git").mkdir()
    seen = []

    def run(argv, **kw):
        seen.append(argv[3])
        return subprocess.CompletedProcess(argv, 0, "x\n", "")
    assert install_info(tmp_path, run=run).commit == "" and seen == ["describe"]
    assert install_info(tmp_path, run=run, with_commit=True).commit == "x" and "rev-parse" in seen


def test_the_real_mode_check_resolves_against_this_code_folder(monkeypatch):
    monkeypatch.undo()  # drops conftest's override
    ci._this_mode.cache_clear() if hasattr(ci._this_mode, "cache_clear") else None
    assert ci.current_mode() == install_mode(Path(ci.__file__).parent)


@pytest.mark.parametrize("low, high", [
    ("1.0.0-rc.1", "1.0.0"), ("1.0.0-alpha", "1.0.0-alpha.1"), ("1.0.0-alpha.1", "1.0.0-alpha.beta"),
    ("1.0.0-alpha.beta", "1.0.0-beta"), ("1.0.0-beta.2", "1.0.0-beta.11"), ("1.0.0-beta.11", "1.0.0-rc.1"),
    ("1.9.0", "1.10.0"), ("1.2.3", "1.2.4"), ("0.9.9", "1.0.0-rc.1"), ("1.0.0-1", "1.0.0-alpha"),
])
def test_semver_ordering(low, high):
    assert parse_version(low) < parse_version(high)
    assert parse_version(high) > parse_version(low)
    assert not parse_version(high) < parse_version(low)


def test_semver_parsing_details():
    assert parse_version("v2.0.1+build.5") == parse_version("2.0.1")
    assert parse_version("1.2.3-rc.1").pre == ("rc", 1)
    assert str(parse_version("1.2.3-rc.1+x")) == "1.2.3-rc.1"
    assert sorted(map(parse_version, ["1.0.0", "1.0.0-rc.1", "0.1.0"]))[0] == parse_version("0.1.0")


@pytest.mark.parametrize("text", ["1.0", "1", "01.2.3", "1.2.3-", "1.2.3-01", "a.b.c", "", None, 5])
def test_bad_versions_are_refused(text):
    with pytest.raises(ValueError):
        parse_version(text)


# ----- installed mode turns the self-changing behaviour off -----

@pytest.fixture
def installed(monkeypatch):
    monkeypatch.setattr(ci, "_this_mode", lambda: "installed")


def test_the_switches_follow_the_mode(installed, monkeypatch):
    assert ci.updates_from_installer() and not ci.self_modifying()
    monkeypatch.setattr(ci, "_this_mode", lambda: "git")
    assert ci.self_modifying() and not ci.updates_from_installer()


def test_no_git_check_in_installed_mode_even_when_asked_by_hand(tmp_path, monkeypatch, installed):
    host, git = make(tmp_path, monkeypatch)
    for manual in (False, True):
        r = host._run_update_check(manual=manual)
        assert r["state"] == "skipped" and r["message"] == ci.INSTALLED_NOTE
    host._app_version = lambda: "1.0.0"
    host._release_opener = lambda url, headers, timeout: (_ for _ in ()).throw(TimeoutError())  # no network here
    assert git.calls == [] and host.update_check_now()["ok"] is False  # the button looks for a release, not git
    assert git.calls == []


def test_no_background_threads_start_in_installed_mode(tmp_path, monkeypatch, installed):
    host, _ = make(tmp_path, monkeypatch)
    before = threading.active_count()
    host._start_auto_update()
    host._start_deps_check()
    assert threading.active_count() == before


def test_no_package_install_in_installed_mode(tmp_path, monkeypatch, installed):
    host, _ = make(tmp_path, monkeypatch)
    with_deps(host)
    assert host._run_deps()["state"] == "skipped"
    assert host.deps_calls == []


def test_no_new_code_banner_in_installed_mode(tmp_path, monkeypatch, installed):
    host, _ = make(tmp_path, monkeypatch)
    host._update_run = no_git  # not even a git rev-parse
    host._start_update_watch()
    host.head = "2" * 40
    host._update_seen = (-1000.0, "x")
    assert host.update_status()["updated"] is False


def test_the_settings_page_shows_the_installed_version_and_a_release_check_switch(tmp_path, installed, monkeypatch):
    from test_caezen_settings import make_api
    monkeypatch.setattr(ci, "install_info", lambda folder: ci.InstallInfo("installed", "1.0.0", "abc", folder))
    api = make_api(tmp_path)
    api._version = None
    page = api._settings_page()
    assert page["about"]["version"] == "1.0.0" and page["about"]["mode"] == "installed"
    row = next(r for s in page["sections"] for r in s["entries"] if r["key"] == "auto_update")
    assert row["value"] is True and row["label"] == "Check for new versions" and "disabled_reason" not in row


def test_git_mode_settings_page_is_unchanged(tmp_path):
    from test_caezen_settings import make_api
    page = make_api(tmp_path)._settings_page()
    row = next(r for s in page["sections"] for r in s["entries"] if r["key"] == "auto_update")
    assert "no_check" not in row and page["about"]["mode"] == "git"

"""Tests for caezen_path: the fresh PATH from the registry, and that every claude spawn (and Restart) gets it."""
import subprocess

import caezen_app_update
import caezen_local_register
import caezen_move_roots
import caezen_path
from caezen_chats import run_claude
from caezen_data import load_live
from caezen_format import FormatCheck
from caezen_term import TermManager
from caezen_tools import new_console


class FakeWinreg:
    """The winreg calls fresh_path makes. values is {hive: (value, type)}; a missing hive has no Path value."""
    HKEY_LOCAL_MACHINE, HKEY_CURRENT_USER = "HKLM", "HKCU"
    REG_SZ, REG_EXPAND_SZ = 1, 2

    def __init__(self, values, error=None):
        self.values, self.error, self.opened = values, error, []

    def OpenKey(self, hive, sub):
        if self.error:
            raise self.error
        self.opened.append((hive, sub))

        class Key:
            def __enter__(self):
                return hive

            def __exit__(self, *exc):
                return False

        return Key()

    def QueryValueEx(self, key, name):
        assert name == "Path"
        if key not in self.values:
            raise FileNotFoundError(name)
        return self.values[key]

    def ExpandEnvironmentStrings(self, text):
        return text.replace("%SystemRoot%", r"C:\Windows")


def fresh(reg, current):
    return caezen_path.fresh_path(winreg=reg, environ={"PATH": current}, platform="win32")


def test_machine_then_user_then_what_only_this_process_has():
    reg = FakeWinreg({"HKLM": (r"C:\m1;C:\m2", 1), "HKCU": (r"C:\u1", 1)})

    assert fresh(reg, r"C:\venv;C:\m1") == r"C:\m1;C:\m2;C:\u1;C:\venv"
    assert reg.opened == [("HKLM", r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"), ("HKCU", "Environment")]


def test_duplicates_and_empty_entries_are_dropped_ignoring_case():
    reg = FakeWinreg({"HKLM": (r"C:\Tools;;c:\tools;", 1), "HKCU": (r"C:\TOOLS;C:\u", 1)})

    assert fresh(reg, r"c:\U;C:\x;C:\X") == r"C:\Tools;C:\u;C:\x"


def test_only_expand_sz_values_are_expanded():
    reg = FakeWinreg({"HKLM": (r"%SystemRoot%\system32", 2), "HKCU": (r"C:\%SystemRoot%", 1)})

    assert fresh(reg, "") == r"C:\Windows\system32;C:\%SystemRoot%"


def test_a_hive_without_a_path_value_is_skipped():
    reg = FakeWinreg({"HKLM": (r"C:\m", 1)})

    assert fresh(reg, r"C:\own") == r"C:\m;C:\own"


def test_any_other_error_keeps_the_process_path():
    assert fresh(FakeWinreg({}, error=PermissionError("denied")), r"C:\a;C:\a") == r"C:\a;C:\a"


def test_not_windows_keeps_the_process_path():
    reg = FakeWinreg({"HKLM": (r"C:\m", 1)})

    assert caezen_path.fresh_path(winreg=reg, environ={"PATH": "/usr/bin"}, platform="linux") == "/usr/bin"
    assert reg.opened == []


def test_child_env_is_this_environment_with_the_fresh_path(monkeypatch):
    monkeypatch.setenv("CAEZEN_MARK", "kept")
    monkeypatch.setattr(caezen_path, "fresh_path", lambda: "NEW")

    env = caezen_path.child_env()

    assert env["PATH"] == "NEW" and env["CAEZEN_MARK"] == "kept"


def test_each_terminal_tab_gets_the_path_as_it_is_now(monkeypatch):
    paths = iter(["first", "second"])
    monkeypatch.setattr(caezen_path, "fresh_path", lambda: next(paths))
    envs = []

    def spawner(argv, cwd=None, env=None, dimensions=None):
        envs.append(env)
        raise OSError("enough")

    terms = TermManager(spawner=spawner)
    for _ in range(2):
        try:
            terms.start("chat", "t", ["claude"], ".")
        except OSError:
            pass

    assert [e["PATH"] for e in envs] == ["first", "second"]
    assert envs[0]["TERM"] == "xterm-256color"


def test_claude_commands_get_the_fresh_path(monkeypatch):
    monkeypatch.setattr(caezen_path, "fresh_path", lambda: "NEW")
    envs = []

    def run(argv, **kw):
        envs.append(kw["env"]["PATH"])
        return subprocess.CompletedProcess(argv, 0, "[]", "")

    run_claude(run, ["claude", "--bg", "task"])
    load_live(run=run)

    assert envs == ["NEW", "NEW"]


def test_restart_starts_the_helper_with_the_fresh_path(monkeypatch):
    monkeypatch.setattr(caezen_path, "fresh_path", lambda: "NEW")
    got = {}

    class Host(caezen_app_update.UpdateActions):
        _deps_installing, _deps_result = False, None
        _close_window = staticmethod(lambda: None)
        _update_popen = staticmethod(lambda cmd, **kw: got.update(kw))

    monkeypatch.setattr(caezen_app_update.threading, "Timer", lambda *a: type("T", (), {"start": lambda self: None})())

    assert Host().restart_app()["ok"] is True
    assert got["env"]["PATH"] == "NEW"


def test_a_popped_out_tab_gets_the_fresh_path_and_explorer_is_left_alone(monkeypatch):
    monkeypatch.setattr(caezen_path, "fresh_path", lambda: "NEW")

    assert new_console(["wt.exe", "-w", "0"])["env"]["PATH"] == "NEW"
    assert new_console(["pwsh", "-NoLogo"])["env"]["PATH"] == "NEW"
    assert new_console(["explorer.exe", "folder"]) == {}


def test_the_other_claude_runs_get_the_fresh_path(monkeypatch, tmp_path):
    monkeypatch.setattr(caezen_path, "fresh_path", lambda: "NEW")
    envs = []

    def run(argv, **kw):
        envs.append(kw["env"]["PATH"])
        return subprocess.CompletedProcess(argv, 0, "[]", "")

    caezen_local_register.status(run=run, claude="claude")
    FormatCheck(tmp_path, tmp_path / "state.json", run=run).installed_version()
    monkeypatch.setattr(caezen_move_roots.subprocess, "run", run)
    caezen_move_roots.claude_agent_rows()

    assert envs == ["NEW", "NEW", "NEW"]

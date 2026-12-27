"""Claude Code missing, and Windows Terminal / PowerShell 7 optional (caezen_tools and the bridge's use of it)."""
import subprocess

import pytest

import caezen_install
import caezen_tools as tools
from test_caezen_app import Harness

HAVE = {"wt.exe", "pwsh", "claude"}


def which_of(*names):
    return lambda name: f"C:/x/{name}" if name in names else None


def test_claude_status_found_and_missing():
    assert tools.claude_status(None, which_of("claude")) == {"found": True, "message": "", "url": tools.CLAUDE_SETUP_URL}
    gone = tools.claude_status(None, which_of())
    assert gone["found"] is False and gone["url"] == "https://docs.claude.com/en/docs/claude-code/setup"
    assert "installed" in gone["message"] and "sign in" in gone["message"] and gone["url"] in gone["message"]
    assert tools.claude_status("C:/c/claude.exe", which_of())["found"] is True


def test_both_present_is_the_original_command_line():
    argv = tools.tab_argv("My; chat", "C:/p", "claude", which_of("wt.exe", "pwsh"))
    assert argv == ["wt.exe", "-w", "0", "nt", "--title", "My chat", "--suppressApplicationTitle", "-d", "C:/p",
                    "pwsh", "-NoLogo", "-NoExit", "-Command", "claude"]


def test_without_pwsh_windows_powershell_is_used_inside_wt():
    argv = tools.tab_argv("t", "C:/p", "claude", which_of("wt.exe"))
    assert argv[0] == "wt.exe" and argv[9:12] == ["powershell.exe", "-NoLogo", "-NoExit"]


def test_without_wt_a_plain_console_window_is_started():
    assert tools.tab_argv("t", "C:/p", "claude", which_of("pwsh")) == ["pwsh", "-NoLogo", "-NoExit", "-Command", "claude"]
    assert tools.tab_argv("t", "C:/p", "claude", which_of())[0] == "powershell.exe"


def test_pop_out_falls_back_through_the_bridge(tmp_path):
    h = Harness(tmp_path)
    h.api._which = which_of("claude")
    assert h.api.open_chat("c1")["ok"] is True
    argv, cwd = h.spawned[0]
    assert argv[0] == "powershell.exe" and "wt.exe" not in argv and cwd == str(tmp_path / "Apps" / "ZETA_WORK1")


@pytest.fixture
def installed(monkeypatch):
    monkeypatch.setattr(caezen_install, "_this_mode", lambda: "installed")


def test_in_git_mode_pop_out_leaves_claude_to_powershell(tmp_path):
    h = Harness(tmp_path)
    h.api._which = which_of("wt.exe", "pwsh")
    assert h.api.open_chat("c1")["ok"] is True and h.spawned[0][0][0] == "wt.exe"


def test_the_plain_console_gets_a_console_of_its_own(tmp_path):
    h = Harness(tmp_path)
    h.api._which = which_of("claude")
    h.api.open_chat("c1")
    assert h.spawn_kw["creationflags"] == subprocess.CREATE_NEW_CONSOLE
    h.api._which = which_of("claude", "wt.exe")
    h.api.open_chat("c1")
    assert "creationflags" not in h.spawn_kw


def test_a_missing_claude_creates_no_project_folder(tmp_path, installed):
    h = Harness(tmp_path)
    h.api._which = which_of()
    gone = tmp_path / "Apps" / "AlphaApp"
    if gone.exists():
        gone.rmdir()
    assert h.api.new_chat("alphaapp")["message"] == tools.CLAUDE_NEEDED
    assert not gone.exists()


def test_new_chat_open_chat_and_the_in_app_terminal_say_claude_is_needed(tmp_path, installed):
    h = Harness(tmp_path)
    h.api._which = which_of()
    for reply in (h.api.new_chat("alphaapp"), h.api.open_chat("c1")):
        assert reply["ok"] is False and reply["message"] == tools.CLAUDE_NEEDED
    assert h.spawned == []


def test_term_open_and_quick_task_say_claude_is_needed(tmp_path, monkeypatch):
    monkeypatch.setattr("shutil.which", lambda name: None)
    h = Harness(tmp_path, terms=object())
    assert h.api.term_open("new", "alphaapp") == {"ok": False, "message": tools.CLAUDE_NEEDED}
    reply = h.api.quick_task("alphaapp", "tidy the docs")
    assert reply["ok"] is False and reply["message"] == tools.CLAUDE_NEEDED


def test_the_data_poll_carries_the_claude_check_and_clears_once_installed(tmp_path):
    h = Harness(tmp_path)
    h.api._which = which_of()
    assert h.api.poll_data()["claude"]["found"] is False
    h.api._which = which_of("claude")
    assert h.api.poll_data()["claude"] == {"found": True, "message": "", "url": tools.CLAUDE_SETUP_URL}

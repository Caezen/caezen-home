"""The outside programs Caezen Home can use, and what to do when one is missing.

Claude Code is required: without it there is nothing to open, so the page says so (claude_status, on every data poll) and
every action that would start it refuses with the same plain message (CLAUDE_NEEDED). Windows Terminal (wt.exe) and
PowerShell 7 (pwsh) are optional: they only matter for "pop out" into a separate window; chats normally run in the app's
own terminal tabs. tab_argv picks what to start for a pop-out from what is installed, down to Windows PowerShell, which
every Windows has.
"""
import shutil

from caezen_wt import command_args, tab_title

CLAUDE_SETUP_URL = "https://docs.claude.com/en/docs/claude-code/setup"
CLAUDE_NEEDED = ("Claude Code isn't installed yet, or isn't on your PATH. Install it and sign in (run claude once), "
                 f"then try again: {CLAUDE_SETUP_URL}")


def claude_status(claude_path=None, which=shutil.which) -> dict:
    """{found, message, url} for the page: found is False when claude can't be found. Cheap: one PATH lookup."""
    found = bool(claude_path or which("claude"))
    return {"found": found, "message": "" if found else CLAUDE_NEEDED, "url": CLAUDE_SETUP_URL}


def tab_argv(title: str, cwd: str, command: str, which=shutil.which) -> list:
    """The command line that opens `command` in a window of its own, in the folder `cwd`.

    Windows Terminal and PowerShell 7 when both are there (the original behaviour); Windows Terminal with Windows
    PowerShell when only pwsh is missing; a plain new console window when Windows Terminal is missing."""
    shell = "pwsh" if which("pwsh") else "powershell.exe"
    script = [shell, "-NoLogo", "-NoExit", *command_args(command)]
    if not which("wt.exe") and not which("wt"):
        return script  # no tabs without Windows Terminal: the folder is the launch directory, and the shell opens its own console
    return ["wt.exe", "-w", "0", "nt", "--title", tab_title(title), "--suppressApplicationTitle", "-d", cwd, *script]

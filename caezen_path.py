"""The PATH as Windows has it now, for the programs Caezen starts.

A process keeps the PATH it was started with, so a tool installed while the app is open would be missing from every chat
(and from the app Restart starts, which inherits from this one). This reads the registry again at each start.
"""
import os
import sys

MACHINE_KEY = r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"
USER_KEY = "Environment"


def fresh_path(winreg=None, environ=None, platform: str = None) -> str:
    """The machine PATH, then the user's, then whatever only this process has; duplicates dropped ignoring case.
    This process's PATH unchanged off Windows, or if the registry can't be read."""
    environ = os.environ if environ is None else environ
    current = environ.get("PATH", "")
    if (platform or sys.platform) != "win32":
        return current
    try:
        if winreg is None:
            import winreg
        values = []
        for hive, sub in ((winreg.HKEY_LOCAL_MACHINE, MACHINE_KEY), (winreg.HKEY_CURRENT_USER, USER_KEY)):
            try:
                with winreg.OpenKey(hive, sub) as key:
                    value, kind = winreg.QueryValueEx(key, "Path")
            except FileNotFoundError:  # no PATH of its own, common for the user
                continue
            values.append(winreg.ExpandEnvironmentStrings(value) if kind == winreg.REG_EXPAND_SZ else value)
        entries = {}
        for entry in ";".join([*values, current]).split(";"):
            if entry:
                entries.setdefault(entry.lower(), entry)
        return ";".join(entries.values())
    except Exception:  # a stale PATH is better than no chat
        return current


def child_env() -> dict:
    """This process's environment with the PATH read again."""
    return {**os.environ, "PATH": fresh_path()}

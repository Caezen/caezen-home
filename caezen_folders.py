"""Making a project's folder on this computer when it is missing, so a project shared from another computer (Misc
is `~\\Misc`) can start a chat the first time, with no prompt. Only a plain absolute path with no `..` that sits
strictly under the home folder or under the Projects folder in effect is made, on a drive that exists."""
import os
import re
from pathlib import Path

from caezen_projects import is_home_or_above


class FolderError(Exception):
    """The folder is missing and could not be made; the message is user-facing."""


def _key(path) -> str:
    return os.path.normcase(os.path.normpath(str(path)))


def _strictly_under(path: str, base) -> bool:
    base = _key(base).rstrip("\\/")
    return bool(base) and _key(path).startswith(base + os.sep)


def can_create(path, home=None, projects_root=None) -> tuple:
    """(ok, reason): whether a missing folder may be made automatically. Pure checks on the text and the drive; nothing
    is made. The reason says why not, in words for the person."""
    text = str(path or "")
    if not text:
        return False, "This project has no folder."
    if "\x00" in text or any(part == ".." for part in re.split(r"[\\/]", text)):
        return False, f"Folder not found: {text} (the path isn't a plain full path, so it wasn't created)."
    folder = Path(text)
    if not folder.is_absolute() or not folder.anchor:
        return False, f"Folder not found: {text} (it isn't a full path, so it wasn't created)."
    norm = os.path.normpath(text)
    if not os.path.isdir(folder.anchor):
        return False, f"Folder not found: {text} (the drive {folder.anchor} isn't on this computer, so it wasn't created)."
    home = home if home is not None else Path.home()
    if is_home_or_above(norm, home):
        return False, f"Folder not found: {text} (it is your home folder or above it, so it wasn't created)."
    if _strictly_under(norm, home) or (projects_root is not None and _strictly_under(norm, projects_root)):
        return True, ""
    return False, f"Folder not found: {text} (it's outside your user folder and Projects folder, so it wasn't created automatically)."


def ensure_project_folder(path, home=None, projects_root=None) -> tuple:
    """(ok, created, message): ok is True when the folder exists afterwards. created says this call made it, and the
    message then reads "Created the folder <path>". When ok is False the message says why in plain words."""
    text = str(path or "")
    ok, reason = can_create(text, home, projects_root)
    if not ok and (not text or "\x00" in text or not Path(text).is_absolute()):
        return False, False, reason  # never look at the disk for these: a relative path would resolve against the cwd
    try:
        if os.path.isdir(text):
            return True, False, ""
        if os.path.exists(text):
            return False, False, f"{text} is a file, not a folder, so a chat can't start there."
    except (OSError, ValueError):
        pass
    if not ok:
        return False, False, reason
    norm = os.path.normpath(text)
    try:
        Path(norm).mkdir(parents=True, exist_ok=True)
    except (OSError, ValueError) as exc:
        return False, False, f"Couldn't create the folder {text}: {getattr(exc, 'strerror', None) or exc}"
    return True, True, f"Created the folder {text}"


def require_project_folder(path, home=None, projects_root=None) -> str:
    """Like ensure_project_folder but raises FolderError on failure; returns "" when the folder was there already, else
    the "Created the folder ..." note."""
    ok, created, message = ensure_project_folder(path, home, projects_root)
    if not ok:
        raise FolderError(message)
    return message if created else ""

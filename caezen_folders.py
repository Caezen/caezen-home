"""Making a project's folder on this computer when it is missing, so a project shared from another computer (Misc
is `~\\Misc`) can start a chat the first time, with no prompt. Only a plain absolute path on a drive that exists is
made; the home folder and anything above it are never created."""
import os
from pathlib import Path

from caezen_projects import is_home_or_above


class FolderError(Exception):
    """The folder is missing and could not be made; the message is user-facing."""


def ensure_project_folder(path, home=None) -> tuple:
    """(ok, created, message): ok is True when the folder exists afterwards. created says this call made it, and the
    message then reads "Created the folder <path>". When ok is False the message says why in plain words."""
    text = str(path or "")
    if text and Path(text).is_dir():
        return True, False, ""
    if not text:
        return False, False, "This project has no folder."
    folder = Path(text)
    if folder.exists():
        return False, False, f"{text} is a file, not a folder, so a chat can't start there."
    if not folder.is_absolute() or not folder.anchor:
        return False, False, f"Folder not found: {text} (it isn't a full path, so it wasn't created)."
    if not os.path.isdir(folder.anchor):
        return False, False, f"Folder not found: {text} (the drive {folder.anchor} isn't on this computer, so it wasn't created)."
    if is_home_or_above(folder, home):
        return False, False, f"Folder not found: {text} (it is your home folder or above it, so it wasn't created)."
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return False, False, f"Couldn't create the folder {text}: {exc.strerror or exc}"
    return True, True, f"Created the folder {text}"


def require_project_folder(path, home=None) -> str:
    """Like ensure_project_folder but raises FolderError on failure; returns "" when the folder was there already, else
    the "Created the folder ..." note."""
    ok, created, message = ensure_project_folder(path, home)
    if not ok:
        raise FolderError(message)
    return message if created else ""

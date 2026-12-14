"""Small helpers shared by the Api: result dicts, a millisecond clock and the project JSON shape."""
import time
from pathlib import Path

from caezen_data import Project
from caezen_folders import can_create


def _now_ms() -> int:
    return int(time.time() * 1000)


def _isdir(path: str) -> bool:
    return bool(path) and Path(path).is_dir()


def _ok(message: str) -> dict:
    return {"ok": True, "message": message}


def _fail(message: str) -> dict:
    return {"ok": False, "message": message}


def _memory_result(message: str) -> dict:
    return {"ok": False, "message": message, "dir": "", "index_md": "", "files": [], "claude_md": []}


def _project_json(p: Project, home=None, projects_root=None) -> dict:
    missing = bool(p.path) and not _isdir(p.path)
    return {
        "key": p.key, "name": p.name, "path": p.path, "color": p.color,
        "sub": p.sub, "misc": p.misc, "keywords": list(p.keywords), "archived": p.archived,
        "local_only_own": p.local_only,
        "folder_missing": missing,  # the folder is not on this computer
        "folder_auto": missing and can_create(p.path, home, projects_root)[0],  # ...and the first chat makes it
    }

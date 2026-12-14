"""Tests for making a project's missing folder (caezen_folders): the rules for when it is and is not made."""
import pytest

from caezen_folders import FolderError, can_create, ensure_project_folder, require_project_folder


def test_an_existing_folder_is_left_alone(tmp_path):
    assert ensure_project_folder(str(tmp_path), tmp_path / "home") == (True, False, "")
    assert require_project_folder(str(tmp_path), tmp_path / "home") == ""


def test_a_missing_folder_is_made_with_its_parents(tmp_path):
    target = tmp_path / "a" / "b" / "Misc"
    ok, created, message = ensure_project_folder(str(target), tmp_path)

    assert (ok, created) == (True, True) and message == f"Created the folder {target}"
    assert target.is_dir()
    assert require_project_folder(str(tmp_path / "c"), tmp_path) == f"Created the folder {tmp_path / 'c'}"


def test_a_file_in_the_way_is_refused_clearly(tmp_path):
    (tmp_path / "Misc").write_text("x")
    ok, created, message = ensure_project_folder(str(tmp_path / "Misc"), tmp_path)

    assert (ok, created) == (False, False) and "is a file, not a folder" in message


def test_the_home_folder_and_anything_above_it_is_never_made(tmp_path):
    home = tmp_path / "x" / "home"
    for path in (home, tmp_path / "x"):  # both missing: the home folder itself, and a folder above it
        ok, created, message = ensure_project_folder(str(path), home)
        assert (ok, created) == (False, False) and "home folder or above" in message
        assert not path.exists()
    assert ensure_project_folder(str(home / "Misc"), home)[0] is True  # below home is fine


def test_a_missing_drive_is_refused_not_made(monkeypatch, tmp_path):
    import caezen_folders
    monkeypatch.setattr(caezen_folders.os.path, "isdir", lambda p: False)  # the anchor (the drive) is not there
    ok, created, message = ensure_project_folder(str(tmp_path / "Nope" / "Misc"), tmp_path)

    assert (ok, created) == (False, False) and "isn't on this computer" in message
    assert not (tmp_path / "Nope").exists()


def test_a_relative_or_empty_path_is_refused_whatever_the_cwd_holds(tmp_path, monkeypatch):
    (tmp_path / "Misc").mkdir()
    monkeypatch.chdir(tmp_path)  # a matching relative folder exists: it must still not count
    assert ensure_project_folder("Misc", tmp_path)[:2] == (False, False)
    assert ensure_project_folder("new/Sub", tmp_path)[:2] == (False, False)
    assert not (tmp_path / "new").exists()
    assert ensure_project_folder("", tmp_path)[0] is False


def test_a_dotdot_path_is_refused(tmp_path):
    ok, created, message = ensure_project_folder(str(tmp_path / "a" / ".." / ".." / "Escape"), tmp_path)

    assert (ok, created) == (False, False) and "plain full path" in message
    assert not (tmp_path.parent / "Escape").exists()


def test_a_path_outside_home_and_the_projects_folder_is_refused(tmp_path):
    home, other = tmp_path / "home", tmp_path / "Clients" / "Acme"
    ok, created, message = ensure_project_folder(str(other), home, tmp_path / "Projects")

    assert (ok, created) == (False, False) and "outside your user folder and Projects folder" in message
    assert not other.exists()
    assert can_create(str(home / "Misc"), home, None) == (True, "")


def test_a_path_under_a_projects_folder_outside_home_is_made(tmp_path):
    home, root = tmp_path / "home", tmp_path / "Work" / "Projects"
    ok, created, _ = ensure_project_folder(str(root / "Acme" / "Site"), home, root)

    assert (ok, created) == (True, True) and (root / "Acme" / "Site").is_dir()
    assert ensure_project_folder(str(root), home, root)[1] is False  # the folder itself is never made here


def test_an_embedded_nul_is_a_plain_failure(tmp_path):
    assert ensure_project_folder(str(tmp_path / "a\x00b"), tmp_path)[:2] == (False, False)


def test_an_os_error_becomes_a_plain_message(monkeypatch, tmp_path):
    from pathlib import Path

    def boom(self, *a, **k):
        raise PermissionError(13, "Access is denied")
    monkeypatch.setattr(Path, "mkdir", boom)
    ok, created, message = ensure_project_folder(str(tmp_path / "Misc"), tmp_path)

    assert (ok, created) == (False, False)
    assert message == f"Couldn't create the folder {tmp_path / 'Misc'}: Access is denied"
    with pytest.raises(FolderError, match="Couldn't create the folder"):
        require_project_folder(str(tmp_path / "Misc"), tmp_path)

"""Settings page methods for the Caezen bridge, mixed into caezen_app.Api: the registry laid out for the page,
saving one setting, and opening the data folder or the log. Saving goes through the alert settings path, so the
alerts watcher sees a change at once. How settings are added is explained at the top of caezen_settings.py.
"""
import logging
import os
import sys
import threading
from pathlib import Path

from caezen_data import APP_DIR, DATA_DIR
import caezen_install
import caezen_settings
from caezen_settings import LOCAL_AI_TEXT, SYNC_PAUSED_NOTE, VARIANT_REASON, entry, check, claude_labels, clean_folder, page_layout  # noqa: F401  (VARIANT_REASON re-exported)
from caezen_win import LOG_PATH

log = logging.getLogger("caezen_app")

INSTALLED_UPDATE_LABEL = "Check for new versions"
INSTALLED_UPDATE_HELP = ("Looks for a new version of Caezen every 6 hours and shows a banner. "
                         "Nothing is installed until you click Update now.")


class SettingsActions:
    _version = None  # git describe of the app folder, read once
    _version_lock = threading.Lock()

    def settings_page(self) -> dict:
        return self._run(self._settings_page)  # read-only: nothing to share

    def set_setting(self, key, value) -> dict:
        free_text = isinstance(key, str) and key in LOCAL_AI_TEXT  # an address or model name is checked once, by the save itself
        reason = "" if free_text and isinstance(value, str) else check(key, value)
        if reason:
            return {"ok": False, "message": reason}
        if entry(key)["type"] == "folder":
            value = clean_folder(value)[0]  # quotes and spaces off, a normal Windows path
        saved = self._guarded(self._save_alert_settings, {key: value})
        if not saved["ok"]:
            return {"ok": False, "message": saved["message"]}
        if free_text and saved["settings"][key] != value.strip():
            return {"ok": False, "message": "That value could not be saved."}
        reply = {"ok": True, "message": "Saved", "key": key, "value": saved["settings"][key]}
        if entry(key)["type"] == "folder":
            reply["resolved"] = str(self._apps_root)  # the folder now in effect (the automatic one after Use default)
            reply["note"] = self._folder_note()
        return reply

    def open_data_folder(self) -> dict:
        return self._run(self._open_app_path, DATA_DIR, "the data folder")

    def open_log(self) -> dict:
        return self._run(self._open_app_path, self._log_path(), "the log")

    def _settings_page(self) -> dict:
        about = {"version": self._app_version(), "data_dir": str(DATA_DIR), "log_file": str(self._log_path()),
                 "variant": self._variant, "mode": caezen_install.current_mode()}
        settings = self._alert_settings()
        if about["mode"] == "installed":
            about["channel"] = "pre-release" if settings.get("prerelease_updates") else "stable"
        labels = claude_labels(caezen_settings.CLAUDE_SETTINGS)
        resolved = {"projects_folder": str(self._apps_root)}
        notes = {"projects_folder": self._folder_note()}
        page = page_layout(settings, self._startup_state(), self._variant, about, labels, resolved, notes)
        for section in page["sections"]:
            if about["mode"] == "installed":  # "Update automatically" becomes "check for new releases": the installer does the rest
                for row in section["entries"]:
                    if row["key"] == "auto_update":
                        row.update(label=INSTALLED_UPDATE_LABEL, help=INSTALLED_UPDATE_HELP)
            else:  # the pre-release channel is an installed copy's choice
                section["entries"] = [r for r in section["entries"] if r["key"] != "prerelease_updates"]
        return page

    def _folder_note(self) -> str:
        """Said under the Projects folder row when project sync has a claude-memory copy but no folder is chosen."""
        paused = self._sync is not None and getattr(self._sync, "lacks_folder", False)
        return SYNC_PAUSED_NOTE if paused else ""

    def _startup_state(self):
        if sys.platform != "win32":
            return False, "Start with Windows works only on Windows."
        return bool(self._startup.enabled()), ""

    def _log_path(self) -> Path:
        return DATA_DIR / f"caezen_app-{self._variant}.log" if self._variant else LOG_PATH

    def _app_version(self) -> str:
        with self._version_lock:
            if self._version is None:
                self._version = caezen_install.install_info(APP_DIR).version
            return self._version

    def warm_version(self) -> None:
        """Reads the git version in the background, so opening Settings never waits on git."""
        threading.Thread(target=self._app_version, daemon=True).start()

    def _open_app_path(self, path: Path, what: str) -> dict:  # only ever the exact paths above, never one from the page
        if not Path(path).exists():
            return {"ok": False, "message": f"Couldn't find {what} yet."}
        try:
            self._shell_open(str(path))
        except OSError as exc:
            log.warning("could not open %s: %s", path, exc)
            return {"ok": False, "message": f"Couldn't open {what}."}
        return {"ok": True, "message": f"Opening {what}"}

    def _shell_open(self, path: str) -> None:  # tests replace this
        os.startfile(path)  # type: ignore[attr-defined]  # Windows only

"""Release-update methods for the Caezen Home bridge, mixed in through caezen_app_update.UpdateActions: an installed copy
(caezen_install) looks on GitHub for a newer release, tells the page through update_status()["release"], and on a click
downloads, verifies and starts the installer. The pure parts are in caezen_release_update.

A background thread checks ~30 s after start-up and every 6 hours while the auto_update setting ("Check for new versions")
is on; the Settings button checks at once. Nothing is ever installed without the person clicking Update now, and nothing
runs in git or plain mode, in a smoke run or in a --variant window.

release status: {version, html_url, state, percent, message}; state is available | downloading | starting | error.
"""
import json
import logging
import subprocess
import threading
from pathlib import Path

import caezen_install
import caezen_release_update as ru
from caezen_app_alerts import SETTINGS_FILE

log = logging.getLogger("caezen_app")

FIRST_RELEASE_CHECK_SECONDS = 30
RELEASE_CHECK_EVERY_SECONDS = 6 * 60 * 60
CLOSE_AFTER_SECONDS = 0.3


_INIT = threading.Lock()  # makes the lazy set-up below happen once, whichever thread gets there first


class ReleaseActions:
    def _release_state_(self) -> threading.Lock:
        if getattr(self, "_release_lock", None) is None:
            with _INIT:
                if getattr(self, "_release_lock", None) is None:
                    self._release = None  # the Release on offer, or None
                    self._release_state = ""
                    self._release_percent = 0
                    self._release_message = ""
                    self._release_check_lock = threading.Lock()  # one check at a time
                    self._release_lock = threading.Lock()  # last: its presence means the rest is there
        return self._release_lock

    def _release_on(self) -> bool:
        """Installed copies only, and not in a smoke run or a variant window (the main window does it)."""
        return caezen_install.updates_from_installer() and not getattr(self, "_variant", "")

    def _release_settings(self) -> tuple:
        """(check on, pre-releases wanted) from settings.json; check on is None when the file can't be read. A missing file
        means the defaults: on, stable only."""
        try:
            data = json.loads(Path(SETTINGS_FILE).read_text(encoding="utf-8"))
        except FileNotFoundError:
            return True, False
        except (OSError, ValueError):
            return None, False
        if not isinstance(data, dict):
            return None, False
        return data.get("auto_update", True) is not False, data.get("prerelease_updates", False) is True

    def release_status(self) -> "dict | None":
        self._release_state_()
        with self._release_lock:
            rel = self._release
            if rel is None or not self._release_state:
                return None
            return {"version": str(rel.version), "html_url": rel.html_url, "state": self._release_state,
                    "percent": self._release_percent, "message": self._release_message}

    def _start_release_watch(self) -> None:  # underscore: not published to the page
        if not self._release_on():
            return
        self._update_lock_()
        threading.Thread(target=self._release_loop, name="caezen-release-check", daemon=True).start()

    def _release_loop(self) -> None:
        ru.sweep_old_updates()  # installers downloaded on an earlier day
        wait = getattr(self, "_release_first", FIRST_RELEASE_CHECK_SECONDS)
        while not self._update_stop.wait(wait):
            try:
                on, _ = self._release_settings()
                if on:
                    self._release_check()
                elif on is None:
                    log.warning("release check skipped: settings.json couldn't be read; will retry")
            except Exception:  # one bad round must not end the checks for good
                log.exception("release check round failed")
            wait = getattr(self, "_release_every", RELEASE_CHECK_EVERY_SECONDS)

    def _release_check(self) -> dict:
        """One look at GitHub; keeps what it finds for the banner. {state, message}; never raises."""
        if not self._release_on():
            return {"state": "skipped", "message": "Updates here come another way."}
        self._release_state_()
        if not self._release_check_lock.acquire(blocking=False):
            return {"state": "skipped", "message": "A check is already running."}
        try:
            _, pre = self._release_settings()
            result = ru.check(self._app_version(), pre, getattr(self, "_release_opener", None) or ru.default_opener)
        finally:
            self._release_check_lock.release()
        rel = result["release"]
        with self._release_lock:
            if self._release_state in ("downloading", "starting"):
                pass  # an install is under way; leave it alone
            elif rel is not None:
                if self._release is None or self._release.version != rel.version or self._release_state != "error":
                    self._release, self._release_state, self._release_percent, self._release_message = rel, "available", 0, ""
            elif result["state"] == "uptodate":
                self._release, self._release_state = None, ""
        return {"state": result["state"], "message": result["message"]}

    def _release_check_now(self) -> dict:
        """The Settings button in an installed copy: {ok, state, message}."""
        if getattr(self, "_variant", ""):
            return {"ok": False, "state": "skipped", "message": "Only the main window checks for updates."}
        r = self._release_check()
        return {"ok": r["state"] in ("uptodate", "available", "pending"), "state": r["state"], "message": r["message"]}

    def release_install(self) -> dict:
        """Update now: downloads and verifies the installer in the background (progress shows in release_status), then runs
        it silently and closes this window. {ok, message}."""
        self._release_state_()
        if not self._release_on():
            return {"ok": False, "message": "Updates here come another way."}
        close = getattr(self, "_close_window", None)
        if close is None:
            return {"ok": False, "message": "Can't update from here."}
        if getattr(self, "move_in_flight", lambda: False)():
            return {"ok": False, "message": "A project move is running. Update once it has finished."}
        with self._release_lock:
            if self._release is None or self._release_state not in ("available", "error"):
                return {"ok": False, "message": "There is no update to install."}
            rel = self._release
            self._release_state, self._release_percent, self._release_message = "downloading", 0, ""
        log.info("update: Update now pressed for %s", rel.version)
        threading.Thread(target=self._release_install_run, args=(rel, close), name="caezen-release-install", daemon=True).start()
        return {"ok": True, "message": ""}

    def _release_progress(self, done: int, total: int) -> None:
        with self._release_lock:
            self._release_percent = min(99, int(done * 100 / total)) if total else 0

    def _release_failed(self, message: str) -> None:
        log.warning("update: failed: %s", message)
        with self._release_lock:
            self._release_state, self._release_message = "error", message

    def _release_install_run(self, rel: "ru.Release", close) -> None:
        try:
            got = ru.download_installer(rel, self._app_version(), getattr(self, "_release_opener", None) or ru.default_opener,
                                         self._release_progress, getattr(self, "_release_run", None) or subprocess.run)
            if getattr(self, "move_in_flight", lambda: False)():  # a move started since the click: don't quit half-way
                raise ru.ReleaseError("A project move started. Update once it has finished.")
            ru.start_installer(got, getattr(self, "_release_popen", None) or subprocess.Popen)
        except ru.ReleaseError as exc:
            self._release_failed(str(exc))
            return
        except Exception:
            log.exception("update: crashed")
            self._release_failed("Something went wrong while updating.")
            return
        log.info("update: installer started; closing Caezen Home")
        with self._release_lock:
            self._release_state, self._release_percent = "starting", 100
        threading.Timer(CLOSE_AFTER_SECONDS, close).start()

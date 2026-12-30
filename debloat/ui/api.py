"""JSON routes for the local page. The page sends app IDs; every rule is checked here."""

from __future__ import annotations

import os
import secrets
import sys
import threading
import time
from dataclasses import asdict

from ..android import setup
from ..android import guided
from ..android import ads as android_ads
from ..android.guided import session_folder, workflow
from ..android.adb import Adb, AdbError, is_wireless
from ..android.policy import REMOVE
from .. import selection as selection_file, settings, state as state_store
from ..engine import (
    AndroidBackend, BusyError, SelectionError, WindowsBackend, list_history, run_apply, run_restore, run_undo,
)
from ..errors import DebloatError
from ..windows.system import WindowsHost
from ..windows import ads as windows_ads
from ..windows.records import record_id as windows_record_id
from .jobs import JobBusyError, Jobs


class ApiError(DebloatError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def _id_list(value: object) -> list[str]:
    if not isinstance(value, list) or not value or not all(isinstance(item, str) for item in value):
        raise ApiError(400, "Select at least one app.")
    return value


def _exclusive(handler):
    """Keep settings changes and job startup mutually exclusive across request threads."""
    def run(self, body):
        if not self._operation_lock.acquire(blocking=False):
            raise ApiError(409, "Wait for the current operation to finish.")
        try:
            if self.jobs.busy:
                raise ApiError(409, "Wait for the current operation to finish.")
            return handler(self, body)
        finally:
            self._operation_lock.release()

    return run


def _ads_summary(results) -> str:
    """'Turned off 2 settings and turned 1 back on.' for a Windows Block ads apply."""
    off = sum(row.status in ("changed", "reapplied") for row in results)
    back = sum(row.status == "restored" for row in results)

    def noun(n):
        return f"{n} setting{'' if n == 1 else 's'}"

    if off and back:
        return f"Turned off {noun(off)} and turned {back} back on."
    if back:
        return f"Turned {noun(back)} back on."
    return f"Turned off {noun(off)}." if off else "Nothing needed changing."


class Api:
    def __init__(self, quit_event: threading.Event, make_host=lambda: WindowsHost(shield=True),
                 make_adb=Adb, installer=setup.install, phone=False):
        self._quit = quit_event
        self.phone = phone
        self._make_host = make_host
        self._make_adb = make_adb
        self._installer = installer
        self.jobs = Jobs()
        self._operation_lock = threading.Lock()
        self._review: dict | None = None  # only the newest review can be applied
        self._review_lock = threading.Lock()
        self._guide = None
        self._guide_page = None
        self._guide_device = ""
        self._handlers = {
            "/api/ads": self._ads,
            "/api/ads/apply": self._ads_apply,
            "/api/ads/restore": self._ads_restore,
            "/api/android": self._android,
            "/api/adb-install": self._install_adb,
            "/api/adb-folder": self._adb_folder,
            "/api/adb-wireless": self._adb_wireless,
            "/api/devices": self._devices,
            "/api/apps": self._apps,
            "/api/review": self._start_review,
            "/api/apply": self._apply,
            "/api/job": self._job,
            "/api/job/stop": self._stop,
            "/api/history": self._history,
            "/api/restore": self._restore,
            "/api/undo": self._undo,
            "/api/selection/save": self._selection_save,
            "/api/selection/load": self._selection_load,
            "/api/heartbeat": lambda body: {},
            "/api/quit": self._quit_app,
        }
        self.routes = set(self._handlers)

    @property
    def busy(self) -> bool:
        return self.jobs.busy or self._operation_lock.locked()

    def handle(self, route: str, body: dict) -> tuple[int, dict]:
        try:
            if self.phone:
                if route in {"/api/adb-install", "/api/adb-folder", "/api/adb-wireless",
                             "/api/selection/save", "/api/selection/load", "/api/quit", "/api/apply", "/api/review", "/api/apps"}:
                    raise ApiError(400, "Not available on the phone app.")
                if route in {"/api/restore", "/api/undo", "/api/ads/apply", "/api/ads/restore"}:
                    if body.get("confirmed") is not True:
                        raise ApiError(400, "Confirm the change on this phone first.")
            return 200, self._handlers[route](body)
        except ApiError as exc:
            return exc.status, {"error": str(exc)}
        except (BusyError, JobBusyError) as exc:
            return 409, {"error": str(exc)}
        except SelectionError as exc:
            return 400, {"error": str(exc)}
        except (android_ads.AdsError, windows_ads.AdsError) as exc:
            return 400, {"error": str(exc)}
        except DebloatError as exc:
            return 502, {"error": str(exc)}
        except Exception as exc:
            return 500, {"error": f"Unexpected error: {exc}"}

    def _backend(self, body: dict) -> WindowsBackend | AndroidBackend:
        """A new backend each time, because backends remember the last inventory."""
        if self.phone:
            if body.get("platform") != "android" or body.get("device_id") != "local":
                raise ApiError(400, "Choose this phone.")
            adb = self._make_adb()
            return AndroidBackend(adb, self._local_device(adb))
        if body.get("platform") == "android":
            adb = self._make_adb()
            for phone in adb.devices():
                if phone.serial == body.get("device_id") and phone.state == "device":
                    return AndroidBackend(adb, adb.hydrate(phone))
            raise ApiError(400, "Reconnect and unlock the selected phone, then check again.")
        if body.get("platform") != "windows":
            raise ApiError(400, "Choose a device first.")
        host = self._make_host()
        if not host.is_windows:
            raise ApiError(400, "This computer is not running Windows.")
        backend = WindowsBackend(host)
        if body.get("device_id") != backend.target.device_id:
            raise ApiError(400, "That device is no longer available. Choose it again.")
        return backend

    def _open_round(self) -> dict | None:
        """The step of a round that already changed the phone and still needs its restart, check or undo."""
        page = self._guide_page
        if page and (page["kind"] not in ("review", "confirm", "report") or page.get("waiting")):
            return page
        return None

    def _ads_status(self, backend, body):
        if isinstance(backend, AndroidBackend):
            preview = android_ads.plan(backend.adb, backend.device, body.get("server", android_ads.DEFAULT_SERVER))
            return dict(platform="android", **preview["status"], target=preview["target"], note=preview["note"])
        return dict(platform="windows", rows=windows_ads.rows_json(windows_ads.plan(backend.host)),
                    recorded=windows_ads.recorded(backend.host), note=windows_ads.NOTE)

    def _ads(self, body):
        return self._ads_status(self._backend(body), body)

    @_exclusive
    def _ads_apply(self, body):
        backend = self._backend(body)
        if isinstance(backend, AndroidBackend):
            message = android_ads.apply(backend.adb, backend.device,
                                        body.get("server", android_ads.DEFAULT_SERVER), body.get("replace", False))
            return dict(self._ads_status(backend, body), message=message, ok=True)
        # Windows: 'undo' lists settings to put back, 'ids' lists settings to turn off
        # (all when absent), so one Apply can do both.
        undo = set(body.get("undo") or [])
        if undo & set(body.get("ids") or []):
            raise ApiError(400, "A setting cannot be turned off and put back at the same time.")
        results = windows_ads.apply(backend.host, body.get("ids"))
        if undo:
            restored = {row.setting.id: row for row in windows_ads.restore(backend.host, sorted(undo))}
            results = [restored.pop(row.setting.id, row) for row in results] + list(restored.values())
        ok = all(row.status not in ("failed", "left") for row in results)
        return dict(self._ads_status(backend, body), results=windows_ads.rows_json(results), ok=ok,
                    message=_ads_summary(results) if ok else "Some settings were left unchanged or failed. Review the results.")

    @_exclusive
    def _ads_restore(self, body):
        backend = self._backend(body)
        if isinstance(backend, AndroidBackend):
            message = android_ads.restore(backend.adb, backend.device)
            return dict(self._ads_status(backend, {}), message=message, ok=True)
        results = windows_ads.restore(backend.host)
        ok = all(row.status not in ("failed", "left") for row in results)
        return dict(self._ads_status(backend, body), results=windows_ads.rows_json(results), ok=ok,
                    message="Original ad preferences restored." if ok else "Some settings could not be restored. Their backups were kept.")

    def _devices(self, body: dict) -> dict:
        if self.phone:
            from ..android import pending

            row = dict(platform="android", device_id="local", label="This phone", detail="",
                       stage="ready", ready=True, can_restore=True, problem="", fix="")
            try:
                row["detail"] = self._local_device(self._make_adb()).label
            except (ApiError, AdbError) as exc:
                row.update(stage="offline", ready=False, can_restore=False, problem=str(exc))
            saved = pending.load()
            return dict(devices=[row], wireless=[], system="android", phone=True,
                        pending=saved is not None, page=self._guide_page,
                        warning="The saved check could not be read. Review History for recorded removals."
                        if self._recent_bad_check(pending) else "")
        host = self._make_host()
        info = host.host_info()
        name = info.get("machine") or "windows-pc"
        device_id = windows_record_id(info)
        problem = fix = ""
        ready = True
        if not host.is_windows:
            ready, problem = False, "This computer is not running Windows."
            fix = "Open Debloat Kit on the Windows PC you want to clean up."
        elif not host.ps_available:
            ready, problem = False, "Windows PowerShell was not found."
            fix = "Turn it on in Windows Features, or ask whoever manages this PC."
        elif not host.winget_available:
            problem = "winget is missing, so classic apps cannot be removed and no app can be restored automatically."
            fix = "Install App Installer from the Microsoft Store, then check again."
        device = {
            "platform": "windows",
            "device_id": device_id,
            "label": name,
            "detail": info.get("os", "Windows"),
            "ready": ready,
            "can_restore": ready and host.winget_available,
            "problem": problem,
            "fix": fix,
        }
        adb = self._make_adb()
        wireless = adb.discover() if adb.available else {"pair": [], "connect": []}
        system = {"win32": "windows", "darwin": "mac"}.get(sys.platform, "linux")
        return {"devices": [device, *self._phones()], "wireless": wireless, "system": system,
                "page": self._open_round(), "page_device": self._guide_device}

    @staticmethod
    def _check_owner(adb):
        # All shared engine commands act on user 0, including History and Private DNS.
        if adb.shell("local", "am get-current-user").stdout.strip() != "0":
            raise ApiError(400, "Open Debloat Kit as the phone's owner to continue.")

    @staticmethod
    def _recent_bad_check(pending):
        """Warn about an unreadable check for a day, then stop: History keeps the record."""
        bad = pending.pending_path().with_name("pending.bad.json")
        try:
            return time.time() - bad.stat().st_mtime < 86400
        except OSError:
            return False

    def _local_device(self, adb):
        for device in adb.devices():
            if device.serial == "local" and device.state == "device":
                self._check_owner(adb)
                return adb.hydrate(device)
        raise ApiError(400, "Start Shizuku and open Debloat Kit again.")

    @_exclusive
    def _install_adb(self, body: dict) -> dict:
        if body.get("accepted") is not True:
            raise ApiError(400, "Accept the Android SDK license before downloading.")
        if os.environ.get("ADB"):
            raise ApiError(409, "Clear or correct the ADB environment variable and restart Debloat Kit.")
        self._installer()
        return {}

    @_exclusive
    def _adb_folder(self, body: dict) -> dict:
        folder = body.get("folder")
        if not settings.adb_path(folder):
            raise ApiError(400, "Enter the full path to the Platform-Tools folder containing adb or adb.exe.")
        settings.save({**settings.load(), "adb_folder": folder})
        return {}

    @_exclusive
    def _adb_wireless(self, body: dict) -> dict:
        """Pair (when a code is given) and connect over Wi-Fi. Empty addresses are found on the network."""
        connect, pair, code = (body.get(key) or None for key in ("address", "pair_address", "code"))
        if not all(isinstance(value, (str, type(None))) for value in (connect, pair, code)):
            raise ApiError(400, "Enter the addresses as text.")
        adb = self._make_adb()
        if not adb.available:
            raise ApiError(400, "Set up ADB first.")
        if pair and not code:
            raise ApiError(400, "Enter the 6-digit pairing code shown on the phone.")
        if code:
            adb.pair(adb.find_address("pair", pair), code)
        adb.connect(adb.find_address("connect", connect))
        return {}

    def _phones(self) -> list[dict]:
        adb = self._make_adb()
        base = dict(platform="android", device_id="", label="Android phone", detail="USB",
                    ready=False, can_restore=False)
        if not adb.available:
            return [dict(base, stage="adb-missing", problem="ADB is not installed yet.", setup=True,
                         automatic=not os.environ.get("ADB"),
                         fix="Install Android SDK Platform-Tools or check the ADB environment variable.")]
        try:
            phones = adb.devices()
        except AdbError as exc:
            return [dict(base, stage="adb-missing", problem=str(exc), setup=True, automatic=not os.environ.get("ADB"),
                         fix="Check your Platform-Tools installation and try again.")]
        if not phones:
            return [dict(base, stage="no-phone", problem="No phone detected.",
                         fix="Connect your unlocked phone with a USB data cable and enable USB debugging, "
                             "or connect wirelessly below.")]
        rows = []
        for phone in phones:
            row = dict(base, stage=phone.state if phone.state in ("unauthorized", "offline") else "ready",
                       device_id=phone.serial,
                       detail=f"Phone {len(rows)+1}, {'Wi-Fi' if is_wireless(phone.serial) else 'USB'}")
            if phone.state == "device":
                try:
                    info = adb.hydrate(phone)
                    row.update(label=info.label, ready=True, can_restore=True, problem="", fix="")
                    if len(phones) > 1:
                        row.update(problem="Multiple phones connected.", fix="Disconnect other phones if their names match.")
                except AdbError as exc:
                    row.update(stage="offline", problem=str(exc), fix="Reconnect the phone and try again.")
            elif phone.state == "unauthorized":
                row.update(problem="Phone unauthorized.", fix="Unlock the phone and accept the USB debugging prompt.")
            else:
                row.update(problem=f"Phone is {phone.state}.", fix="Reconnect the cable and restart USB debugging.")
            rows.append(row)
        return rows

    @_exclusive
    def _android(self, body):
        """One-time continuations bind each answer to the exact server-side review."""
        reply = body.get("reply")
        if reply is None:
            if body.get("platform") != "android":
                raise ApiError(400, "Choose a phone first.")
            backend = self._backend(body)
            waiting = self._open_round()
            if waiting and not self.phone and body.get("device_id") == self._guide_device:
                return waiting  # starting over would drop the check and undo for changes already made
            self._guide_device = body["device_id"]
            if self._guide:
                self._guide[1].close()
                self._guide = None
            self._guide_page = None
            saved = None
            if self.phone:
                from ..android import pending
                saved = pending.load()
            if saved:
                folder = None
                run = guided.resume(backend.adb, backend.device, saved)
            else:
                folder = session_folder()
                run = workflow(backend.adb, backend.device, folder)
        else:
            if not isinstance(reply, str) or not self._guide or body.get("step") != self._guide[0]:
                raise ApiError(409, "This answer expired. Review the phone again.")
            if self.phone:
                self._check_owner(self._make_adb())
            _, run, folder = self._guide
            self._guide = None
            self._guide_page = None
        try:
            page = run.send(reply)
        except StopIteration as end:
            return dict(kind="done", text=str(end.value), choices=[])
        except Exception as exc:
            run.close()
            if self.phone:
                raise ApiError(502, f"Stopped. {exc}") from exc
            raise ApiError(502, f"Stopped. Session files in {folder}. {exc}") from exc
        key = secrets.token_urlsafe(24)
        self._guide = key, run, folder
        self._guide_page = dict(page, step=key)
        return self._guide_page

    @staticmethod
    def _file_platform(body: dict) -> str:
        platform = body.get("platform")
        if platform not in selection_file.PLATFORMS:
            raise ApiError(400, "Choose a device first.")
        return platform

    @staticmethod
    def _names(value: object, field: str) -> list[str]:
        if value is None:
            return []
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise ApiError(400, f"'{field}' must be a list of names.")
        return value

    def _selection_save(self, body: dict) -> dict:
        """Return a selection file for the page to download. Nothing on the PC changes."""
        platform = self._file_platform(body)
        apps, ads = self._names(body.get("apps"), "apps"), self._names(body.get("ads"), "ads")
        if ads and platform != "windows":
            raise ApiError(400, "Only Windows files can hold ad settings.")
        part = "ad-settings" if ads and not apps else "apps"
        try:
            text = selection_file.dump(platform, apps, ads)
        except selection_file.SelectionError as exc:
            raise ApiError(400, str(exc)) from exc
        return {"text": text, "filename": f"debloat-kit-{platform}-{part}.json"}

    def _selection_load(self, body: dict) -> dict:
        """Check a selection file and return the IDs to tick. Nothing on the PC changes."""
        platform = self._file_platform(body)
        part, text = body.get("part"), body.get("text")
        if part not in (("apps", "ads") if platform == "windows" else ("apps",)) or not isinstance(text, str):
            raise ApiError(400, "Choose a selection file to load.")
        try:
            loaded = selection_file.validate(selection_file.parse(text, platform))
        except selection_file.SelectionError as exc:
            raise ApiError(400, str(exc)) from exc
        if part == "ads":
            return {"ids": list(loaded.ads), "skipped": []}
        wanted = loaded.apps
        if platform == "android":
            page = self._guide_page
            if not page or page["kind"] != "review" or body.get("device_id") != self._guide_device:
                raise ApiError(409, "Open the review for this phone first.")
            # A file lists apps to remove. It cannot ask for a background limit.
            open_ids = {row["package"] for row in page["rows"] if row["group"] != "Keep" and row["action"] in REMOVE}
        else:
            open_ids = {item.id for item in self._backend(body).items() if item.selectable}
        return {"ids": [item for item in wanted if item in open_ids],
                "skipped": [item for item in wanted if item not in open_ids]}

    def _apps(self, body: dict) -> dict:
        return {"apps": [asdict(item) for item in self._backend(body).items()]}

    def _start_review(self, body: dict) -> dict:
        ids = _id_list(body.get("ids"))
        items = self._backend(body).review(ids)
        review = {"id": secrets.token_urlsafe(16), "body": body, "items": items, "ids": [item.id for item in items]}
        with self._review_lock:
            self._review = review
        return {"review_id": review["id"], "apps": [asdict(item) for item in items]}

    @_exclusive
    def _apply(self, body: dict) -> dict:
        with self._review_lock:
            review, self._review = self._review, None
        if review is None or review["id"] != body.get("review_id"):
            raise ApiError(409, "This review is out of date. Check the list again.")
        backend = self._backend(review["body"])
        if isinstance(backend, AndroidBackend):
            raise ApiError(409, "Use the Android review to confirm data retention and rollback.")
        try:
            job = self.jobs.start(
                "apply", backend.target,
                lambda on_event, should_stop: run_apply(
                    backend, review["ids"], "ui", on_event, should_stop, reviewed=review["items"]
                ),
            )
        except SelectionError as exc:
            raise ApiError(409, f"Your apps changed since the review, so nothing was removed. {exc}") from exc
        return {"job_id": job.job_id}

    def _job(self, body: dict) -> dict:
        after = body.get("after")
        if type(after) is not int or after < 0:
            raise ApiError(400, "Invalid position.")
        job = self.jobs.current
        return {"job": job.snapshot(after) if job else None}

    def _stop(self, body: dict) -> dict:
        if self.jobs.current:
            self.jobs.current.stop.set()
        return {}

    def _history(self, body: dict) -> dict:
        backend = self._backend(body)
        runs = [asdict(run) for run in list_history(backend.target, backend.installed_ids())]
        try:
            state_store.load_state()
            warning = ""
        except state_store.StateError as exc:
            warning = f"Apps cannot be restored from here, because the removal record is damaged. {exc}"
        data = {"runs": runs, "warning": warning}
        if self.phone:
            data["note"] = ("Clearing Debloat Kit's storage in Android Settings deletes this history. "
                            "Restore works only while this history exists.")
        return data

    @_exclusive
    def _restore(self, body: dict) -> dict:
        ids = _id_list(body.get("ids"))
        backend = self._backend(body)
        target = backend.target
        # Backups count too: the state file can miss an app that was removed.
        recorded: dict = {}
        for run in list_history(target):
            for row in run.removed:
                record = {key: value for key, value in row.items() if key not in ("restorable", "installed")}
                recorded.setdefault(row.get("package") or row.get("id"), record)
        if any(app_id not in recorded for app_id in ids):
            raise ApiError(400, "Only apps removed by Debloat Kit can be restored here.")
        records = [recorded[app_id] for app_id in dict.fromkeys(ids)]
        job = self.jobs.start(
            "restore", backend.target, lambda on_event, should_stop: run_restore(backend, records, on_event, should_stop)
        )
        return {"job_id": job.job_id}

    @_exclusive
    def _undo(self, body: dict) -> dict:
        """Undo apps Debloat Kit turned off, hid, muted or limited on a phone."""
        ids = list(dict.fromkeys(_id_list(body.get("ids"))))
        backend = self._backend(body)
        if not isinstance(backend, AndroidBackend) or len(backend.open_changes(ids)) != len(ids):
            raise ApiError(400, "Only changes made by Debloat Kit that are still open can be undone here.")
        job = self.jobs.start(
            "undo", backend.target, lambda on_event, should_stop: run_undo(backend, ids, on_event, should_stop)
        )
        return {"job_id": job.job_id}

    @_exclusive
    def _quit_app(self, body: dict) -> dict:
        self._quit.set()
        return {}

"""Run removals and restores, saving every outcome and reporting progress."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .. import state as state_store
from .lock import RunLock
from .model import AppItem, Backend, SelectionError


@dataclass(frozen=True)
class Event:
    """Progress report. ``type`` is started, app_started, app_done or finished."""

    type: str
    index: int
    total: int
    app_id: str = ""
    name: str = ""
    status: str = ""
    message: str = ""
    link: str = ""


@dataclass
class RunResult:
    done: list[dict] = field(default_factory=list)
    failed: list[dict] = field(default_factory=list)
    not_attempted: list[dict] = field(default_factory=list)
    stopped: str = ""  # "", "user", "disconnected", "interrupted" or "error"
    backup_path: Path | None = None


class RunInterrupted(KeyboardInterrupt):
    """Ctrl+C during a run. Everything known was saved first."""

    def __init__(self, result: RunResult):
        super().__init__()
        self.result = result


def _ignore(event: Event) -> None:
    pass


def _never() -> bool:
    return False


def record_key(record: dict) -> dict:
    """The part of a state record that identifies the app."""
    return {key: record[key] for key in ("package", "kind", "id") if key in record}


def _remove(backend: Backend, item: AppItem) -> tuple[bool, str, bool]:
    """Remove an app. After any failure, check whether it is really still there.

    Returns (removed, message, interrupted).
    """
    interrupted = False
    try:
        ok, message = backend.remove(item)
    except KeyboardInterrupt:
        ok, message, interrupted = False, "interrupted", True
    if ok:
        return True, message, False
    try:
        present = backend.is_present(item)
    except KeyboardInterrupt:
        present, interrupted = None, True
    if present is False:
        return True, "Removed", interrupted
    if present is None:
        message = f"{message}; status unknown"
    return False, message, interrupted


def _save(state: dict, backup: dict, path: Path) -> None:
    """State first: restore depends on it. Try the backup even if state fails."""
    try:
        state_store.save_state(state)
    finally:
        state_store.save_backup(backup, path)


def run_apply(
    backend: Backend,
    ids: list[str],
    profile: str,
    on_event: Callable[[Event], None] = _ignore,
    should_stop: Callable[[], bool] = _never,
    *, reviewed: list[AppItem] | None = None,
) -> RunResult:
    """Remove the selected apps, saving after each one.

    The selection is reviewed again under the lock, so protected apps and
    selections made stale by another run are refused before anything changes.
    """
    target = backend.target
    with RunLock():
        items = backend.review(ids)
        if reviewed is not None and items != reviewed:
            raise SelectionError("App details or restore options changed.", ids)
        total = len(items)
        planned = [backend.record(item) for item in items]
        state = state_store.load_state()
        backup = state_store.create_backup(target.platform, target.device_id, target.info, profile, planned)
        path = state_store.save_backup(backup)
        bucket = state_store.ensure_bucket(state, target.platform, target.device_id, target.info)
        result = RunResult(done=backup["removed"], failed=backup["failed"], backup_path=path)
        on_event(Event("started", -1, total))

        for index, item in enumerate(items):
            on_event(Event("app_started", index, total, item.id, item.name))
            ok, message, interrupted = _remove(backend, item)
            timestamp = state_store.utc_now()
            if ok:
                record = {**planned[index], "removed_at": timestamp}
                backup["removed"].append(record)
                state_store.record_removed(bucket, record)
            else:
                backup["failed"].append({**record_key(planned[index]), "error": message, "failed_at": timestamp})

            disconnected = False
            if not ok and not interrupted:
                try:
                    disconnected = not backend.connected()
                except KeyboardInterrupt:
                    interrupted = True
            if interrupted:
                result.stopped = "interrupted"
            elif disconnected:
                result.stopped = "disconnected"
            elif index + 1 < total and should_stop():
                result.stopped = "user"
            if result.stopped:
                result.not_attempted = backup["not_attempted"] = planned[index + 1:]

            save_error = None
            try:
                _save(state, backup, path)
            except state_store.StateError as exc:
                save_error = exc
                result.stopped = "error"
                result.not_attempted = backup["not_attempted"] = planned[index + 1:]
                try:
                    state_store.save_backup(backup, path)
                except state_store.StateError:
                    pass  # the first error is the one to report
            # Report the outcome even if saving failed: the app may already be gone.
            status = "removed" if ok else "failed"
            on_event(Event("app_done", index, total, item.id, item.name, status, message))
            if save_error is not None:
                save_error.result = result
                raise save_error
            if interrupted:
                raise RunInterrupted(result)
            if result.stopped:
                break

        on_event(Event("finished", -1, total))
        return result


def run_undo(
    backend,
    packages: list[str],
    on_event: Callable[[Event], None] = _ignore,
    should_stop: Callable[[], bool] = _never,
) -> RunResult:
    """Undo changes other than removals. Each record is closed as soon as it is reversed."""
    with RunLock():
        apps = backend.open_changes(packages)
        total = len(apps)
        rows = [{"package": app["package"], "name": app["name"]} for app in apps]
        result = RunResult()
        on_event(Event("started", -1, total))
        for index, (app, row) in enumerate(zip(apps, rows)):
            on_event(Event("app_started", index, total, row["package"], row["name"]))
            status, message = backend.undo_changes(app)
            if status == "undone":
                result.done.append({**row, "status": status})
            else:
                result.failed.append({**row, "status": status, "error": message})
                if not backend.connected():
                    result.stopped = "disconnected"
            if not result.stopped and index + 1 < total and should_stop():
                result.stopped = "user"
            on_event(Event("app_done", index, total, row["package"], row["name"], status, message))
            if result.stopped:
                result.not_attempted = rows[index + 1:]
                break
        on_event(Event("finished", -1, total))
        return result


def run_restore(
    backend: Backend,
    records: list[dict],
    on_event: Callable[[Event], None] = _ignore,
    should_stop: Callable[[], bool] = _never,
) -> RunResult:
    """Reinstall recorded apps. State is saved after each one."""
    total = len(records)
    with RunLock():
        state = state_store.load_state()
        bucket = state_store.get_bucket(state, backend.target.platform, backend.target.device_id)
        records = backend.prepare_restore(records)
        result = RunResult()
        on_event(Event("started", -1, total))

        for index, record in enumerate(records):
            app_id, name = record.get("package") or record["id"], record.get("name", "")
            on_event(Event("app_started", index, total, app_id, name))
            try:
                status, message, link = backend.restore(record)
                ok = status in ("restored", "already_installed")
                disconnected = not ok and not backend.connected()
            except KeyboardInterrupt as exc:
                result.failed.append({**record, "status": "failed", "error": "interrupted; status unknown", "link": ""})
                result.not_attempted = records[index + 1:]
                result.stopped = "interrupted"
                raise RunInterrupted(result) from exc

            save_error = None
            if ok:
                result.done.append({**record, "status": status})
                try:
                    state_store.save_restored(state, bucket, record_key(record))
                except state_store.StateError as exc:
                    save_error = exc
            else:
                result.failed.append({**record, "status": status, "error": message, "link": link})
            if save_error is not None:
                result.stopped = "error"
            elif disconnected:
                result.stopped = "disconnected"
            elif index + 1 < total and should_stop():
                result.stopped = "user"
            if result.stopped:
                result.not_attempted = records[index + 1:]
            on_event(Event("app_done", index, total, app_id, name, status, message, link))
            if save_error is not None:
                save_error.result = result
                raise save_error
            if result.stopped:
                break

        on_event(Event("finished", -1, total))
        return result

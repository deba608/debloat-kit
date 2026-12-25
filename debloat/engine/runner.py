"""Run removals and restores, saving every outcome and reporting progress."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .. import state as state_store
from .lock import RunLock
from .model import AppItem, Backend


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


@dataclass
class RunResult:
    done: list[dict] = field(default_factory=list)
    failed: list[dict] = field(default_factory=list)
    not_attempted: list[dict] = field(default_factory=list)
    stopped: str = ""  # "", "user", "disconnected" or "interrupted"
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


def run_apply(
    backend: Backend,
    items: list[AppItem],
    profile: str,
    on_event: Callable[[Event], None] = _ignore,
    should_stop: Callable[[], bool] = _never,
) -> RunResult:
    target, total = backend.target, len(items)
    planned = [backend.record(item) for item in items]
    with RunLock():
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

            # State first: restore depends on it. Try the backup even if state fails.
            try:
                state_store.save_state(state)
            finally:
                state_store.save_backup(backup, path)
            status = "removed" if ok else "failed"
            on_event(Event("app_done", index, total, item.id, item.name, status, message))
            if interrupted:
                raise RunInterrupted(result)
            if result.stopped:
                break

        on_event(Event("finished", -1, total))
        return result

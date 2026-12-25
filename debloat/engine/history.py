"""Read past removals from the backup files."""

from __future__ import annotations

from dataclasses import dataclass

from .. import state as state_store
from .model import Target
from .runner import record_key


@dataclass(frozen=True)
class HistoryRun:
    created_at: str
    removed: list[dict]  # each record gains "restorable"
    failed: list[dict]
    not_attempted: list[dict]


def _rows(backup: dict, key: str) -> list[dict]:
    rows = backup.get(key, [])
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError(f"'{key}' is not a list of records")
    return rows


def list_history(target: Target) -> list[HistoryRun]:
    """Past removals for this device, newest first. Unreadable backups are skipped."""
    runs = []
    for path in state_store.backup_dir().glob("*.json"):
        try:
            backup = state_store.load_backup(path)
            if (backup.get("platform"), backup.get("device_id")) != (target.platform, target.device_id):
                continue
            runs.append(
                HistoryRun(
                    str(backup.get("created_at", "")),
                    _rows(backup, "removed"),
                    _rows(backup, "failed"),
                    _rows(backup, "not_attempted"),
                )
            )
        except (state_store.StateError, ValueError):
            continue
    runs.sort(key=lambda run: run.created_at, reverse=True)

    bucket = state_store.get_bucket(state_store.load_state(), target.platform, target.device_id) or {}
    still_removed = [record_key(row) for row in bucket.get("removed", [])]
    for run in runs:
        for position, row in enumerate(run.removed):
            key = record_key(row)
            # Offer each app once, in the newest run that removed it.
            restorable = key in still_removed
            if restorable:
                still_removed.remove(key)
            run.removed[position] = {**row, "restorable": restorable}
    return runs

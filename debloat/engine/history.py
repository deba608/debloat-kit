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
    unknown: list[dict]  # planned, but the run was cut off before it recorded them


def _unaccounted(planned: list[dict], *recorded: list[dict]) -> list[dict]:
    known = [record_key(row) for rows in recorded for row in rows]
    return [row for row in planned if record_key(row) not in known]


def _rows(backup: dict, key: str) -> list[dict]:
    rows = backup.get(key, [])
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError(f"'{key}' is not a list of records")
    return rows


def list_history(target: Target) -> list[HistoryRun]:
    """Past removals for this device, newest first.

    Unreadable backups are skipped. Recorded removals that no readable backup
    lists come last, in a run without a date. If the state file is damaged,
    past runs are still listed, but nothing in them is restorable.
    """
    runs = []
    for path in state_store.backup_dir().glob("*.json"):
        try:
            backup = state_store.load_backup(path)
            if (backup.get("platform"), backup.get("device_id")) != (target.platform, target.device_id):
                continue
            outcomes = [_rows(backup, key) for key in ("removed", "failed", "not_attempted")]
            planned = _rows(backup, "planned")
            unknown = _unaccounted(planned, *outcomes)
            for row in outcomes[1]:  # failures are saved without a name
                row.setdefault("name", next((p.get("name", "") for p in planned if record_key(p) == record_key(row)), ""))
            runs.append(HistoryRun(str(backup.get("created_at", "")), *outcomes, unknown))
        except (state_store.StateError, ValueError):
            continue
    runs.sort(key=lambda run: run.created_at, reverse=True)

    try:
        state = state_store.load_state()
    except state_store.StateError:
        state = {}
    bucket = state_store.get_bucket(state, target.platform, target.device_id) or {}
    still_removed = list(bucket.get("removed", []))
    for run in runs:
        for position, row in enumerate(run.removed):
            # Offer each app once, in the newest run that removed it.
            key = record_key(row)
            remaining = [other for other in still_removed if record_key(other) != key]
            run.removed[position] = {**row, "restorable": len(remaining) < len(still_removed)}
            still_removed = remaining
    if still_removed:
        runs.append(HistoryRun("", [{**row, "restorable": True} for row in still_removed], [], [], []))
    return runs

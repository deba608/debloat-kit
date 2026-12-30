"""Read past removals from the backup files."""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from .. import state as state_store
from ..android import changes
from .model import AppItem, Target
from .runner import record_key


@dataclass(frozen=True)
class HistoryRun:
    created_at: str
    removed: list[dict]  # each record gains "restorable" and "installed" (None: not known)
    failed: list[dict]
    not_attempted: list[dict]
    unknown: list[dict]  # planned, but the run was cut off before it recorded them
    changed: list[dict] = field(default_factory=list)  # each record gains "undoable"


def _unaccounted(planned: list[dict], *recorded: list[dict]) -> list[dict]:
    known = [record_key(row) for rows in recorded for row in rows]
    return [row for row in planned if record_key(row) not in known]


def _rows(backup: dict, key: str) -> list[dict]:
    rows = backup.get(key, [])
    if not isinstance(rows, list):
        return []
    identity = "package" if backup["platform"] == "android" else "id"
    return [row for row in rows if isinstance(row, dict) and isinstance(row.get(identity), str) and row[identity]]


def list_history(target: Target, installed: set[str] | None = None) -> list[HistoryRun]:
    """Past removals for this device, newest first.

    Unreadable backups are skipped. Recorded removals that no readable backup
    lists come last, in a run without a date.

    With ``installed`` (lowercase IDs), every removed app that is not installed
    is restorable, even if the state file lost it. Without it, only apps in the
    state file are. Each app is offered once, in the newest run that removed it.
    """
    runs = []
    for path in state_store.backup_dir().glob("*.json"):
        try:
            backup = state_store.load_backup(path)
            if backup.get("platform") != target.platform or backup.get("device_id") not in (target.device_id, *target.aliases):
                continue
            outcomes = [_rows(backup, key) for key in ("removed", "failed", "not_attempted")]
            planned = _rows(backup, "planned")
            changed = _rows(backup, "changed")
            unknown = _unaccounted(planned, *outcomes, changed)
            if not any(outcomes) and not unknown and not changed:
                continue
            for row in unknown:
                app_id = row.get("package") or row["id"]
                row["installed"] = None if installed is None else app_id.lower() in installed
            for row in outcomes[1]:  # failures are saved without a name
                row.setdefault("name", next((p.get("name", "") for p in planned if record_key(p) == record_key(row)), ""))
            runs.append(HistoryRun(str(backup.get("created_at", "")), *outcomes, unknown, changed))
        except (state_store.StateError, ValueError):
            continue
    runs.sort(key=lambda run: run.created_at, reverse=True)

    try:
        state = state_store.load_state()
    except state_store.StateError:
        state = {}
    bucket = state_store.get_bucket(state, target.platform, target.device_id) or {}
    recorded = list(bucket.get("removed", []))
    listed = [record_key(row) for run in runs for row in run.removed]
    extra = [row for row in recorded if record_key(row) not in listed]
    if extra:
        runs.append(HistoryRun("", extra, [], [], []))

    in_state = [record_key(row) for row in recorded]
    offered = []
    for run in runs:
        for position, row in enumerate(run.removed):
            key = record_key(row)
            present = None if installed is None else str(row.get("package") or row.get("id")).lower() in installed
            gone = key in in_state if present is None else not present
            run.removed[position] = {**row, "restorable": gone and key not in offered, "installed": present}
            offered.append(key)
    _mark_undoable(runs, installed or set())
    return runs


def _mark_undoable(runs: list[HistoryRun], installed: set[str]) -> None:
    """Offer one undo per app, on its newest open change. It reverses the older ones too."""
    offered = set()
    for run in runs:
        for position in reversed(range(len(run.changed))):
            row = run.changed[position]
            package = row.get("package", "")
            # A hidden app does not count as installed until it is unhidden.
            undoable = (changes.can_undo(row) and package not in offered
                        and (package.lower() in installed or row["action"] == "hide"))
            if undoable:
                offered.add(package)
            run.changed[position] = {**{key: value for key, value in row.items() if key != "undo"}, "undoable": undoable}


def came_back(target: Target, installed: set[str] | None) -> dict[str, str]:
    """Apps this device still has recorded as removed that are installed again.

    ``installed`` holds lowercase IDs; None (inventory unknown) finds nothing.
    Maps each lowercase ID to its latest removal time ("" when not recorded).
    Restored apps leave the state file, so they never count.
    """
    if not installed:
        return {}
    try:
        state = state_store.load_state()
    except state_store.StateError:
        return {}
    bucket = state_store.get_bucket(state, target.platform, target.device_id) or {}
    rows = bucket.get("removed", [])
    found: dict[str, str] = {}
    for row in rows if isinstance(rows, list) else []:
        app_id = row.get("package") or row.get("id") if isinstance(row, dict) else None
        if not isinstance(app_id, str) or app_id.lower() not in installed:
            continue
        when = str(row.get("removed_at") or "")
        found[app_id.lower()] = max(when, found.get(app_id.lower(), ""))
    return found


def mark_back(target: Target, items: list[AppItem]) -> list[AppItem]:
    """Flag apps that came back. They start unticked: someone may have reinstalled them on purpose."""
    back = came_back(target, {item.id.lower() for item in items})
    return [replace(item, back=True, removed_at=back[item.id.lower()], preselected=False)
            if item.id.lower() in back else item for item in items]

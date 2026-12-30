"""Changes other than removals (apps turned off, hidden, muted or limited) and their undo records.

Each run's backup file lists its changes with the commands that reverse them. A change is
outstanding until its row gets ``undone_at``. Commands read from a file only ever run when they
match the known inverse of that row's action for that row's package.
"""

from __future__ import annotations

from pathlib import Path

from .. import state as state_store
from .pending import is_undo_command, safe_package

ACTIONS = {"disable", "hide", "mute", "background", "restrict"}


def can_undo(row) -> bool:
    if not isinstance(row, dict) or row.get("undone_at"):
        return False
    package, action, commands = row.get("package"), row.get("action"), row.get("undo")
    return (safe_package(package) and isinstance(action, str) and action in ACTIONS
            and isinstance(commands, list) and bool(commands)
            and all(isinstance(command, str) and is_undo_command(package, command, {action}) for command in commands))


def outstanding(device_ids) -> list[tuple[Path, int, dict]]:
    """Every change on this phone that can still be undone, newest first."""
    found = []
    for path in state_store.backup_dir().glob("*.json"):
        try:
            backup = state_store.load_backup(path)
        except state_store.StateError:
            continue
        if backup.get("platform") != "android" or backup.get("device_id") not in device_ids:
            continue
        rows = backup.get("changed")
        for index, row in enumerate(rows if isinstance(rows, list) else []):
            if can_undo(row):
                found.append((str(backup.get("created_at", "")), index, path, row))
    found.sort(key=lambda item: item[:2], reverse=True)
    return [(path, index, row) for _, index, path, row in found]


def mark_undone(path: Path, index: int) -> None:
    backup = state_store.load_backup(path)
    backup["changed"][index]["undone_at"] = state_store.utc_now()
    state_store.save_backup(backup, path)


def mark_commands_undone(device_ids, entries) -> None:
    """Close the newest record of each (package, commands) that a restart check just reversed."""
    rows = outstanding(device_ids)
    for package, commands in entries:
        for item in rows:
            path, index, row = item
            if row["package"] == package and row["undo"] == list(commands):
                mark_undone(path, index)
                rows.remove(item)
                break

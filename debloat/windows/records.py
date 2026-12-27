"""Saved records for this PC, keyed so that renaming the PC keeps them."""

from __future__ import annotations

from .. import state as state_store


def _name(info: dict) -> str:
    return info.get("machine") or "windows-pc"


def aliases(info: dict) -> tuple[str, ...]:
    """Older IDs this PC's records and backups may carry (its name)."""
    return (_name(info),) if info.get("machine_id") else ()


def record_id(info: dict) -> str:
    """The key for this PC's saved records: Windows' MachineGuid when known, else the
    PC name. Records saved under the current name are moved over first, so a later
    rename keeps them. Call before loading state to edit it."""
    guid = info.get("machine_id")
    if not guid:
        return _name(info)
    state_store.adopt_buckets("windows", guid, info, lambda old_id: old_id in aliases(info))
    return guid

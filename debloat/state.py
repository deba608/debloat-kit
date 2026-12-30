"""Persistent state and backups for removals (shared by Android and Windows)."""

from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .errors import DebloatError


class StateError(DebloatError):
    """Raised when state or backup files cannot be read or written."""

    result = None  # the engine's RunResult, when a run was under way


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def home_dir() -> Path:
    override = os.environ.get("DEBLOAT_HOME")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".debloat-kit"


def backup_dir() -> Path:
    return home_dir() / "backups"


def state_path() -> Path:
    return home_dir() / "state.json"


def bucket_key(platform: str, device_id: str) -> str:
    return f"{platform}:{device_id}"


def _retry(action):
    """Retry for about a second: Windows locks files while another program has them open."""
    for attempt in range(10):
        try:
            return action()
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(0.1)


def _write_json(path: Path, data: dict) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        with tmp.open("w", encoding="utf-8") as file:
            file.write(json.dumps(data, indent=2) + "\n")
            file.flush()
            os.fsync(file.fileno())  # or a power cut could leave an empty file under the real name
        _retry(lambda: os.replace(tmp, path))
    except OSError as exc:
        raise StateError(f"Could not write {path}: {exc}") from exc


def _read_json(path: Path) -> dict:
    try:
        return json.loads(_retry(lambda: path.read_text(encoding="utf-8")))
    except FileNotFoundError:
        raise
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise StateError(f"Could not read {path}: {exc}") from exc


def load_state() -> dict:
    path = state_path()
    try:
        state = _read_json(path)
    except FileNotFoundError:
        return {"version": 1, "devices": {}}
    if not isinstance(state, dict) or not isinstance(state.get("devices"), dict):
        raise StateError(f"Unexpected state file format: {path}")
    state.setdefault("version", 1)
    return state


def save_state(state: dict) -> None:
    _write_json(state_path(), state)


def get_bucket(state: dict, platform: str, device_id: str) -> dict | None:
    bucket = state.get("devices", {}).get(bucket_key(platform, device_id))
    return bucket if isinstance(bucket, dict) else None


def ensure_bucket(state: dict, platform: str, device_id: str, device_info: dict) -> dict:
    key = bucket_key(platform, device_id)
    devices = state.setdefault("devices", {})
    bucket = devices.get(key)
    if not isinstance(bucket, dict):
        bucket = {"platform": platform, "device_id": device_id, "device": device_info, "removed": []}
        devices[key] = bucket
    bucket["device"] = device_info
    bucket.setdefault("removed", [])
    return bucket


def adopt_buckets(platform: str, device_id: str, device_info: dict, is_alias) -> bool:
    """Move records saved under another ID of the same device into ``device_id``.

    ``is_alias(old_id)`` says whether an old ID belongs to this device. Removals are
    merged. A bucket whose undo record (``ads``) would clash with one already kept is
    left where it is, so no backup is ever dropped. Returns True if anything moved.
    """
    try:
        state = load_state()
    except StateError:
        return False  # reading must still work; anything that saves loads the state again and stops there
    devices = state.get("devices", {})
    moved = False
    for key, old in list(devices.items()):
        if not isinstance(old, dict) or old.get("platform") != platform:
            continue
        old_id = old.get("device_id", "")
        if old_id == device_id or not is_alias(old_id):
            continue
        target = get_bucket(state, platform, device_id)
        if old.get("ads") is not None and target is not None and target.get("ads") is not None:
            continue
        target = ensure_bucket(state, platform, device_id, device_info)
        for record in old.get("removed", []):
            if not any(_same_record(record, item) for item in target["removed"]):
                target["removed"].append(record)
        if old.get("ads") is not None:
            target["ads"] = old["ads"]
        del devices[key]
        moved = True
    if moved:
        save_state(state)
    return moved


def _same_record(a: dict, b: dict) -> bool:
    if a.get("package") or b.get("package"):
        return a.get("package") == b.get("package")
    return a.get("kind") == b.get("kind") and a.get("id") == b.get("id")


def record_removed(bucket: dict, record: dict) -> None:
    removed = bucket.setdefault("removed", [])
    removed[:] = [item for item in removed if not _same_record(item, record)]
    removed.append(record)


def record_restored(bucket: dict, match: dict) -> bool:
    """Remove matching records from the bucket. Returns True if anything changed."""
    removed = bucket.get("removed", [])
    before = len(removed)
    removed[:] = [item for item in removed if not all(item.get(key) == value for key, value in match.items())]
    return len(removed) != before


def save_restored(state: dict, bucket: dict | None, match: dict) -> None:
    """Drop a restored app from the recorded removals and save straight away."""
    if bucket is not None and record_restored(bucket, match):
        save_state(state)


def create_backup(
    platform: str,
    device_id: str,
    device_info: dict,
    profile: str,
    planned: list[dict],
) -> dict:
    return {
        "version": 1,
        "platform": platform,
        "device_id": device_id,
        "device": device_info,
        "profile": profile,
        "created_at": utc_now(),
        "planned": planned,
        "removed": [],
        "failed": [],
        "not_attempted": [],
    }


def _safe_filename(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", text).strip("_") or "device"


def save_backup(backup: dict, path: Path | None = None) -> Path:
    if path is None:
        created = backup.get("created_at", utc_now())
        stamp = re.sub(r"[^0-9T]", "", created)[:15] or datetime.now().strftime("%Y%m%dT%H%M%S")
        name = f"backup-{backup['platform']}-{_safe_filename(backup['device_id'])}-{stamp}.json"
        path = backup_dir() / name
        # Callers hold RunLock, but a previous run may have started this same second.
        if path.exists():
            path = path.with_stem(f"{path.stem}-{uuid4().hex}")
    _write_json(Path(path), backup)
    return Path(path)


def load_backup(path: str | Path, *, restore_platform: str | None = None) -> dict:
    try:
        backup = _read_json(Path(path))
    except FileNotFoundError as exc:
        raise StateError(f"Backup file not found: {path}") from exc
    if not isinstance(backup, dict) or "removed" not in backup:
        raise StateError(f"Not a Debloat Kit backup file: {path}")
    # History can salvage individual rows. An explicit restore must validate the entire list first.
    if restore_platform and backup.get("platform") in (None, restore_platform):
        rows = backup["removed"]
        identity = "package" if restore_platform == "android" else "id"
        if not isinstance(rows, list) or any(
            not isinstance(row, dict) or not isinstance(row.get(identity), str) or not row[identity].strip()
            or (restore_platform == "windows" and row.get("kind") not in ("appx", "win32"))
            for row in rows
        ):
            raise StateError("Damaged backup. Check History or choose another backup before restoring.")
    return backup

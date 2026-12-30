"""Journaled current-user Windows advertising preferences."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from .. import state as state_store
from ..errors import DebloatError
from ..engine.lock import RunLock
from .records import record_id
from .system import WinHostError

PREFIX = "Software\\Microsoft\\Windows\\CurrentVersion\\"
NOTE = ("These settings apply to your Windows account only. They hide built-in suggestions and stop ad "
        "personalization, but do not block ads in browsers or other apps. Some changes show after you sign out "
        "or restart File Explorer. Windows may ignore some settings. Use Undo or 'debloat windows ads restore' to restore saved values.")


class AdsError(DebloatError):
    """An ad-settings selection could not be used."""


@dataclass(frozen=True)
class AdSetting:
    id: str
    label: str
    group: str
    key: str
    name: str
    off: int
    min_build: int | None = None  # Windows build numbers, inclusive; None means no limit
    max_build: int | None = None

    @property
    def limited(self) -> bool:
        return self.min_build is not None or self.max_build is not None

    def available(self, build: int | None) -> str | None:
        """None when this setting may be written on this build, otherwise the status to show."""
        if not self.limited:
            return None
        if build is None:
            return "build_unknown"
        if (self.min_build is not None and build < self.min_build) or \
                (self.max_build is not None and build > self.max_build):
            return "not_on_this_windows"
        return None


UNAVAILABLE = ("not_on_this_windows", "build_unknown")
UNAVAILABLE_TEXT = {
    "not_on_this_windows": "Not on this Windows version; left unchanged.",
    "build_unknown": "Could not check this Windows version; left unchanged.",
}


def windows_build(info: dict) -> int | None:
    """'10.0.26100' -> 26100. Anything else means the build is unknown."""
    match = re.fullmatch(r"\d+\.\d+\.(\d+)(?:\.\d+)?", str(info.get("os_version") or ""))
    return int(match.group(1)) if match else None


def _build_limit(value) -> bool:
    return value is None or (isinstance(value, int) and not isinstance(value, bool) and value > 0)


@dataclass
class SettingRow:
    setting: AdSetting
    current: int | None
    status: str
    message: str = ""
    ours: bool = False


def load_settings(path=None) -> list[AdSetting]:
    path = Path(path) if path is not None else Path(__file__).parents[1] / "data" / "windows_ad_settings.json"
    settings = [AdSetting(**item) for item in json.loads(path.read_text(encoding="utf-8"))]
    ids = set()
    for setting in settings:
        if not setting.key.startswith(PREFIX) or setting.id in ids:
            raise ValueError("Ad settings require unique IDs and HKCU CurrentVersion paths.")
        if not (_build_limit(setting.min_build) and _build_limit(setting.max_build)) or (
                setting.min_build is not None and setting.max_build is not None and setting.min_build > setting.max_build):
            raise ValueError(f"Ad setting {setting.id} has an invalid Windows build range.")
        ids.add(setting.id)
    return settings


def rows_json(rows):
    return [dict(asdict(row.setting), current=row.current, status=row.status, message=row.message, ours=row.ours)
            for row in rows]


def _selection(ids, known) -> set | None:
    """None means every setting. Unknown IDs are refused before anything is written."""
    if ids is None:
        return None
    if isinstance(ids, str) or not all(isinstance(item, str) for item in ids):
        raise AdsError("Setting IDs must be a list of names.")
    unknown = sorted(set(ids) - set(known))
    if unknown:
        raise AdsError(f"Unknown ad setting: {', '.join(unknown)}.")
    return set(ids)


def _records(host) -> dict:
    info = host.host_info()
    bucket = state_store.get_bucket(state_store.load_state(), "windows", record_id(info)) or {}
    return {item["id"]: item for item in bucket.get("ads", {}).get("previous", [])}


def _status(item: AdSetting, current, record) -> str:
    """'reverted' means a setting Debloat Kit turned off is back to its saved original value,
    which is what Windows updates do. Any other value counts as an outside change."""
    if current == item.off:
        return "already_off"
    if record is not None and current == record["data"]:
        return "reverted"
    return "will_change"


def plan(host, ids=None) -> list[SettingRow]:
    settings = load_settings()
    selected = _selection(ids, [item.id for item in settings])
    if selected is not None:
        settings = [item for item in settings if item.id in selected]
        if not settings:
            return []
    values = host.read_dwords([(item.key, item.name) for item in settings])
    records = _records(host)
    build = windows_build(host.host_info())
    rows = []
    for item in settings:
        current = values[item.key, item.name]
        missing = item.available(build)
        rows.append(SettingRow(item, current, missing or _status(item, current, records.get(item.id)),
                               UNAVAILABLE_TEXT.get(missing, ""), ours=item.id in records))
    return rows


def _bucket(state, host):
    info = host.host_info()
    return state_store.ensure_bucket(state, "windows", record_id(info), info)


def recorded(host) -> bool:
    info = host.host_info()
    bucket = state_store.get_bucket(state_store.load_state(), "windows", record_id(info)) or {}
    return bool(bucket.get("ads", {}).get("previous"))


def apply(host, ids=None) -> list[SettingRow]:
    """Turn off the selected settings (all when ids is None); unselected ones are 'kept'."""
    with RunLock():
        selected = _selection(ids, [item.id for item in load_settings()])
        record_id(host.host_info())  # move records saved under the PC name before loading
        state = state_store.load_state()
        bucket = _bucket(state, host)
        rows = plan(host)
        previous = bucket.get("ads", {}).get("previous", [])
        records = {item["id"]: item for item in previous}
        for row in rows:
            item = row.setting
            if row.status in UNAVAILABLE:  # checked again here, so a stale page cannot write it
                continue
            existing = records.get(item.id)
            if existing is not None:
                same = (existing["key"], existing["name"], existing["off"]) == (item.key, item.name, item.off)
                if same and row.current == existing["off"]:
                    continue
                if selected is not None and item.id not in selected:
                    if row.status != "reverted":
                        row.status = "kept"
                    continue
                if not same or row.status != "reverted":
                    row.status, row.message = "left", "An outstanding backup exists; restore it before changing this value."
                    continue
                # Windows put the original value back. Turn it off again; the saved original stays for undo.
                try:
                    host.set_dword(item.key, item.name, item.off)
                    if host.read_dwords([(item.key, item.name)])[item.key, item.name] != item.off:
                        raise WinHostError("Windows did not accept the change; backup retained.")
                    row.status = "reapplied"
                    row.message = "Windows had turned this back on. Turned off again."
                except WinHostError as exc:
                    row.status, row.message = "failed", str(exc)
                continue
            if row.status == "already_off":
                continue
            if selected is not None and item.id not in selected:
                row.status = "kept"
                continue
            if "ads" not in bucket:
                bucket["ads"] = {"previous": previous, "applied_at": state_store.utc_now()}
            record = {"id": item.id, "key": item.key, "name": item.name, "data": row.current,
                      "off": item.off, "label": item.label, "group": item.group}
            previous.append(record)
            state_store.save_state(state)
            try:
                host.set_dword(item.key, item.name, item.off)
                if host.read_dwords([(item.key, item.name)])[item.key, item.name] != item.off:
                    raise WinHostError("Windows did not accept the change; backup retained.")
                row.status = "changed"
            except WinHostError as exc:
                row.status, row.message = "failed", str(exc)
        return rows


def restore(host, ids=None) -> list[SettingRow]:
    """Put back the selected recorded settings (all when ids is None)."""
    with RunLock():
        record_id(host.host_info())  # move records saved under the PC name before loading
        state = state_store.load_state()
        bucket = _bucket(state, host)
        previous = bucket.get("ads", {}).get("previous", [])
        selected = _selection(ids, {item.id for item in load_settings()} | {item["id"] for item in previous})
        rows = []
        for record in list(previous):
            if selected is not None and record["id"] not in selected:
                continue
            item = AdSetting(record["id"], record.get("label", record["id"]), record.get("group", "privacy"),
                             record["key"], record["name"], record["off"])
            row = SettingRow(item, None, "failed")
            rows.append(row)
            ref = (item.key, item.name)
            try:
                row.current = host.read_dwords([ref])[ref]
                already = row.current == record["data"] != record["off"]
                if row.current not in (record["data"], record["off"]):
                    row.status, row.message = "left", f"Changed externally to {row.current!r}; backup retained."
                    continue
                if row.current != record["data"]:
                    if record["data"] is None:
                        host.delete_value(*ref)
                    else:
                        host.set_dword(*ref, record["data"])
                if host.read_dwords([ref])[ref] != record["data"]:
                    raise WinHostError("Restore verification failed; backup retained.")
            except WinHostError as exc:
                row.message = str(exc)
                continue
            row.status = "restored"
            if already:
                row.message = "Windows had already put the original value back. Backup cleared."
            else:
                row.message = f"Restored original value {record['data']!r}." if record["data"] is not None else "Restored original absence (value deleted)."
            previous.remove(record)
            if not previous:
                del bucket["ads"]
            state_store.save_state(state)
        return rows

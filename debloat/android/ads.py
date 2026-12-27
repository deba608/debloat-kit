"""Reversible device-wide ad filtering through Android Private DNS."""

from __future__ import annotations

import ipaddress
import re
from dataclasses import asdict, dataclass

from .. import state as state_store
from ..engine.lock import RunLock
from ..errors import DebloatError
from .records import record_id

DEFAULT_SERVER = "dns.adguard-dns.com"
MIN_SDK = 28
NOTE = (
    "Private DNS is device-wide and sends DNS queries to the selected provider. "
    "Note: DNS blocking cannot remove ads that apps serve from their own servers (for example YouTube). "
    "VPNs and apps using their own DNS may bypass it. "
    "An unreachable provider or networks blocking Private DNS can break connectivity. "
    "To recover manually, open Android Settings, search for Private DNS, and choose Automatic or Off. "
    "Use debloat android ads restore to restore the recorded original settings."
)


class AdsError(DebloatError):
    """Private DNS could not safely be changed."""


@dataclass(frozen=True)
class DnsStatus:
    mode: str | None
    server: str | None
    ours: bool
    recorded: bool


def validate_server(server: str) -> str:
    if not isinstance(server, str) or not server or len(server) > 253:
        raise AdsError("Private DNS server must be an ASCII hostname (maximum 253 characters).")
    try:
        ipaddress.ip_address(server)
    except ValueError:
        pass
    else:
        raise AdsError("Private DNS requires a hostname, not an IP address.")
    labels = server.split(".")
    if len(labels) < 2 or any(not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", label) for label in labels):
        raise AdsError("Private DNS server must be an ASCII hostname without URL, port, or shell characters.")
    return server.lower()


def _supported(adb, device):
    if adb.sdk(device.serial) < MIN_SDK:
        raise AdsError("Private DNS requires Android 9 (API 28) or newer.")


def _pair(adb, device):
    return {name: adb.get_setting(device.serial, "global", key) for name, key in (
        ("mode", "private_dns_mode"), ("server", "private_dns_specifier"))}


def status(adb, device) -> DnsStatus:
    _supported(adb, device)
    current = _pair(adb, device)
    bucket = state_store.get_bucket(state_store.load_state(), "android", record_id(device)) or {}
    record = bucket.get("ads")
    ours = bool(record and current == {"mode": "hostname", "server": record["server"]})
    return DnsStatus(**current, ours=ours, recorded=record is not None)


def plan(adb, device, server=DEFAULT_SERVER) -> dict:
    server = validate_server(server)
    current = status(adb, device)
    return {"status": asdict(current), "target": {"mode": "hostname", "server": server}, "note": NOTE}


def _refusal(record, current, target, replace) -> str | None:
    """Why apply must not run, or None. The same rules guard the prompt and the write."""
    if record is not None:
        if record["server"] == target["server"] and current == target:
            return None
        return "An existing DNS backup must be restored first: debloat android ads restore."
    if current["mode"] == "hostname" and current != target and not replace:
        return f"Custom Private DNS {current['server']!r} is active. Use --replace to replace it explicitly."
    return None


def check(adb, device, server=DEFAULT_SERVER, replace=False) -> None:
    """Raise AdsError now if apply would refuse, so nobody is asked to confirm a change that cannot happen."""
    server = validate_server(server)
    _supported(adb, device)
    bucket = state_store.get_bucket(state_store.load_state(), "android", record_id(device)) or {}
    reason = _refusal(bucket.get("ads"), _pair(adb, device), {"mode": "hostname", "server": server}, replace)
    if reason:
        raise AdsError(reason)


def apply(adb, device, server=DEFAULT_SERVER, replace=False) -> str:
    server = validate_server(server)
    if not isinstance(replace, bool):
        raise AdsError("replace must be a boolean.")
    with RunLock():
        _supported(adb, device)
        key = record_id(device)
        state = state_store.load_state()
        bucket = state_store.get_bucket(state, "android", key) or {}
        record = bucket.get("ads")
        current = _pair(adb, device)
        target = {"mode": "hostname", "server": server}
        reason = _refusal(record, current, target, replace)
        if reason:
            raise AdsError(reason)
        if record is not None:
            return "Private DNS is already applied."
        if current == target:
            return "Private DNS already matches; no changes or restore record were made."
        bucket = state_store.ensure_bucket(state, "android", key, device.to_dict())
        bucket["ads"] = {"server": server, "previous": current, "applied_at": state_store.utc_now()}
        state_store.save_state(state)
        adb.put_setting(device.serial, "global", "private_dns_specifier", server)
        adb.put_setting(device.serial, "global", "private_dns_mode", "hostname")
        if _pair(adb, device) != target:
            raise AdsError("Private DNS verification failed; backup retained. Run debloat android ads restore.")
        return f"Private DNS set to {server}. Original settings recorded for restore."


def restore(adb, device) -> str:
    with RunLock():
        key = record_id(device)
        state = state_store.load_state()
        bucket = state_store.get_bucket(state, "android", key) or {}
        record = bucket.get("ads")
        if record is None:
            return "No Private DNS changes recorded for this phone."
        _supported(adb, device)
        current = _pair(adb, device)
        previous = record["previous"]
        target = {"mode": "hostname", "server": record["server"]}
        if any(current[name] not in (previous[name], target[name]) for name in current):
            raise AdsError(f"Private DNS changed externally ({current}); refusing restore. Backup retained.")
        for name, key in (("mode", "private_dns_mode"), ("server", "private_dns_specifier")):
            value = previous[name]
            if current[name] == value:
                continue
            if value is None:
                adb.delete_setting(device.serial, "global", key)
            else:
                adb.put_setting(device.serial, "global", key, value)
        if _pair(adb, device) != previous:
            raise AdsError("Private DNS restore verification failed; backup retained. Retry restore.")
        del bucket["ads"]
        try:
            state_store.save_state(state)
        except Exception:
            bucket["ads"] = record
            raise
        return "Restored the original Private DNS settings."

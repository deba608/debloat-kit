"""Saved records for a phone, whichever way it is connected."""

from __future__ import annotations

from .. import state as state_store
from .adb import Device


def aliases(device: Device) -> tuple[str, ...]:
    """Other IDs this phone's records may have been saved under."""
    return (device.serial,) if device.serial != device.record_id else ()


def is_alias(device: Device, old_id: str) -> bool:
    """True for the phone's current ADB serial and for its Wi-Fi mDNS names
    ('adb-<hardware serial>-<random>._adb-tls-connect._tcp')."""
    if old_id in aliases(device):
        return True
    return _has_hardware(device) and old_id.startswith(f"adb-{device.record_id}-")


def _has_hardware(device: Device) -> bool:
    hardware = device.hardware.strip()
    return bool(hardware) and hardware.lower() != "unknown"


def record_id(device: Device) -> str:
    """The key for this phone's saved records. Records saved under an older
    connection name are moved to it first. Call before loading state to edit it."""
    key = device.record_id
    if _has_hardware(device):
        state_store.adopt_buckets("android", key, device.to_dict(), lambda old_id: is_alias(device, old_id))
    return key

"""Data types shared by the platform backends and the runner."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from ..errors import DebloatError


class SelectionError(DebloatError):
    """The selection is empty, or contains apps that cannot be removed now."""

    def __init__(self, message: str, ids: list[str]):
        super().__init__(message)
        self.ids = ids


@dataclass(frozen=True)
class Target:
    """The PC or phone that a backend works on."""

    platform: str
    device_id: str
    label: str
    info: dict
    aliases: tuple = ()  # older IDs the same device's backups may carry


@dataclass(frozen=True)
class AppItem:
    """One installed catalog app, with everything needed to show and select it."""

    id: str
    kind: str
    name: str
    vendor: str
    category: str
    rating: str
    reason: str
    version: str
    undo: str
    data_warning: str
    selectable: bool
    preselected: bool
    locked_reason: str
    back: bool = False  # Debloat Kit removed it and it is installed again
    removed_at: str = ""  # when, if back and the record has a date


class Backend(Protocol):
    target: Target

    def items(self) -> list[AppItem]:
        """Every installed catalog app."""

    def review(self, ids: list[str]) -> list[AppItem]:
        """Read the inventory again and return exactly these apps, or raise SelectionError."""

    def remove(self, item: AppItem) -> tuple[bool, str]: ...

    def is_present(self, item: AppItem) -> bool | None:
        """Whether the app is still installed. None means it could not be checked."""

    def prepare_restore(self, records: list[dict]) -> list[dict]:
        """Read the inventory once and return the records with display names filled in."""

    def restore(self, record: dict) -> tuple[str, str, str]:
        """Return (status, message, link). Needs prepare_restore first."""

    def installed_ids(self) -> set[str] | None:
        """Lowercase IDs of installed apps. None means the inventory could not be read."""

    def connected(self) -> bool: ...

    def record(self, item: AppItem) -> dict:
        """The item in the shape used by state and backup files."""


def require_selection(ids: list[str], planned: list[str]) -> None:
    """Raise unless every requested app is planned.

    The planners read an empty selection as "no filter", which would select every
    safe app, so callers must check before planning.
    """
    if not ids:
        raise SelectionError("Select at least one app.", [])
    rejected = [app_id for app_id in dict.fromkeys(ids) if app_id not in planned]
    if rejected:
        raise SelectionError(
            "These apps cannot be removed, or are no longer installed: " + ", ".join(rejected), rejected
        )

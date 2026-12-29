"""Saved selections: the apps and ad settings someone chose, in a file they can load elsewhere.

A selection file never applies anything by itself. Loading it only limits what the normal
plan and confirmation offer. It holds IDs only: no device, user or path details.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

from .errors import DebloatError

FORMAT = "debloat-kit-selection"
VERSION = 1
PLATFORMS = ("windows", "android")
MAX_IDS = 2000
MAX_BYTES = 512_000
_ANDROID_PACKAGE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)+$")


class SelectionError(DebloatError):
    """A selection file could not be read or used."""


@dataclass(frozen=True)
class Selection:
    platform: str
    apps: tuple[str, ...] = ()
    ads: tuple[str, ...] = ()


def _ids(raw, field: str, platform: str) -> tuple[str, ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list) or not all(isinstance(item, str) for item in raw):
        raise SelectionError(f"'{field}' must be a list of names.")
    ids = []
    for item in raw:
        value = item.strip()
        if not value or len(value) > 200:
            raise SelectionError(f"'{field}' has an empty or overlong name.")
        if field == "apps" and platform == "android" and not _ANDROID_PACKAGE.fullmatch(value):
            raise SelectionError(f"'{value}' is not an Android package name.")
        ids.append(value)
    ids = list(dict.fromkeys(ids))
    if len(ids) > MAX_IDS:
        raise SelectionError(f"'{field}' lists more than {MAX_IDS} names.")
    return tuple(ids)


def parse(text: str, platform: str) -> Selection:
    """Check a selection file's text for this platform. Unknown catalog IDs are checked by the caller."""
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise SelectionError(f"This is not a Debloat Kit selection file: {exc}") from exc
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise SelectionError("This is not a Debloat Kit selection file.")
    if data.get("version") != VERSION:
        raise SelectionError(f"Unsupported selection file version {data.get('version')!r}; update Debloat Kit.")
    if data.get("platform") != platform:
        raise SelectionError(f"This selection file is for {data.get('platform')!r}, not {platform}.")
    ads = _ids(data.get("ads"), "ads", platform)
    if ads and platform != "windows":
        raise SelectionError("Only Windows selection files can list ad settings.")
    return Selection(platform, _ids(data.get("apps"), "apps", platform), ads)


def dump(platform: str, apps, ads=None) -> str:
    if platform not in PLATFORMS:
        raise SelectionError(f"Unknown platform {platform!r}.")
    data = {"format": FORMAT, "version": VERSION, "platform": platform, "apps": list(dict.fromkeys(apps))}
    if platform == "windows":
        data["ads"] = list(dict.fromkeys(ads or ()))
    return json.dumps(data, indent=2) + "\n"


def read(path, platform: str) -> Selection:
    path = Path(path)
    try:
        if path.stat().st_size > MAX_BYTES:
            raise SelectionError(f"{path.name} is too large to be a selection file.")
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise SelectionError(f"Could not read {path}: {exc}") from exc
    return parse(text, platform)


def write(path, platform: str, apps, ads=None) -> None:
    """Write through a temporary file so a failed save never leaves half a file."""
    path = Path(path)
    temp = path.with_name(path.name + ".tmp")
    try:
        temp.write_text(dump(platform, apps, ads), encoding="utf-8")
        os.replace(temp, path)
    except OSError as exc:
        temp.unlink(missing_ok=True)
        raise SelectionError(f"Could not save {path}: {exc}") from exc

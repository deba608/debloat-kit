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
    if not isinstance(raw, list) or not all(isinstance(item, str) for item in raw):
        raise SelectionError(f"'{field}' must be a list of names.")
    ids = []
    for item in raw:
        value = item.strip()
        if not value or len(value) > 200 or not value.isprintable():
            raise SelectionError(f"'{field}' has an empty or overlong name.")
        if field == "apps" and platform == "android" and not _ANDROID_PACKAGE.fullmatch(value):
            raise SelectionError(f"'{value}' is not an Android package name.")
        ids.append(value)
    ids = list(dict.fromkeys(ids))
    if len(ids) > MAX_IDS:
        raise SelectionError(f"'{field}' lists more than {MAX_IDS} names.")
    return tuple(ids)


def _unique_fields(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise SelectionError("Duplicate fields in selection file.")
    return result


def parse(text: str, platform: str) -> Selection:
    """Check a selection file's text for this platform. Unknown catalog IDs are checked by the caller."""
    try:
        if len(text.encode("utf-8")) > MAX_BYTES:
            raise SelectionError(f"Selection file exceeds {MAX_BYTES} bytes.")
        # Some Windows editors start UTF-8 files with a byte order mark.
        data = json.loads(text.removeprefix("\ufeff"), object_pairs_hook=_unique_fields)
    except (ValueError, RecursionError) as exc:
        raise SelectionError(f"This is not a Debloat Kit selection file: {exc}") from exc
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise SelectionError("This is not a Debloat Kit selection file.")
    if type(data.get("version")) is not int or data["version"] != VERSION:
        raise SelectionError(f"Unsupported selection file version {data.get('version')!r}; update Debloat Kit.")
    if data.get("platform") != platform:
        raise SelectionError(f"This selection file is for {data.get('platform')!r}, not {platform}.")
    ads = _ids(data.get("ads", []), "ads", platform)
    if ads and platform != "windows":
        raise SelectionError("Only Windows selection files can list ad settings.")
    return Selection(platform, _ids(data.get("apps", []), "apps", platform), ads)


def validate(choices: Selection) -> Selection:
    """Validate both lists before using either. Device-specific eligibility is checked at review."""
    if choices.platform == "android":
        from .android.catalog import load_catalog
        from .android.planner import is_protected
        from .android.policy import KNOWN

        blocked = {entry.package.lower() for entry in load_catalog() if entry.rating in ("never", "unsafe")}
        for name in choices.apps:
            if is_protected(name) or name.lower() in blocked or name.lower() in KNOWN["keep"]:
                raise SelectionError(f"Protected package in the file: {name}. Nothing was loaded.")
        return choices

    from .windows.ads import load_settings
    from .windows.catalog import load_catalog
    from .windows.planner import is_protected

    catalog = {entry.id.lower(): entry for entry in load_catalog()}
    apps = []
    for name in choices.apps:
        entry = catalog.get(name.lower())
        if entry is None:
            raise SelectionError(f"Unknown app in the file: {name}. Nothing was loaded.")
        if is_protected(entry.id) or entry.rating in ("never", "unsafe"):
            raise SelectionError(f"Protected app in the file: {name}. Nothing was loaded.")
        apps.append(entry.id)
    settings = {item.id for item in load_settings()}
    for name in choices.ads:
        if name not in settings:
            raise SelectionError(f"Unknown ad setting in the file: {name}. Nothing was loaded.")
    return Selection("windows", tuple(dict.fromkeys(apps)), choices.ads)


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
        with path.open("rb") as source:
            raw = source.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise SelectionError(f"{path.name} is too large to be a selection file.")
        text = raw.decode("utf-8")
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

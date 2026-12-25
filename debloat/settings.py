"""Optional local preferences, separate from removal records."""

from __future__ import annotations

import json
import os
from pathlib import Path

from . import state


def load() -> dict:
    try:
        data = json.loads((state.home_dir() / "settings.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


def save(data: dict) -> None:
    state._write_json(state.home_dir() / "settings.json", data)


def adb_path(folder: object) -> str | None:
    if not isinstance(folder, str) or not Path(folder).is_absolute():
        return None
    path = Path(folder) / ("adb.exe" if os.name == "nt" else "adb")
    try:
        if path.is_file() and os.access(path, os.X_OK):
            return str(path)
    except (OSError, ValueError):
        pass
    return None

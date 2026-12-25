"""Windows app catalog: Microsoft Store (Appx) apps and classic (Win32) apps."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

from ..catalog import RATINGS
from ..errors import DebloatError


class CatalogError(DebloatError):
    """Raised when the Windows catalog file is missing or invalid."""


APP_KINDS = ("appx", "win32")
STORE_ID_RE = re.compile(r"^[A-Z0-9]{12}$")


@dataclass(frozen=True)
class WindowsApp:
    id: str
    kind: str
    name: str
    vendor: str
    category: str
    rating: str
    reason: str
    match: tuple[str, ...] = ()
    store_id: str | None = None
    data_warning: str = ""

    def matches_display_name(self, display_names) -> bool:
        """For Win32 apps: True if any match token appears in an installed program's DisplayName."""
        if not self.match:
            return False
        names = [str(name).lower() for name in display_names]
        return any(token.lower() in name for token in self.match for name in names)


REQUIRED_FIELDS = ("id", "kind", "name", "vendor", "category", "rating", "reason")


def _catalog_path() -> Path:
    return Path(resources.files("debloat") / "data" / "windows_apps.json")


def load_catalog(path: Path | None = None) -> list[WindowsApp]:
    source = Path(path) if path else _catalog_path()
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise CatalogError(f"Catalog file not found: {source}") from exc
    except (OSError, json.JSONDecodeError) as exc:
        raise CatalogError(f"Could not read catalog {source}: {exc}") from exc

    items = raw.get("apps") if isinstance(raw, dict) else None
    if not isinstance(items, list) or not items:
        raise CatalogError(f"Catalog {source.name} has no 'apps' list.")

    entries: list[WindowsApp] = []
    seen: set[str] = set()
    for index, item in enumerate(items):
        label = f"{source.name} entry #{index + 1}"
        if not isinstance(item, dict):
            raise CatalogError(f"{label} is not an object.")
        missing = [field for field in REQUIRED_FIELDS if field not in item or item[field] in ("", None, [])]
        if missing:
            raise CatalogError(f"{label} is missing: {', '.join(missing)}.")
        app_id = str(item["id"]).strip()
        kind = str(item["kind"])
        if kind not in APP_KINDS:
            raise CatalogError(f"{label} ({app_id}) has unknown kind '{kind}'.")
        if item["rating"] not in RATINGS:
            raise CatalogError(f"{label} ({app_id}) has unknown rating '{item['rating']}'.")
        if app_id.lower() in seen:
            raise CatalogError(f"Duplicate app id in catalog: {app_id}")
        seen.add(app_id.lower())

        match: tuple[str, ...] = ()
        store_id = item.get("store_id") or None
        if kind == "win32":
            raw_match = item.get("match")
            if not isinstance(raw_match, list) or not all(isinstance(token, str) and token.strip() for token in raw_match):
                raise CatalogError(f"{label} ({app_id}) is a Win32 app and needs a non-empty 'match' list.")
            match = tuple(token.strip() for token in raw_match)
        if store_id is not None and not STORE_ID_RE.match(str(store_id)):
            raise CatalogError(f"{label} ({app_id}) has an invalid 'store_id' (expected 12 uppercase letters/digits).")

        entries.append(
            WindowsApp(
                id=app_id,
                kind=kind,
                name=str(item["name"]),
                vendor=str(item["vendor"]),
                category=str(item["category"]),
                rating=str(item["rating"]),
                reason=str(item["reason"]),
                match=match,
                store_id=str(store_id) if store_id else None,
                data_warning=str(item.get("data_warning") or ""),
            )
        )
    return entries


def by_id(entries: list[WindowsApp]) -> dict[str, WindowsApp]:
    return {entry.id: entry for entry in entries}

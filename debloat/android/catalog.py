"""Android package catalog."""

from __future__ import annotations

import json
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

from ..catalog import RATINGS
from ..errors import DebloatError


class CatalogError(DebloatError):
    """Raised when the Android catalog file is missing or invalid."""


@dataclass(frozen=True)
class AndroidPackage:
    package: str
    name: str
    vendor: str
    category: str
    rating: str
    oems: tuple[str, ...]
    reason: str

    def applies_to(self, oem: str) -> bool:
        oem = (oem or "").strip().lower()
        return "any" in self.oems or (bool(oem) and oem in self.oems)


REQUIRED_FIELDS = ("package", "name", "vendor", "category", "rating", "oems", "reason")


def _catalog_path() -> Path:
    return Path(resources.files("debloat") / "data" / "android_packages.json")


def load_catalog(path: Path | None = None) -> list[AndroidPackage]:
    source = Path(path) if path else _catalog_path()
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise CatalogError(f"Catalog file not found: {source}") from exc
    except (OSError, json.JSONDecodeError) as exc:
        raise CatalogError(f"Could not read catalog {source}: {exc}") from exc

    items = raw.get("packages") if isinstance(raw, dict) else None
    if not isinstance(items, list) or not items:
        raise CatalogError(f"Catalog {source.name} has no 'packages' list.")

    entries: list[AndroidPackage] = []
    seen: set[str] = set()
    for index, item in enumerate(items):
        label = f"{source.name} entry #{index + 1}"
        if not isinstance(item, dict):
            raise CatalogError(f"{label} is not an object.")
        missing = [field for field in REQUIRED_FIELDS if field not in item or item[field] in ("", None, [])]
        if missing:
            raise CatalogError(f"{label} is missing: {', '.join(missing)}.")
        if item["rating"] not in RATINGS:
            raise CatalogError(f"{label} has unknown rating '{item['rating']}'.")
        oems = item["oems"]
        if not isinstance(oems, list) or not all(isinstance(oem, str) and oem.strip() for oem in oems):
            raise CatalogError(f"{label} must have a non-empty 'oems' list of strings.")
        package = str(item["package"]).strip()
        if package in seen:
            raise CatalogError(f"Duplicate package in catalog: {package}")
        seen.add(package)
        entries.append(
            AndroidPackage(
                package=package,
                name=str(item["name"]),
                vendor=str(item["vendor"]),
                category=str(item["category"]),
                rating=str(item["rating"]),
                oems=tuple(oem.strip().lower() for oem in oems),
                reason=str(item["reason"]),
            )
        )
    return entries


def by_package(entries: list[AndroidPackage]) -> dict[str, AndroidPackage]:
    return {entry.package: entry for entry in entries}

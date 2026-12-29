"""Decide which Windows apps are safe to remove (pure logic, no system access)."""

from __future__ import annotations

from dataclasses import dataclass

from .. import undo
from ..catalog import PROFILES
from .catalog import WindowsApp

# Hard safety net. These are never removed even if a catalog entry or --only asks for it.
PROTECTED_EXACT = {
    "microsoft.windowsstore",
    "microsoft.desktopappinstaller",
    "microsoft.storepurchaseapp",
    "microsoft.windows.sechealthui",
    "microsoft.windows.search",
    "microsoft.windows.shellexperiencehost",
    "microsoft.windows.startmenuexperiencehost",
    "microsoft.windows.cortana",
    "microsoft.aad.brokerplugin",
    "microsoft.accountscontrol",
    "microsoft.lockapp",
    "microsoft.microsoftedge.stable",
    "microsoft.windows.secureassessmentbrowser",
    "microsoft.ecapp",
    "microsoft.creddialoghost",
    "microsoft.windowsappruntime",
}

PROTECTED_PREFIXES = (
    "microsoft.vclibs.",
    "microsoft.ui.xaml.",
    "microsoft.net.native.",
    "microsoft.windowsappruntime.",
    "microsoft.microsoftedge",
)


def is_protected(app_id: str) -> bool:
    lowered = app_id.strip().lower()
    if lowered in PROTECTED_EXACT:
        return True
    return any(lowered.startswith(prefix) for prefix in PROTECTED_PREFIXES)


@dataclass
class Candidate:
    entry: WindowsApp
    planned: bool
    skip_reason: str = ""


def undo_status(entry: WindowsApp, *, winget_available: bool = True) -> str:
    """Classic apps restore through winget; Store apps need a recorded Store ID."""
    if winget_available and (entry.kind == "win32" or entry.store_id):
        return undo.AUTOMATIC
    return undo.MANUAL


def match_win32_app(entry: WindowsApp, win32_apps) -> object | None:
    """Return the first installed Win32App whose DisplayName matches a catalog token."""
    for app in win32_apps:
        if entry.matches_display_name([app.display_name]):
            return app
    return None


def find_installed(entries: list[WindowsApp], appx_names, win32_apps) -> dict[str, str]:
    """Map catalog app id -> installed name for every catalog app found on this PC."""
    appx_lookup = {str(name).lower(): str(name) for name in appx_names}
    found: dict[str, str] = {}
    for entry in entries:
        if entry.kind == "appx":
            actual = appx_lookup.get(entry.id.lower())
            if actual:
                found[entry.id] = actual
        else:
            app = match_win32_app(entry, win32_apps)
            if app is not None:
                found[entry.id] = app.display_name
    return found


def build_plan(
    entries: list[WindowsApp],
    installed_ids: set[str],
    profile: str = "safe",
    only: set[str] | None = None,
    exclude: set[str] | None = None,
    categories: set[str] | None = None,
) -> list[Candidate]:
    if profile not in PROFILES:
        raise ValueError(f"Unknown profile: {profile}")
    allowed = PROFILES[profile]
    only_set = set(only) if only is not None else None
    exclude_set = set(exclude or ())

    plan: list[Candidate] = []
    for entry in entries:
        if entry.id not in installed_ids:
            continue
        if is_protected(entry.id):
            plan.append(Candidate(entry, False, "protected core app"))
            continue
        if only_set is not None and entry.id not in only_set:
            plan.append(Candidate(entry, False, "not selected"))
            continue
        if categories and entry.category.lower() not in categories:
            plan.append(Candidate(entry, False, "outside selected categories"))
            continue
        if entry.id in exclude_set:
            plan.append(Candidate(entry, False, "excluded"))
            continue
        if entry.rating not in allowed:
            if entry.rating == "advanced":
                reason = "advanced rating - use --profile advanced"
            else:
                reason = f"{entry.rating} rating - never removed by this tool"
            plan.append(Candidate(entry, False, reason))
            continue
        plan.append(Candidate(entry, True))
    return plan

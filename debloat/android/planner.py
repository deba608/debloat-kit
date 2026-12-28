"""Decide which Android packages are safe to remove (pure logic, no device access)."""

from __future__ import annotations

from dataclasses import dataclass

from .. import undo
from ..catalog import PROFILES
from .catalog import AndroidPackage

ANDROID_PROFILES = {**PROFILES, "minimal": PROFILES["safe"]}

# Hard safety net. These are never removed even if a catalog entry or --only asks for it.
PROTECTED_EXACT = {
    "io.github.deba608.debloatkit",
    "moe.shizuku.privileged.api",
    "com.android.systemui",
    "com.android.settings",
    "com.android.phone",
    "com.android.shell",
    "com.android.packageinstaller",
    "com.google.android.packageinstaller",
    "com.android.runtime",
    "com.android.keychain",
    "com.android.certinstaller",
    "com.android.bluetooth",
    "com.android.server.telecom",
    "com.android.externalstorage",
    "com.android.localtransport",
    "com.google.android.gms",
    "com.android.vending",
    "android",
}

PROTECTED_PREFIXES = (
    "com.android.providers.",
    "com.android.wifi",
    "com.android.networkstack",
    "com.android.internal.",
    "com.android.ons",
    "com.qualcomm.",
    "com.mediatek.",
    "org.codeaurora.",
    "android.",
)


def is_protected(package: str) -> bool:
    pkg = package.strip().lower()
    if pkg in {"android.autoinstalls.config.samsung", "android.autoinstalls.config.motorola.layout"}:
        return False
    if pkg in PROTECTED_EXACT:
        return True
    if "webview" in pkg:
        return True
    return any(pkg.startswith(prefix) for prefix in PROTECTED_PREFIXES)


def undo_status(package: str, system: set[str]) -> str:
    """Only preinstalled packages keep an APK that install-existing can use."""
    return undo.AUTOMATIC if package in system else undo.UNCERTAIN


@dataclass
class Candidate:
    entry: AndroidPackage
    planned: bool
    skip_reason: str = ""


def build_plan(
    entries: list[AndroidPackage],
    installed: set[str],
    profile: str = "safe",
    oem: str = "",
    only: set[str] | None = None,
    exclude: set[str] | None = None,
    system: set[str] | None = None,
    categories: set[str] | None = None,
) -> list[Candidate]:
    """Return one Candidate per installed catalog package that is relevant to this device.

    Pass the preinstalled packages as ``system`` to skip user-installed apps that
    were not named in ``only``. ``None`` disables that check.
    """
    if profile not in ANDROID_PROFILES:
        raise ValueError(f"Unknown profile: {profile}")
    allowed = ANDROID_PROFILES[profile]
    only_set = set(only) if only else None
    exclude_set = set(exclude or ())

    plan: list[Candidate] = []
    for entry in entries:
        if entry.package not in installed:
            continue
        if oem and not entry.applies_to(oem):
            continue
        if is_protected(entry.package):
            plan.append(Candidate(entry, False, "protected core package"))
            continue
        if only_set is not None and entry.package not in only_set:
            plan.append(Candidate(entry, False, "not selected"))
            continue
        if entry.package in exclude_set:
            plan.append(Candidate(entry, False, "excluded"))
            continue
        if entry.rating not in allowed:
            if entry.rating == "advanced":
                reason = "advanced rating - use --profile advanced"
            else:
                reason = f"{entry.rating} rating - never removed by this tool"
            plan.append(Candidate(entry, False, reason))
            continue
        if profile == "minimal" and entry.category != "ads":
            plan.append(Candidate(entry, False, "outside minimal profile"))
            continue
        if categories and entry.category not in categories:
            plan.append(Candidate(entry, False, "category not selected"))
            continue
        if profile == "minimal" and (system is None or entry.package not in system):
            plan.append(Candidate(entry, False, "minimal requires a preinstalled package"))
            continue
        if system is not None and entry.package not in system and only_set is None:
            plan.append(Candidate(entry, False, "not preinstalled - select it with --only"))
            continue
        plan.append(Candidate(entry, True))
    return plan

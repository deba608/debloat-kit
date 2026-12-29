"""Build follow-up commands to show to the user."""

from __future__ import annotations

import re

_BARE_VALUE = re.compile(r"[A-Za-z0-9._:+-]+")


def _quote(value: str) -> str:
    return value if _BARE_VALUE.fullmatch(value) else f'"{value}"'


def apply_command(platform: str, args) -> str:
    """Return the apply command that repeats every selection option used for a plan."""
    parts = ["debloat", platform, "apply"]
    device = getattr(args, "device", None)
    if device:
        parts += ["--device", "SERIAL" if platform == "android" else _quote(device)]
    if args.profile != "safe":
        parts += ["--profile", args.profile]
    for category in getattr(args, "category", None) or []:
        parts += ["--category", _quote(category)]
    for app_id in args.only or []:
        parts += ["--only", _quote(app_id)]
    for app_id in args.exclude or []:
        parts += ["--exclude", _quote(app_id)]
    if getattr(args, "from_file", None):
        parts += ["--from-file", _quote(args.from_file)]
    return " ".join(parts)

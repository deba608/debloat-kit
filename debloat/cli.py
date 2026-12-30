"""Command line entry point for Debloat Kit."""

from __future__ import annotations

import argparse
import json
import sys

from . import __version__
from .android import commands as android_commands
from .android.planner import ANDROID_PROFILES
from .catalog import PROFILES
from .errors import DebloatError
from .windows import commands as windows_commands


def _add_plan_options(parser: argparse.ArgumentParser, *, android: bool = False) -> None:
    profile_help = "safe (default) only removes safe-rated apps; advanced also allows optional apps"
    if android:
        profile_help = "safe or advanced opens a tiered review. minimal limits it to preinstalled catalog ads"
    parser.add_argument(
        "--category", action="append", type=str.lower, metavar="NAME",
        help="limit selection to catalog categories (repeatable, e.g. media or news)",
    )
    parser.add_argument(
        "--profile",
        choices=sorted(ANDROID_PROFILES if android else PROFILES),
        default="safe",
        help=profile_help,
    )
    parser.add_argument(
        "--only",
        action="append",
        metavar="ID",
        help="limit the plan to specific catalog package/app IDs (repeatable)",
    )
    parser.add_argument(
        "--exclude",
        action="append",
        metavar="ID",
        help="never select these catalog package/app IDs (repeatable)",
    )
    parser.add_argument(
        "--from-file", metavar="FILE",
        help="limit the plan to the apps in a saved selection file (see plan --save)",
    )


def _add_save_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--save", metavar="FILE", help="save the planned choices to a selection file")


def _add_preview_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--dry-run", action="store_true", help="run plan instead, without removing anything")
    parser.add_argument("--json", action="store_true", help="print JSON (requires --dry-run)")


def cmd_completion(args) -> int:
    from .completion import script

    print(script(args.shell))
    return 0


def cmd_ui(args) -> int:
    from .ui import run_ui

    return run_ui(open_browser=not args.no_browser)


def _load_selection(args) -> None:
    """Read --from-file into args.file_apps (apps) or args.only (Windows ad settings).

    An empty or unmatched file must select nothing, so file IDs stay separate from --only
    for apps, and ad settings always become an explicit (possibly empty) list.
    """
    args.file_apps = None
    if not isinstance(getattr(args, "from_file", None), str):
        return
    from . import selection

    loaded = selection.validate(selection.read(args.from_file, args.platform))
    if getattr(args, "command", None) == "ads":
        args.only = list(args.only or []) + list(loaded.ads)
    else:
        args.file_apps = loaded.apps


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="debloat",
        description="Safely remove preinstalled bloatware from Android phones and Windows PCs.",
        epilog=(
            "Start with 'debloat android doctor' or 'debloat windows doctor'. "
            "Nothing is removed until you run 'apply' and confirm."
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    platforms = parser.add_subparsers(dest="platform", required=True, metavar="{android,windows,ui,completion}")

    # ---------------------------------------------------------------- android
    android = platforms.add_parser(
        "android",
        help="debloat an Android phone over ADB (no root)",
        description="Remove preinstalled Android apps safely for user 0. Review data retention and rollback before applying.",
    )
    android_cmds = android.add_subparsers(dest="command", required=True, metavar="COMMAND")

    p = android_cmds.add_parser("doctor", help="check ADB and the connected phone")
    p.set_defaults(func=android_commands.cmd_doctor)

    p = android_cmds.add_parser("pair", help="pair with a phone over Wi-Fi (Android 11+ Wireless debugging)")
    p.add_argument("address", metavar="IP:PORT", nargs="?",
                   help="address from 'Pair device with pairing code' (found automatically if omitted)")
    p.add_argument("code", nargs="?", help="6-digit pairing code (asked for if omitted)")
    p.set_defaults(func=android_commands.cmd_pair)

    p = android_cmds.add_parser("connect", help="connect to a paired phone over Wi-Fi")
    p.add_argument("address", metavar="IP:PORT", nargs="?",
                   help="address under 'IP address & Port' (found automatically if omitted)")
    p.set_defaults(func=android_commands.cmd_connect)

    p = android_cmds.add_parser("scan", help="list installed packages that match the catalog")
    p.add_argument("--device", metavar="SERIAL", help="target device serial (needed when several phones are connected)")
    p.add_argument("--all", action="store_true", help="list every installed package, not only catalog matches")
    p.add_argument("--json", action="store_true", help="print machine-readable JSON")
    p.set_defaults(func=android_commands.cmd_scan)

    p = android_cmds.add_parser("plan", help="preview removals without changing the phone")
    p.add_argument("--device", metavar="SERIAL", help="target device serial")
    _add_plan_options(p, android=True)
    _add_save_option(p)
    p.add_argument("--json", action="store_true", help="print machine-readable JSON")
    p.set_defaults(func=android_commands.cmd_plan)

    p = android_cmds.add_parser("apply", help="remove the planned packages for user 0")
    p.add_argument("--device", metavar="SERIAL", help="target device serial")
    _add_plan_options(p, android=True)
    _add_preview_options(p)
    p.add_argument("--yes", action="store_true", help=argparse.SUPPRESS)
    p.set_defaults(func=android_commands.cmd_apply)

    p = android_cmds.add_parser("restore", help="reinstall packages removed by Debloat Kit")
    p.add_argument("packages", nargs="*", metavar="PACKAGE", help="specific package name(s) to reinstall")
    p.add_argument("--device", metavar="SERIAL", help="target device serial")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--all", action="store_true", help="restore every package recorded as removed for this device")
    group.add_argument("--backup", metavar="FILE", help="restore the packages recorded in a backup file")
    p.add_argument("--list", action="store_true", help="list removals recorded for this device")
    p.set_defaults(func=android_commands.cmd_restore)

    p = android_cmds.add_parser("ads", help="preview, apply, or restore Private DNS ad filtering")
    ads_cmds = p.add_subparsers(dest="ads_command", required=True)
    for name, handler in (("plan", android_commands.cmd_ads_plan),
                          ("apply", android_commands.cmd_ads_apply),
                          ("restore", android_commands.cmd_ads_restore)):
        p = ads_cmds.add_parser(name)
        p.add_argument("--device", metavar="SERIAL", help="target device serial")
        p.add_argument("--json", action="store_true", help="print machine-readable JSON")
        if name in ("plan", "apply"):
            p.add_argument("--server", default=android_commands.ads.DEFAULT_SERVER, help="Private DNS provider hostname")
        if name == "apply":
            p.add_argument("--replace", action="store_true", help="allow replacing existing custom Private DNS")
            p.add_argument("--yes", action="store_true", help="skip the confirmation prompt")
        p.set_defaults(func=handler)

    # ---------------------------------------------------------------- windows
    windows = platforms.add_parser(
        "windows",
        help="debloat this Windows PC (Store and classic apps)",
        description="Remove preinstalled Store (Appx) apps for your user and classic apps via winget.",
    )
    windows_cmds = windows.add_subparsers(dest="command", required=True, metavar="COMMAND")

    p = windows_cmds.add_parser("doctor", help="check PowerShell, winget, and detected catalog apps")
    p.set_defaults(func=windows_commands.cmd_doctor)

    p = windows_cmds.add_parser("scan", help="list installed apps that match the catalog")
    p.add_argument(
        "--all",
        action="store_true",
        help="list every installed Store (Appx) package, not only catalog matches",
    )
    p.add_argument("--json", action="store_true", help="print machine-readable JSON")
    p.set_defaults(func=windows_commands.cmd_scan)

    p = windows_cmds.add_parser("plan", help="preview removals without changing the PC")
    _add_plan_options(p)
    _add_save_option(p)
    p.add_argument("--json", action="store_true", help="print machine-readable JSON")
    p.set_defaults(func=windows_commands.cmd_plan)

    p = windows_cmds.add_parser("apply", help="remove the planned apps")
    _add_plan_options(p)
    _add_preview_options(p)
    p.add_argument("--yes", action="store_true", help="skip the confirmation prompt")
    p.set_defaults(func=windows_commands.cmd_apply)

    p = windows_cmds.add_parser("restore", help="reinstall apps removed by Debloat Kit")
    p.add_argument("apps", nargs="*", metavar="APP_ID", help="specific app ID(s) to reinstall")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--all", action="store_true", help="restore every app recorded as removed for this PC")
    group.add_argument("--backup", metavar="FILE", help="restore the apps recorded in a backup file")
    p.add_argument("--list", action="store_true", help="list removals recorded for this PC")
    p.set_defaults(func=windows_commands.cmd_restore)

    p = windows_cmds.add_parser("ads", help="preview, apply, or restore current-user ad preferences")
    ads_cmds = p.add_subparsers(dest="ads_command", required=True)
    for name, handler in (("plan", windows_commands.cmd_ads_plan),
                          ("apply", windows_commands.cmd_ads_apply),
                          ("restore", windows_commands.cmd_ads_restore)):
        p = ads_cmds.add_parser(name)
        p.add_argument("--json", action="store_true", help="print machine-readable JSON")
        if name == "apply":
            p.add_argument("--yes", action="store_true", help="skip the confirmation prompt")
        p.add_argument("--only", action="append", metavar="ID",
                       help="only this setting ID (repeatable; see ads plan --json)")
        if name == "plan":
            _add_save_option(p)
            p.add_argument("--check", action="store_true",
                           help="exit with code 1 when a setting Debloat Kit turned off is back on")
        if name in ("plan", "apply"):
            p.add_argument("--from-file", metavar="FILE",
                           help="only the ad settings in a saved selection file (see ads plan --save)")
        p.set_defaults(func=handler)

    # --------------------------------------------------------------------- ui
    ui = platforms.add_parser(
        "ui",
        help="open the browser UI for this PC",
        description="Open a local page to choose, remove and restore apps. Only this PC can reach it.",
    )
    ui.add_argument("--no-browser", action="store_true", help="print the address instead of opening a browser")
    ui.set_defaults(func=cmd_ui)

    completion = platforms.add_parser("completion", help="print a shell completion script")
    completion.add_argument("shell", choices=["bash", "powershell"])
    completion.set_defaults(func=cmd_completion)

    return parser


def main(argv: list[str] | None = None) -> int:
    # Keep the console's encoding while allowing review text on legacy Windows pipes.
    for stream in (sys.stdout, sys.stderr):
        if callable(getattr(stream, "reconfigure", None)):
            stream.reconfigure(errors="backslashreplace")
    parser = build_parser()
    args = parser.parse_args(argv)
    if getattr(args, "command", None) == "apply":
        if args.dry_run:
            args.command = "plan"
            args.func = android_commands.cmd_plan if args.platform == "android" else windows_commands.cmd_plan
        elif args.json:
            parser.error("apply --json requires --dry-run")
    try:
        _load_selection(args)
        return args.func(args)
    except DebloatError as exc:
        if getattr(args, "command", None) == "ads" and getattr(args, "json", False):
            print(json.dumps({"ok": False, "error": str(exc)}))
            return 1
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\naborted", file=sys.stderr)
        return 130

"""CLI command handlers for ``debloat android ...``."""

from __future__ import annotations

import json

from .. import __version__
from .. import state as state_store
from .. import undo
from ..catalog import RATING_ORDER
from ..engine import AndroidBackend, Event, RunInterrupted, run_apply, run_restore
from ..errors import DebloatError
from ..hints import apply_command
from .adb import Adb, AdbError, Device
from .catalog import AndroidPackage, by_package, load_catalog
from .planner import Candidate, build_plan, undo_status


class CliError(DebloatError):
    """Invalid command usage."""


def get_adb() -> Adb:
    """Factory kept separate so tests can substitute a fake ADB."""
    return Adb()


def resolve_device(adb: Adb, serial: str | None = None) -> Device:
    devices = adb.devices()
    if not devices:
        raise AdbError(
            "No Android device found. Connect your phone with USB debugging enabled, "
            "then run 'debloat android doctor'."
        )
    if serial:
        matches = [device for device in devices if device.serial == serial]
        if not matches:
            known = ", ".join(f"{device.serial} ({device.state})" for device in devices)
            raise AdbError(f"Device '{serial}' is not connected. Connected devices: {known}")
        device = matches[0]
    else:
        ready = [item for item in devices if item.state == "device"]
        if len(devices) == 1:
            device = devices[0]
        elif len(ready) == 1:
            device = ready[0]
        else:
            listing = ", ".join(f"{item.serial} ({item.state})" for item in devices)
            raise AdbError(f"Multiple devices connected: {listing}. Choose one with --device SERIAL.")
    if device.state == "unauthorized":
        raise AdbError(
            f"Device {device.serial} is unauthorized. Unlock the phone and accept the "
            "'Allow USB debugging?' prompt, then retry."
        )
    if device.state == "offline":
        raise AdbError(f"Device {device.serial} is offline. Replug the USB cable, or run 'adb kill-server' and retry.")
    if device.state != "device":
        raise AdbError(f"Device {device.serial} is not ready (state: {device.state}).")
    return adb.hydrate(device)


def cmd_doctor(args) -> int:
    adb = get_adb()
    print(f"Debloat Kit {__version__} - Android")
    if not adb.available:
        print("[FAIL] ADB not found.")
        print("       Install Android SDK Platform-Tools and add it to PATH, or set the ADB environment variable.")
        return 1
    print(f"[ OK ] ADB: {adb.executable}")
    try:
        print(f"[ OK ] ADB version: {adb.version()}")
        devices = adb.devices()
    except AdbError as exc:
        print(f"[FAIL] {exc}")
        return 1
    if not devices:
        print("[FAIL] No devices connected.")
        print("       Enable Developer options and USB debugging, then reconnect the cable.")
        return 1
    healthy = True
    for device in devices:
        if device.state != "device":
            hint = {
                "unauthorized": "accept the USB debugging prompt on the phone",
                "offline": "replug the cable or run 'adb kill-server'",
            }.get(device.state, "reconnect the device")
            print(f"[FAIL] {device.serial}: {device.state} ({hint})")
            healthy = False
            continue
        try:
            info = adb.hydrate(device)
        except AdbError as exc:
            print(f"[FAIL] {device.serial}: {exc}")
            healthy = False
            continue
        print(f"[ OK ] {info.serial}: {info.label}")
    return 0 if healthy else 1


def cmd_scan(args) -> int:
    adb = get_adb()
    device = resolve_device(adb, args.device)
    installed = adb.installed_packages(device.serial)
    entries = load_catalog()
    catalog = by_package(entries)

    packages = sorted(installed) if args.all else sorted(pkg for pkg in installed if pkg in catalog)
    rows = []
    for package in packages:
        entry = catalog.get(package)
        rows.append(
            {
                "package": package,
                "name": entry.name if entry else "",
                "vendor": entry.vendor if entry else "",
                "category": entry.category if entry else "",
                "rating": entry.rating if entry else "unknown",
                "reason": entry.reason if entry else "",
            }
        )
    rows.sort(key=lambda row: (RATING_ORDER.get(row["rating"], 99), row["package"]))

    if args.json:
        print(
            json.dumps(
                {"platform": "android", "device": device.to_dict(), "count": len(rows), "packages": rows},
                indent=2,
            )
        )
        return 0

    print(f"Device: {device.label} [{device.serial}]")
    if args.all:
        print(f"Installed packages: {len(rows)}")
    else:
        print(f"Installed catalog packages: {len(rows)} (of {len(installed)} packages installed)")
    if not rows:
        if args.all:
            print("No packages are installed for this user.")
        else:
            print("No installed packages match the catalog. Use --all to list every installed package.")
        return 0
    print()
    print(f"{'RATING':<10} {'PACKAGE':<42} NAME")
    for row in rows:
        print(f"{row['rating']:<10} {row['package']:<42} {row['name'] or '-'}")
    print("\nRun 'debloat android plan --profile safe' to preview removals. Nothing has been changed.")
    return 0


def _load_plan_data(adb: Adb, args) -> tuple[Device, list[Candidate], set[str]]:
    entries = load_catalog()
    categories = set(args.category or [])
    available = {entry.category for entry in entries}
    unknown_categories = categories - available
    if unknown_categories:
        raise CliError(f"Unknown --category: {', '.join(sorted(unknown_categories))}. "
                       f"Available categories: {', '.join(sorted(available))}")
    device = resolve_device(adb, args.device)
    installed = adb.installed_packages(device.serial)
    system = adb.system_packages(device.serial)
    catalog = by_package(entries)
    only = list(dict.fromkeys(args.only or []))
    unknown = sorted(pkg for pkg in only if pkg not in catalog)
    if unknown:
        raise CliError(
            "Unknown package(s) in --only: "
            + ", ".join(unknown)
            + ". Only packages from the catalog can be planned or applied."
        )
    candidates = build_plan(
        entries,
        installed,
        profile=args.profile,
        oem=device.oem,
        only=set(only) if only else None,
        exclude=set(args.exclude or []),
        system=system,
        categories=categories,
    )
    return device, candidates, system


def _candidate_dict(candidate: Candidate, system: set[str]) -> dict:
    entry = candidate.entry
    return {
        "package": entry.package,
        "name": entry.name,
        "vendor": entry.vendor,
        "category": entry.category,
        "rating": entry.rating,
        "reason": entry.reason,
        "undo": undo_status(entry.package, system),
        "planned": candidate.planned,
        "skip_reason": candidate.skip_reason or None,
    }


def _print_undo(package: str, system: set[str]) -> None:
    print(f"         Undo: {undo.LABELS[undo_status(package, system)]}")


def _print_plan(planned: list[Candidate], candidates: list[Candidate], system: set[str]) -> None:
    print(f"\nWill remove ({len(planned)}):")
    if not planned:
        print("  (nothing)")
    for candidate in planned:
        entry = candidate.entry
        print(f"  [{entry.rating}] {entry.package} - {entry.name}")
        print(f"         {entry.reason}")
        _print_undo(entry.package, system)

    skipped = [item for item in candidates if not item.planned and item.skip_reason != "not selected"]
    not_selected = sum(1 for item in candidates if not item.planned and item.skip_reason == "not selected")
    print(f"\nWon't remove ({len(skipped) + not_selected}):")
    if not skipped and not not_selected:
        print("  (nothing)")
    for candidate in skipped:
        entry = candidate.entry
        print(f"  [{entry.rating}] {entry.package} - {entry.name}: {candidate.skip_reason}")
    if not_selected:
        print(f"  ({not_selected} package(s) not selected by --only)")


def cmd_plan(args) -> int:
    adb = get_adb()
    device, candidates, system = _load_plan_data(adb, args)
    planned = [item for item in candidates if item.planned]
    skipped = [item for item in candidates if not item.planned]

    if args.json:
        print(
            json.dumps(
                {
                    "platform": "android",
                    "device": device.to_dict(),
                    "profile": args.profile,
                    **({"categories": sorted(set(args.category))} if args.category else {}),
                    "planned": [_candidate_dict(item, system) for item in planned],
                    "skipped": [_candidate_dict(item, system) for item in skipped],
                },
                indent=2,
            )
        )
        return 0

    print(f"Device: {device.label} [{device.serial}]")
    print(f"Profile: {args.profile}")
    if args.category:
        print("Categories: " + ", ".join(sorted(set(args.category))))
    _print_plan(planned, candidates, system)
    print(f"\nPlan: {len(planned)} to remove, {len(skipped)} skipped. Nothing has been changed.")
    if planned:
        print(f"Review the list, then run: {apply_command('android', args)}")
    return 0


def cmd_apply(args) -> int:
    adb = get_adb()
    device, candidates, system = _load_plan_data(adb, args)
    planned = [item for item in candidates if item.planned]

    print(f"Device: {device.label} [{device.serial}]")
    print(f"Profile: {args.profile}")
    if args.category:
        print("Categories: " + ", ".join(sorted(set(args.category))))
    if not planned:
        print("Nothing to remove. No installed catalog packages match this profile.")
        return 0

    print(f"\nPlanned removals ({len(planned)}):")
    for candidate in planned:
        entry = candidate.entry
        print(f"  - {entry.package} ({entry.name}, {entry.rating})")
        _print_undo(entry.package, system)
    print("\nThese packages will be uninstalled for user 0 only. The system partition is not touched.")
    print("Restore later with 'debloat android restore --all'.")

    if not args.yes:
        try:
            answer = input("\nType 'apply' to continue: ").strip().lower()
        except EOFError:
            answer = ""
        if answer != "apply":
            print("Aborted. Nothing was changed.")
            return 1

    def show(event: Event) -> None:
        if event.type == "started":
            print()
        elif event.status == "removed":
            print(f"[removed] {event.app_id} ({event.name})")
        elif event.status == "failed":
            print(f"[failed]  {event.app_id}: {event.message}")

    ids = [item.entry.package for item in planned]
    try:
        backend = AndroidBackend(adb, device, profile=args.profile, categories=set(args.category or []))
        result = run_apply(backend, ids, args.profile, show)
    except RunInterrupted as exc:
        stopped = exc.result
        print(f"\nStopped. {len(stopped.not_attempted)} package(s) not attempted. Backup: {stopped.backup_path}")
        raise
    if result.stopped == "disconnected":
        print("\nPhone disconnected. Reconnect it, then run the command again.")

    print(f"\nRemoved {len(result.done)} of {len(planned)} package(s).")
    if result.not_attempted:
        print(f"{len(result.not_attempted)} package(s) not attempted.")
    print(f"Backup: {result.backup_path}")
    if result.failed:
        print(f"{len(result.failed)} removal(s) failed. Review the messages above.")
        return 1
    print("Reboot the phone and test calls, SMS, camera, Wi-Fi, mobile data, Bluetooth, and notifications.")
    return 0


def cmd_restore(args) -> int:
    adb = get_adb()
    device = resolve_device(adb, args.device)
    state = state_store.load_state()
    bucket = state_store.get_bucket(state, "android", device.serial)
    removed = list(bucket.get("removed", [])) if bucket else []

    if args.list:
        if not removed:
            print(f"No removals recorded for {device.serial}.")
            return 0
        print(f"Removals recorded for {device.serial}:")
        for item in removed:
            print(f"  {item['package']} ({item.get('name', '')}, removed {item.get('removed_at', 'unknown')})")
        return 0

    if args.packages:
        if args.all or args.backup:
            raise CliError("Pass package names on their own, or use --all/--backup without package names.")
        targets = list(dict.fromkeys(args.packages))
    elif args.backup:
        backup = state_store.load_backup(args.backup)
        if backup.get("platform") not in (None, "android"):
            raise CliError(f"{args.backup} is a {backup.get('platform')} backup, not an Android backup.")
        targets = [item["package"] for item in backup.get("removed", []) if item.get("package")]
    elif args.all:
        targets = [item["package"] for item in removed]
    else:
        raise CliError("Nothing selected. Use --all, package names, --backup FILE, or --list.")

    if not targets:
        print("Nothing to restore.")
        return 0

    def show(event: Event) -> None:
        if event.type == "started":
            print(f"Device: {device.label} [{device.serial}]")
        elif event.status == "already_installed":
            print(f"[already installed] {event.app_id}")
        elif event.status == "restored":
            print(f"[restored] {event.app_id}")
        elif event.status == "failed":
            print(f"[failed]   {event.app_id}: {event.message}")

    result = run_restore(AndroidBackend(adb, device), [{"package": package} for package in targets], show)
    if result.stopped == "disconnected":
        print("\nPhone disconnected. Reconnect it, then run the command again.")

    restored = sum(1 for row in result.done if row["status"] == "restored")
    print(f"\nRestored {restored} of {len(targets)} package(s).")
    if result.failed:
        print(f"{len(result.failed)} package(s) could not be restored automatically.")
        return 1
    return 0

"""CLI command handlers for ``debloat windows ...``."""

from __future__ import annotations

import json
from urllib.parse import quote_plus

from .. import __version__
from .. import state as state_store
from .. import undo
from ..catalog import RATING_ORDER
from ..errors import DebloatError
from ..hints import apply_command
from .catalog import WindowsApp, by_id, load_catalog
from .planner import Candidate, build_plan, find_installed, match_win32_app, undo_status
from .system import WinHostError, WindowsHost


class CliError(DebloatError):
    """Invalid command usage or unsupported host."""


KIND_LABEL = {"appx": "Store", "win32": "Win32"}


def get_host() -> WindowsHost:
    """Factory kept separate so tests can substitute a fake host."""
    return WindowsHost()


def _host_for_command() -> WindowsHost:
    host = get_host()
    if not getattr(host, "is_windows", False):
        raise CliError(
            "Windows debloat commands only work on Windows. Run 'debloat windows ...' "
            "on the PC you want to clean, or use 'debloat android ...' for a phone."
        )
    return host


def cmd_doctor(args) -> int:
    host = get_host()
    print(f"Debloat Kit {__version__} - Windows")
    if not getattr(host, "is_windows", False):
        print("[FAIL] Windows debloat commands only work on Windows.")
        return 1
    healthy = True
    if host.ps_available:
        try:
            print(f"[ OK ] PowerShell: {host.powershell} (version {host.powershell_version()})")
        except WinHostError as exc:
            print(f"[FAIL] PowerShell: {exc}")
            healthy = False
    else:
        print("[FAIL] Windows PowerShell was not found on this PC.")
        healthy = False
    if host.winget_available:
        try:
            version = host.winget_version()
            print(f"[ OK ] winget: {host.winget} (version {version or 'unknown'})")
        except WinHostError as exc:
            print(f"[WARN] winget: {exc}")
    else:
        print("[WARN] winget was not found. Store apps can still be removed, but classic (Win32) apps cannot be uninstalled or restored automatically.")
    info = host.host_info()
    print(f"[ OK ] Computer: {info.get('machine', 'this PC')} ({info.get('os', 'Windows')})")
    if healthy:
        try:
            entries = load_catalog()
            appx = host.installed_appx()
            win32 = host.installed_win32() if any(entry.kind == "win32" for entry in entries) else []
            matched = find_installed(entries, appx.keys(), win32)
            print(f"[ OK ] Catalog apps detected on this PC: {len(matched)}")
            print("       Run 'debloat windows scan' to list them, then 'debloat windows plan --profile safe'.")
        except DebloatError as exc:
            print(f"[WARN] Could not inventory installed apps: {exc}")
    return 0 if healthy else 1


def _scan_row(entry: WindowsApp | None, kind: str, actual_id: str, version: str) -> dict:
    return {
        "kind": kind,
        "id": entry.id if entry else actual_id,
        "name": entry.name if entry else "",
        "vendor": entry.vendor if entry else "",
        "category": entry.category if entry else "",
        "rating": entry.rating if entry else "unknown",
        "reason": entry.reason if entry else "",
        "version": version or "",
    }


def cmd_scan(args) -> int:
    host = _host_for_command()
    entries = load_catalog()
    catalog_ci = {entry.id.lower(): entry for entry in entries}
    info = host.host_info()
    appx = host.installed_appx()
    win32 = host.installed_win32() if any(entry.kind == "win32" for entry in entries) else []

    rows: list[dict] = []
    if args.all:
        for name in sorted(appx, key=str.lower):
            rows.append(_scan_row(catalog_ci.get(name.lower()), "appx", name, appx[name].version))
        for entry in entries:
            if entry.kind != "win32":
                continue
            app = match_win32_app(entry, win32)
            if app is not None:
                rows.append(_scan_row(entry, "win32", entry.id, getattr(app, "version", "")))
    else:
        installed = find_installed(entries, appx.keys(), win32)
        for app_id, actual_name in installed.items():
            entry = catalog_ci.get(app_id.lower())
            if entry is None:
                continue
            if entry.kind == "appx":
                version = appx[actual_name].version if actual_name in appx else ""
                rows.append(_scan_row(entry, "appx", entry.id, version))
            else:
                app = match_win32_app(entry, win32)
                rows.append(_scan_row(entry, "win32", entry.id, getattr(app, "version", "")))

    rows.sort(key=lambda row: (RATING_ORDER.get(row["rating"], 99), row["kind"], row["id"].lower()))

    if args.json:
        print(
            json.dumps(
                {"platform": "windows", "device": info, "count": len(rows), "apps": rows},
                indent=2,
            )
        )
        return 0

    print(f"Computer: {info.get('machine', 'this PC')} ({info.get('os', 'Windows')})")
    if args.all:
        print(f"Installed Store packages: {len(appx)}; catalog classic apps found: {len(rows) - len(appx)}")
    else:
        print(f"Catalog matches installed: {len(rows)} ({len(appx)} Store packages, {len(win32)} classic programs scanned)")
    if not rows:
        print("No installed apps match the catalog. Use --all to list every installed Store package.")
        return 0
    print()
    print(f"{'KIND':<6} {'RATING':<10} {'ID':<44} NAME")
    for row in rows:
        print(f"{row['kind']:<6} {row['rating']:<10} {row['id']:<44} {row['name'] or '-'}")
    print("\nRun 'debloat windows plan --profile safe' to preview removals. Nothing has been changed.")
    return 0


def _load_plan_data(host: WindowsHost, args) -> tuple[list[WindowsApp], dict[str, WindowsApp], list[Candidate]]:
    entries = load_catalog()
    catalog_ci = {entry.id.lower(): entry for entry in entries}

    only: list[str] = []
    unknown: list[str] = []
    for raw in dict.fromkeys(args.only or []):
        entry = catalog_ci.get(raw.lower())
        if entry is None:
            unknown.append(raw)
        else:
            only.append(entry.id)
    if unknown:
        raise CliError(
            "Unknown app id(s) in --only: "
            + ", ".join(unknown)
            + ". Only apps from the catalog can be planned or applied."
        )

    exclude = []
    for raw in dict.fromkeys(args.exclude or []):
        entry = catalog_ci.get(raw.lower())
        exclude.append(entry.id if entry else raw)

    appx = host.installed_appx()
    win32 = host.installed_win32() if any(entry.kind == "win32" for entry in entries) else []
    installed = find_installed(entries, appx.keys(), win32)
    candidates = build_plan(
        entries,
        set(installed),
        profile=args.profile,
        only=set(only) if only else None,
        exclude=set(exclude),
    )
    return entries, catalog_ci, candidates


def _candidate_dict(candidate: Candidate) -> dict:
    entry = candidate.entry
    return {
        "kind": entry.kind,
        "id": entry.id,
        "name": entry.name,
        "vendor": entry.vendor,
        "category": entry.category,
        "rating": entry.rating,
        "reason": entry.reason,
        "store_id": entry.store_id,
        "undo": undo_status(entry),
        "data_warning": entry.data_warning or None,
        "planned": candidate.planned,
        "skip_reason": candidate.skip_reason or None,
    }


def _print_undo(entry: WindowsApp) -> None:
    print(f"         Undo: {undo.LABELS[undo_status(entry)]}")
    if entry.data_warning:
        print(f"         Warning: {entry.data_warning}")


def _print_plan(planned: list[Candidate], candidates: list[Candidate]) -> None:
    print(f"\nWill remove ({len(planned)}):")
    if not planned:
        print("  (nothing)")
    for candidate in planned:
        entry = candidate.entry
        print(f"  [{entry.rating}] {entry.id} [{KIND_LABEL.get(entry.kind, entry.kind)}] - {entry.name}")
        print(f"         {entry.reason}")
        _print_undo(entry)

    skipped = [item for item in candidates if not item.planned and item.skip_reason != "not selected"]
    not_selected = sum(1 for item in candidates if not item.planned and item.skip_reason == "not selected")
    print(f"\nWon't remove ({len(skipped) + not_selected}):")
    if not skipped and not not_selected:
        print("  (nothing)")
    for candidate in skipped:
        entry = candidate.entry
        print(
            f"  [{entry.rating}] {entry.id} [{KIND_LABEL.get(entry.kind, entry.kind)}] - "
            f"{entry.name}: {candidate.skip_reason}"
        )
    if not_selected:
        print(f"  ({not_selected} app(s) not selected by --only)")


def cmd_plan(args) -> int:
    host = _host_for_command()
    info = host.host_info()
    _entries, _catalog, candidates = _load_plan_data(host, args)
    planned = [candidate for candidate in candidates if candidate.planned]
    skipped = [candidate for candidate in candidates if not candidate.planned]

    if args.json:
        print(
            json.dumps(
                {
                    "platform": "windows",
                    "device": info,
                    "profile": args.profile,
                    "planned": [_candidate_dict(item) for item in planned],
                    "skipped": [_candidate_dict(item) for item in skipped],
                },
                indent=2,
            )
        )
        return 0

    print(f"Computer: {info.get('machine', 'this PC')} ({info.get('os', 'Windows')})")
    print(f"Profile: {args.profile}")
    _print_plan(planned, candidates)
    print(f"\nPlan: {len(planned)} to remove, {len(skipped)} skipped. Nothing has been changed.")
    if planned:
        print(f"Review the list, then run: {apply_command('windows', args)}")
    return 0


def _status_after_error(host: WindowsHost, entry: WindowsApp, error: str) -> tuple[bool, str]:
    """Check whether an app is really gone after its removal was cut short."""
    try:
        if entry.kind == "appx":
            inventory = host.installed_appx()
            present = entry.id.lower() in {name.lower() for name in inventory}
        else:
            inventory = host.installed_win32()
            present = match_win32_app(entry, inventory) is not None
    except WinHostError:
        inventory = None
    if not inventory:
        return False, f"{error}; status unknown"
    if present:
        return False, error
    return True, "Removed"


def _remove(host: WindowsHost, entry: WindowsApp) -> tuple[bool, str, KeyboardInterrupt | None]:
    """Remove an app. After any failure, check whether it is really still there."""
    interrupt = None
    try:
        if entry.kind == "appx":
            ok, message = host.remove_appx(entry.id)
        else:
            ok, message = host.uninstall_win32(entry.id)
    except WinHostError as exc:
        ok, message = False, str(exc)
    except KeyboardInterrupt as exc:
        ok, message, interrupt = False, "interrupted", exc
    if not ok:
        try:
            ok, message = _status_after_error(host, entry, message)
        except KeyboardInterrupt as exc:
            message, interrupt = f"{message}; status unknown", exc
    return ok, message, interrupt


def cmd_apply(args) -> int:
    host = _host_for_command()
    info = host.host_info()
    _entries, _catalog, candidates = _load_plan_data(host, args)
    planned = [candidate for candidate in candidates if candidate.planned]

    print(f"Computer: {info.get('machine', 'this PC')} ({info.get('os', 'Windows')})")
    print(f"Profile: {args.profile}")
    if not planned:
        print("Nothing to remove. No installed catalog apps match this profile.")
        return 0

    print(f"\nPlanned removals ({len(planned)}):")
    for candidate in planned:
        entry = candidate.entry
        print(f"  - {entry.id} ({entry.name}, {KIND_LABEL.get(entry.kind, entry.kind)}, {entry.rating})")
        _print_undo(entry)
    print("\nStore apps are removed for your Windows user only. Classic apps are uninstalled with winget and may show a UAC prompt.")
    print("Restore later with 'debloat windows restore --all'.")

    if not args.yes:
        try:
            answer = input("\nType 'apply' to continue: ").strip().lower()
        except EOFError:
            answer = ""
        if answer != "apply":
            print("Aborted. Nothing was changed.")
            return 1

    device_id = info.get("machine") or "windows-pc"
    planned_records = [
        {"kind": item.entry.kind, "id": item.entry.id, "name": item.entry.name, "rating": item.entry.rating}
        for item in planned
    ]
    state = state_store.load_state()
    backup = state_store.create_backup("windows", device_id, info, args.profile, planned_records)
    backup_path = state_store.save_backup(backup)
    bucket = state_store.ensure_bucket(state, "windows", device_id, info)

    removed = 0
    failures = 0
    print()
    for index, candidate in enumerate(planned):
        entry = candidate.entry
        ok, message, interrupt = _remove(host, entry)
        timestamp = state_store.utc_now()
        if ok:
            removed += 1
            record = {
                "kind": entry.kind,
                "id": entry.id,
                "name": entry.name,
                "rating": entry.rating,
                "removed_at": timestamp,
            }
            backup["removed"].append(record)
            state_store.record_removed(bucket, record)
            print(f"[removed] {entry.id} ({entry.name}, {KIND_LABEL.get(entry.kind, entry.kind)})")
        else:
            failures += 1
            backup["failed"].append(
                {"kind": entry.kind, "id": entry.id, "error": message, "failed_at": timestamp}
            )
            print(f"[failed]  {entry.id}: {message}")
        if interrupt is not None:
            backup["not_attempted"] = planned_records[index + 1:]
        try:
            state_store.save_state(state)
        finally:
            state_store.save_backup(backup, backup_path)
        if interrupt is not None:
            print(f"\nStopped. {len(backup['not_attempted'])} app(s) not attempted. Backup: {backup_path}")
            raise interrupt

    print(f"\nRemoved {removed} of {len(planned)} app(s).")
    print(f"Backup: {backup_path}")
    if failures:
        print(f"{failures} removal(s) failed. Review the messages above.")
        return 1
    print("Restore with 'debloat windows restore --all' if anything breaks or you want an app back.")
    return 0


def cmd_restore(args) -> int:
    host = _host_for_command()
    info = host.host_info()
    device_id = info.get("machine") or "windows-pc"
    entries = load_catalog()
    catalog = by_id(entries)
    catalog_ci = {entry.id.lower(): entry for entry in entries}

    state = state_store.load_state()
    bucket = state_store.get_bucket(state, "windows", device_id)
    removed = list(bucket.get("removed", [])) if bucket else []

    print(f"Computer: {device_id} ({info.get('os', 'Windows')})")
    if args.list:
        if not removed:
            print(f"No removals recorded for {device_id}.")
            return 0
        print(f"Removals recorded for {device_id}:")
        for item in removed:
            label = KIND_LABEL.get(item.get("kind"), str(item.get("kind") or "app"))
            print(
                f"  [{label}] {item.get('id')} ({item.get('name', '')}, "
                f"removed {item.get('removed_at', 'unknown')})"
            )
        return 0

    if args.apps:
        if args.all or args.backup:
            raise CliError("Pass app IDs on their own, or use --all/--backup without app IDs.")
        records = []
        for raw in dict.fromkeys(args.apps):
            entry = catalog_ci.get(raw.lower())
            if entry is None:
                raise CliError(
                    f"Unknown app id '{raw}'. Use an ID from 'debloat windows restore --list' "
                    "or 'debloat windows scan --all'."
                )
            records.append({"kind": entry.kind, "id": entry.id, "name": entry.name})
    elif args.backup:
        backup = state_store.load_backup(args.backup)
        if backup.get("platform") not in (None, "windows"):
            raise CliError(f"{args.backup} is a {backup.get('platform')} backup, not a Windows backup.")
        records = [
            {"kind": item.get("kind"), "id": item.get("id"), "name": item.get("name", "")}
            for item in backup.get("removed", [])
            if item.get("id")
        ]
    elif args.all:
        records = [
            {"kind": item.get("kind"), "id": item.get("id"), "name": item.get("name", "")}
            for item in removed
            if item.get("id")
        ]
    else:
        raise CliError("Nothing selected. Use --all, app IDs, --backup FILE, or --list.")

    if not records:
        print("Nothing to restore.")
        return 0

    appx_now = host.installed_appx()
    appx_now_lower = {name.lower() for name in appx_now}
    win32_now = host.installed_win32() if any(record.get("kind") == "win32" for record in records) else []
    win32_display = [app.display_name for app in win32_now]

    restored = 0
    manual = 0
    failures = 0

    for record in records:
        kind = record.get("kind")
        app_id = record["id"]
        entry = catalog.get(app_id) or catalog_ci.get(str(app_id).lower())
        name = record.get("name") or (entry.name if entry else "") or app_id

        if kind == "appx":
            if str(app_id).lower() in appx_now_lower:
                print(f"[already installed] {app_id}")
                state_store.save_restored(state, bucket, {"kind": "appx", "id": app_id})
                continue
            store_id = entry.store_id if entry else None
            if store_id:
                try:
                    ok, message = host.install_appx(store_id)
                except WinHostError as exc:
                    ok, message = False, str(exc)
            else:
                ok, message = False, "No Microsoft Store product ID is recorded for this app."
            if ok:
                restored += 1
                print(f"[restored] {app_id} ({name})")
                state_store.save_restored(state, bucket, {"kind": "appx", "id": app_id})
            else:
                manual += 1
                link = "https://apps.microsoft.com/search?query=" + quote_plus(name)
                print(f"[manual]   {app_id} ({name}): reinstall it from the Microsoft Store - {link}")
                print(f"           Reason: {message}")
        elif kind == "win32":
            if entry is not None and entry.matches_display_name(win32_display):
                print(f"[already installed] {app_id}")
                state_store.save_restored(state, bucket, {"kind": "win32", "id": app_id})
                continue
            try:
                ok, message = host.install_win32(app_id)
            except WinHostError as exc:
                ok, message = False, str(exc)
            if ok:
                restored += 1
                print(f"[restored] {app_id} ({name})")
                state_store.save_restored(state, bucket, {"kind": "win32", "id": app_id})
            else:
                manual += 1
                print(
                    f"[manual]   {app_id} ({name}): reinstall it from the vendor's website, or run "
                    f"'winget install --id {app_id} --exact --source winget'."
                )
                print(f"           Reason: {message}")
        else:
            failures += 1
            print(f"[failed]   {app_id}: unknown app kind '{kind}'.")

    print(f"\nRestored {restored} of {len(records)} app(s).")
    if manual:
        print(f"{manual} app(s) still need a manual reinstall (see [manual] lines above).")
    if manual or failures:
        return 1
    return 0

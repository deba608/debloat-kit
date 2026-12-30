"""CLI command handlers for ``debloat windows ...``."""

from __future__ import annotations

import json

from .. import __version__
from .. import state as state_store
from .. import selection, undo
from ..catalog import RATING_ORDER
from ..engine import Event, RunInterrupted, WindowsBackend, run_apply, run_restore
from ..engine.history import came_back
from ..errors import DebloatError
from ..hints import apply_command
from .catalog import WindowsApp, load_catalog
from .planner import Candidate, build_plan, find_installed, match_win32_app, undo_status
from .records import record_id
from .system import WinHostError, WindowsHost
from . import ads


class CliError(DebloatError):
    """Invalid command usage or unsupported host."""


KIND_LABEL = {"appx": "Store", "win32": "Win32"}


def _ads_text(rows):
    for row in rows:
        change = f"{row.current!r} -> {row.setting.off}" if row.status in ("will_change", "changed", "already_off", "reverted", "reapplied") else repr(row.current)
        print(f"{row.setting.label}: {change} [{row.status}] {row.message}")
    print(ads.NOTE)


def cmd_ads_plan(args) -> int:
    rows = ads.plan(_host_for_command(), args.only)
    mine = [row.setting.id for row in rows if row.ours]
    reverted = sum(row.status == "reverted" for row in rows)
    if getattr(args, "save", None):
        selection.write(args.save, "windows", [], mine)
    if args.json:
        print(json.dumps({"platform": "windows", "rows": ads.rows_json(rows), "note": ads.NOTE}, indent=2))
    else:
        _ads_text(rows)
        if getattr(args, "save", None):
            print(f"Saved {len(mine)} setting(s) turned off by Debloat Kit to {args.save}.")
        if reverted:
            was = "setting was" if reverted == 1 else "settings were"
            print(f"{reverted} {was} turned back on after Debloat Kit turned them off, often by a Windows update. "
                  "Run 'debloat windows ads apply' to turn them off again.")
        print("Read-only preview. Nothing has been changed.")
    return 1 if args.check and reverted else 0


def _ads_result(rows, json_output):
    ok = all(row.status not in ("left", "failed") for row in rows)
    if json_output:
        print(json.dumps({"ok": ok, "results": ads.rows_json(rows), "note": ads.NOTE}, indent=2))
    else:
        _ads_text(rows)
        if not rows:
            print("No ad settings changes recorded for this PC.")
    return 0 if ok else 1


def cmd_ads_apply(args) -> int:
    if args.json and not args.yes:
        raise CliError("windows ads apply --json requires --yes.")
    host = _host_for_command()
    if not args.yes:
        _ads_text(ads.plan(host, args.only))
        try:
            confirmed = input("Type apply to change these preferences: ").strip() == "apply"
        except EOFError:
            confirmed = False
        if not confirmed:
            print("Aborted. Nothing has been changed.")
            return 1
    return _ads_result(ads.apply(host, args.only), args.json)


def cmd_ads_restore(args) -> int:
    return _ads_result(ads.restore(_host_for_command(), args.only), args.json)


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


def _came_back(host: WindowsHost, ids) -> list[dict]:
    """Installed catalog apps that Debloat Kit removed before, as {id, removed_at}."""
    names = {app_id.lower(): app_id for app_id in ids}
    back = came_back(WindowsBackend(host).target, set(names))
    return [{"id": names[key], "removed_at": back[key]} for key in sorted(back)]


def print_came_back(rows: list[dict]) -> None:
    if not rows:
        return
    count = len(rows)
    print(f"\n{count} app{'s' if count != 1 else ''} came back after Debloat Kit removed "
          f"{'them' if count != 1 else 'it'}:")
    for row in rows:
        when = f" (removed {row['removed_at'][:10]})" if row["removed_at"] else ""
        print(f"  - {row['id']}{when}")
    print("Windows updates and other programs can reinstall apps. Review them before removing them again.")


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

    back = _came_back(host, [row["id"] for row in rows])
    if args.json:
        print(
            json.dumps(
                {"platform": "windows", "device": info, "count": len(rows), "apps": rows, "came_back": back},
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
    print_came_back(back)
    print("\nRun 'debloat windows plan --profile safe' to preview removals. Nothing has been changed.")
    return 0


def _load_plan_data(host: WindowsHost, args) -> tuple[list[WindowsApp], dict[str, WindowsApp], list[Candidate]]:
    entries = load_catalog()
    categories = set(args.category or ())
    invalid = categories - {entry.category.lower() for entry in entries}
    if invalid:
        raise CliError("Unknown --category: " + ", ".join(sorted(invalid)))
    catalog_ci = {entry.id.lower(): entry for entry in entries}

    only: list[str] = []
    unknown: list[str] = []
    file_apps = getattr(args, "file_apps", None)
    for raw in dict.fromkeys([*(args.only or []), *(file_apps or [])]):
        entry = catalog_ci.get(raw.lower())
        if entry is None:
            unknown.append(raw)
        else:
            only.append(entry.id)
    if unknown:
        raise CliError(
            "Unknown app id(s) in --only or --from-file: "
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
        # A loaded file limits the plan even when it lists nothing installed.
        only=set(only) if only or file_apps is not None else None,
        exclude=set(exclude),
        categories=categories,
    )
    return entries, catalog_ci, candidates


def _candidate_dict(candidate: Candidate, host: WindowsHost) -> dict:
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
        "undo": undo_status(entry, winget_available=host.winget_available),
        "data_warning": entry.data_warning or None,
        "planned": candidate.planned,
        "skip_reason": candidate.skip_reason or None,
    }


def _print_undo(entry: WindowsApp, host: WindowsHost) -> None:
    if not host.winget_available and entry.kind == "win32":
        print("         WinGet is missing. Install it before removing or reinstalling this classic app.")
    else:
        print(f"         Undo: {undo.LABELS[undo_status(entry, winget_available=host.winget_available)]}")
    if entry.data_warning:
        print(f"         Warning: {entry.data_warning}")


def _print_plan(host: WindowsHost, planned: list[Candidate], candidates: list[Candidate]) -> None:
    if planned:
        print("Removal can erase local data. Recovery records contain no app data.")
    print(f"\nWill remove ({len(planned)}):")
    if not planned:
        print("  (nothing)")
    for candidate in planned:
        entry = candidate.entry
        print(f"  [{entry.rating}] {entry.id} [{KIND_LABEL.get(entry.kind, entry.kind)}] - {entry.name}")
        print(f"         {entry.reason}")
        _print_undo(entry, host)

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
    back = _came_back(host, [candidate.entry.id for candidate in candidates])

    if args.json:
        if getattr(args, "save", None):
            selection.write(args.save, "windows", [item.entry.id for item in planned])
        print(
            json.dumps(
                {
                    "platform": "windows",
                    "device": info,
                    "profile": args.profile,
                    **({"categories": sorted(set(args.category))} if args.category else {}),
                    "came_back": back,
                    "planned": [_candidate_dict(item, host) for item in planned],
                    "skipped": [_candidate_dict(item, host) for item in skipped],
                },
                indent=2,
            )
        )
        return 0

    print(f"Computer: {info.get('machine', 'this PC')} ({info.get('os', 'Windows')})")
    print(f"Profile: {args.profile}")
    _print_plan(host, planned, candidates)
    print_came_back(back)
    if getattr(args, "save", None):
        selection.write(args.save, "windows", [item.entry.id for item in planned])
        print(f"\nSaved {len(planned)} app(s) to {args.save}. Load them with --from-file.")
    print(f"\nPlan: {len(planned)} to remove, {len(skipped)} skipped. Nothing has been changed.")
    if planned:
        print(f"Review the list, then run: {apply_command('windows', args)}")
    return 0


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
        _print_undo(entry, host)
    print("\nStore apps are removed for your Windows user only. Classic apps are uninstalled with winget and may show a UAC prompt.")
    print("Removal can erase local data. Recovery records contain no app data. Try 'debloat windows restore --all' to reinstall apps.")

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
            kind = planned[event.index].entry.kind
            print(f"[removed] {event.app_id} ({event.name}, {KIND_LABEL.get(kind, kind)})")
        elif event.status == "failed":
            print(f"[failed]  {event.app_id}: {event.message}")

    ids = [item.entry.id for item in planned]
    try:
        result = run_apply(WindowsBackend(host), ids, args.profile, show)
    except RunInterrupted as exc:
        stopped = exc.result
        print(f"\nStopped. {len(stopped.not_attempted)} app(s) not attempted. Backup: {stopped.backup_path}")
        raise

    print(f"\nRemoved {len(result.done)} of {len(planned)} app(s).")
    print(f"Backup: {result.backup_path}")
    if result.failed:
        print(f"{len(result.failed)} removal(s) failed. Review the messages above.")
        return 1
    print("Restore with 'debloat windows restore --all' if anything breaks or you want an app back.")
    return 0


def cmd_restore(args) -> int:
    host = _host_for_command()
    info = host.host_info()
    device_id = record_id(info)
    entries = load_catalog()
    catalog_ci = {entry.id.lower(): entry for entry in entries}

    state = state_store.load_state()
    bucket = state_store.get_bucket(state, "windows", device_id)
    removed = list(bucket.get("removed", [])) if bucket else []

    name = info.get("machine") or "this PC"
    print(f"Computer: {name} ({info.get('os', 'Windows')})")
    if args.list:
        if not removed:
            print(f"No removals recorded for {name}.")
            return 0
        print(f"Removals recorded for {name}:")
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
        backup = state_store.load_backup(args.backup, restore_platform="windows")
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

    def show(event: Event) -> None:
        if event.status == "already_installed":
            print(f"[already installed] {event.app_id}")
        elif event.status == "restored":
            print(f"[restored] {event.app_id} ({event.name})")
        elif event.status == "manual":
            if event.link:
                how = f"reinstall it from the Microsoft Store - {event.link}"
            else:
                how = (
                    "reinstall it from the vendor's website, or run "
                    f"'winget install --id {event.app_id} --exact --source winget'."
                )
            print(f"[manual]   {event.app_id} ({event.name}): {how}")
            print(f"           Reason: {event.message}")
        elif event.status == "failed":
            print(f"[failed]   {event.app_id}: {event.message}")

    result = run_restore(WindowsBackend(host), records, show)
    restored = sum(1 for row in result.done if row["status"] == "restored")
    manual = sum(1 for row in result.failed if row["status"] == "manual")
    print(f"\nRestored {restored} of {len(records)} app(s).")
    if manual:
        print(f"{manual} app(s) still need a manual reinstall (see [manual] lines above).")
    return 1 if result.failed else 0

"""CLI command handlers for ``debloat android ...``."""

from __future__ import annotations

import json
import time

from .. import __version__, selection
from .. import state as state_store
from ..catalog import RATING_ORDER
from ..engine import AndroidBackend, Event, run_restore
from ..engine.history import came_back
from ..errors import DebloatError
from ..hints import apply_command
from .adb import Adb, AdbError, Device
from .catalog import by_package, load_catalog
from .guided import prepare, review_text, session_folder, workflow
from .policy import REMOVE
from .records import aliases, record_id
from . import ads


class CliError(DebloatError):
    """Invalid command usage."""


def _ads_preview(device, preview):
    current = preview["status"]
    print(f"Device: {device.label}")
    print(f"Current Private DNS: mode={current['mode']!r}, server={current['server']!r}")
    print(f"Target Private DNS: hostname / {preview['target']['server']}")
    print(preview["note"])


def cmd_ads_plan(args) -> int:
    adb = get_adb()
    device = resolve_device(adb, args.device)
    preview = ads.plan(adb, device, args.server)
    if args.json:
        print(json.dumps(dict(platform="android", device=device.to_dict(), **preview), indent=2))
    else:
        _ads_preview(device, preview)
        print("Read-only preview. Nothing has been changed.")
    return 0


def cmd_ads_apply(args) -> int:
    if args.json and not args.yes:
        raise CliError("android ads apply --json requires --yes.")
    adb = get_adb()
    device = resolve_device(adb, args.device)
    if not args.yes:
        ads.check(adb, device, args.server, replace=args.replace)
        _ads_preview(device, ads.plan(adb, device, args.server))
        try:
            confirmed = input("Type apply to change Private DNS: ").strip() == "apply"
        except EOFError:
            confirmed = False
        if not confirmed:
            print("Aborted. Nothing has been changed.")
            return 1
    message = ads.apply(adb, device, args.server, replace=args.replace)
    print(json.dumps({"message": message}) if args.json else message)
    return 0


def cmd_ads_restore(args) -> int:
    adb = get_adb()
    device = resolve_device(adb, args.device)
    message = ads.restore(adb, device)
    print(json.dumps({"message": message}) if args.json else message)
    return 0


def get_adb() -> Adb:
    """Factory kept separate so tests can substitute a fake ADB."""
    return Adb()


def resolve_device(adb: Adb, serial: str | None = None) -> Device:
    devices = adb.devices()
    if not devices:
        raise AdbError(
            "No Android device found. Connect your phone with USB debugging enabled, "
            "use a data cable and File transfer mode, then run debloat android doctor."
        )
    if serial:
        matches = [device for device in devices if device.serial == serial]
        if not matches:
            raise AdbError("Selected device is not connected.")
        device = matches[0]
    else:
        if len(devices) == 1:
            device = devices[0]
        else:
            raise AdbError(
                "Multiple devices connected. Choose one with --device SERIAL or disconnect the others."
            )
    if device.state == "unauthorized":
        raise AdbError(
            "Device is unauthorized. Unlock the phone and accept the "
            "'Allow USB debugging?' prompt, then retry."
        )
    if device.state == "offline":
        raise AdbError("Device is offline. Replug the USB cable, or run 'adb kill-server' and retry.")
    if device.state != "device":
        raise AdbError(f"Device is not ready (state: {device.state}).")
    return adb.hydrate(device)


def cmd_doctor(args) -> int:
    adb = get_adb()
    print(f"Debloat Kit {__version__} - Android")
    if not adb.available:
        print("[FAIL] ADB not found.")
        print(
            "       Install Android SDK Platform-Tools and add it to PATH, or set the ADB environment variable."
        )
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
        print("       No cable? Use Wireless debugging: debloat android pair, then debloat android connect.")
        return 1
    healthy = True
    for device in devices:
        if device.state != "device":
            hint = {
                "unauthorized": "accept the USB debugging prompt on the phone",
                "offline": "replug the cable or run 'adb kill-server'",
            }.get(device.state, "reconnect the device")
            print(f"[FAIL] {device.state} ({hint})")
            healthy = False
            continue
        try:
            info = adb.hydrate(device)
        except AdbError as exc:
            print(f"[FAIL] {exc}")
            healthy = False
            continue
        print(f"[ OK ] {info.label}")
    return 0 if healthy else 1


def cmd_pair(args) -> int:
    adb = get_adb()
    address, code = args.address, args.code
    if address and not code and address.strip().isdigit():
        address, code = None, address  # 'pair 123456': find the address on the network
    address = adb.find_address("pair", address)
    print(f"Pairing with {address}")
    try:
        code = code or input("Pairing code shown on the phone: ")
    except EOFError:
        raise CliError("Add the 6-digit pairing code shown on the phone: debloat android pair IP:PORT CODE.") from None
    print(adb.pair(address, code))
    phone = _wait_for_connect(adb, address.rsplit(":", 1)[0])
    if phone:
        print(f"Connecting to {phone}")
        print(adb.connect(phone))
        print("Run 'debloat android doctor' to confirm the phone is ready.")
    else:
        host = address.rsplit(":", 1)[0]
        print(f"Now run: debloat android connect {host}:PORT, with the port under 'IP address & Port' on the phone.")
    return 0


def _wait_for_connect(adb: Adb, host: str, seconds: float = 10) -> str | None:
    """A freshly paired phone can take a few seconds to advertise its connect port."""
    deadline = time.monotonic() + seconds
    while True:
        phone = next((item for item in adb.discover()["connect"] if item.rsplit(":", 1)[0] == host), None)
        if phone or time.monotonic() >= deadline:
            return phone
        time.sleep(1)


def cmd_connect(args) -> int:
    adb = get_adb()
    address = adb.find_address("connect", args.address)
    if not args.address:
        print(f"Found {address}. If that is not your phone, add the address under 'IP address & Port'.")
    print(adb.connect(address))
    print("Run 'debloat android doctor' to confirm the phone is ready.")
    return 0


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

    back = _came_back(adb, device, installed)
    if args.json:
        print(
            json.dumps(
                {"platform": "android", "device": device.to_dict(), "count": len(rows), "packages": rows,
                 "came_back": back},
                indent=2,
            )
        )
        return 0

    print(f"Device: {device.label}")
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
    _print_came_back(back)
    print("\nRun 'debloat android plan --profile safe' to preview removals. Nothing has been changed.")
    return 0


def _came_back(adb, device: Device, installed) -> list[dict]:
    """Packages Debloat Kit removed from this phone that are installed again, as {package, removed_at}."""
    names = {package.lower(): package for package in installed}
    back = came_back(AndroidBackend(adb, device).target, set(names))
    return [{"package": names[key], "removed_at": back[key]} for key in sorted(back)]


def _print_came_back(rows: list[dict]) -> None:
    if not rows:
        return
    count = len(rows)
    print(f"\n{count} app{'s' if count != 1 else ''} came back after Debloat Kit removed "
          f"{'them' if count != 1 else 'it'}:")
    for row in rows:
        when = f" (removed {row['removed_at'][:10]})" if row["removed_at"] else ""
        print(f"  - {row['package']}{when}")
    print("System updates and app stores can reinstall apps. Review them before removing them again.")


def _start(args):
    available = {entry.category for entry in load_catalog()}
    unknown = set(args.category or ()) - available
    if unknown:
        raise CliError("Unknown --category: " + ", ".join(sorted(unknown)))
    adb = get_adb()
    return adb, resolve_device(adb, args.device), session_folder()


def cmd_plan(args) -> int:
    adb, device, folder = _start(args)
    info, data, rows = prepare(adb, device, folder, args)
    back = _came_back(adb, device, info["installed"])
    if getattr(args, "save", None):
        planned = list(dict.fromkeys(r["package"] for r in rows if r["group"] != "Keep" and r["action"] in REMOVE))
        selection.write(args.save, "android", planned)
        if not args.json:
            print(f"Saved {len(planned)} package(s) to {args.save}. Load them with --from-file.")
    if args.json:
        print(
            json.dumps(
                dict(
                    platform="android",
                    device=device.to_dict(),
                    profile=args.profile,
                    categories=sorted(set(args.category or ())),
                    came_back=back,
                    **({"file_skipped": info["file_skipped"]} if "file_skipped" in info else {}),
                    planned=[r for r in rows if r["code"].startswith("A")],
                    skipped=[r for r in rows if not r["code"].startswith("A")],
                ),
                indent=2,
            )
        )
    else:
        print(review_text(info, data, rows, folder))
        _print_came_back(back)
        print("Read-only preview. Nothing has been changed.")
        print("Start a fresh review with " + apply_command("android", args))
    return 0


def cmd_apply(args) -> int:
    if args.yes:
        raise CliError("Android requires fresh approval. Omit --yes and review the selected apps.")
    adb, device, folder = _start(args)
    print(f"Session files in {folder}")
    run = workflow(adb, device, folder, args)
    try:
        step = next(run)
        while True:
            print(step["text"])
            choices = " / ".join(step["choices"]) or "Your selection"
            reply = input(choices + " > ").strip()
            step = run.send(reply)
    except EOFError:
        print("Aborted. No further changes.")
        return 1
    except StopIteration as end:
        print(end.value)
        return int(not str(end.value).startswith("When you are finished"))
    except OSError as exc:
        raise CliError(f"Stopped. Check session files in {folder}. {exc}") from exc
    finally:
        run.close()


def cmd_restore(args) -> int:
    adb = get_adb()
    device = resolve_device(adb, args.device)
    key = record_id(device)
    state = state_store.load_state()
    bucket = state_store.get_bucket(state, "android", key)
    removed = list(bucket.get("removed", [])) if bucket else []

    if args.list:
        if not removed:
            print("No removals recorded for this phone.")
            return 0
        print("Removals recorded for this phone:")
        for item in removed:
            print(
                f"  {item['package']} ({item.get('name', '')}, removed {item.get('removed_at', 'unknown')})"
            )
        return 0

    if args.packages:
        if args.all or args.backup:
            raise CliError("Pass package names on their own, or use --all/--backup without package names.")
        targets = list(dict.fromkeys(args.packages))
    elif args.backup:
        backup = state_store.load_backup(args.backup, restore_platform="android")
        if backup.get("platform") not in (None, "android"):
            raise CliError(f"{args.backup} is a {backup.get('platform')} backup, not an Android backup.")
        if backup.get("device_id") not in (key, *aliases(device)):
            raise CliError("That backup belongs to a different phone. Connect the original device.")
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
            print(f"Device: {device.label}")
        elif event.status == "already_installed":
            print(f"[already installed] {event.app_id}")
        elif event.status == "restored":
            print(f"[restored] {event.app_id}")
        elif event.status == "uncertain":
            print(f"[uncertain] {event.app_id}: {event.message}")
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

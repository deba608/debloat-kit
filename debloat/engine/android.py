"""Android backend for the shared engine."""

from __future__ import annotations

from .. import undo
from ..android import changes
from ..android.actions import Refusal, check_undo, run_shell
from ..android.adb import Adb, AdbError, Device
from ..android.catalog import AndroidPackage, load_catalog
from ..android.planner import build_plan, undo_status
from ..android.records import aliases, record_id
from .history import mark_back
from .model import AppItem, Target, require_selection


class AndroidBackend:
    def __init__(self, adb: Adb, device: Device, *, profile: str = "advanced",
                 categories: set[str] | None = None):
        self.adb = adb
        self.device = device
        self._profile = profile
        self._categories = categories
        self.target = Target("android", record_id(device), device.label, device.to_dict(), aliases(device))
        self._entries = load_catalog()
        self._system: set[str] = set()
        self._installed: set[str] = set()

    def _read_inventory(self) -> set[str]:
        self._system = self.adb.system_packages(self.device.serial)
        return self.adb.installed_packages(self.device.serial)

    def _plan(self, installed: set[str], only: set[str] | None = None):
        return build_plan(self._entries, installed, profile=self._profile, oem=self.device.oem,
                          only=only, categories=self._categories, system=self._system)

    def _item(self, entry: AndroidPackage) -> AppItem:
        candidate = build_plan([entry], {entry.package}, profile="advanced")[0]
        undo_value = undo_status(entry.package, self._system)
        return AppItem(
            id=entry.package,
            kind="android",
            name=entry.name,
            vendor=entry.vendor,
            category=entry.category,
            rating=entry.rating,
            reason=entry.reason,
            version="",
            undo=undo_value,
            data_warning="",
            selectable=candidate.planned,
            preselected=candidate.planned and entry.rating == "safe" and undo_value == undo.AUTOMATIC,
            locked_reason=candidate.skip_reason,
        )

    def _describe(self, entries: list[AndroidPackage]) -> list[AppItem]:
        return [self._item(entry) for entry in entries]

    def items(self) -> list[AppItem]:
        return mark_back(self.target, self._describe([candidate.entry for candidate in self._plan(self._read_inventory())]))

    def review(self, ids: list[str]) -> list[AppItem]:
        require_selection(ids, ids)
        plan = self._plan(self._read_inventory(), only=set(ids))
        planned = [candidate.entry for candidate in plan if candidate.planned]
        require_selection(ids, [entry.package for entry in planned])
        return self._describe(planned)

    def remove(self, item: AppItem) -> tuple[bool, str]:
        try:
            return self.adb.uninstall_user(self.device.serial, item.id)
        except AdbError as exc:
            return False, str(exc)

    def is_present(self, item: AppItem) -> bool | None:
        try:
            installed = self.adb.installed_packages(self.device.serial)
        except AdbError:
            return None
        return item.id in installed if installed else None

    def prepare_restore(self, records: list[dict]) -> list[dict]:
        self._installed = self.adb.installed_packages(self.device.serial)
        names = {entry.package: entry.name for entry in self._entries}
        return [
            {**record, "name": record.get("name") or names.get(record["package"]) or record["package"]}
            for record in records
        ]

    def restore(self, record: dict) -> tuple[str, str, str]:
        if record["package"] in self._installed:
            return "already_installed", "", ""
        try:
            ok, message = self.adb.install_existing(self.device.serial, record["package"])
        except AdbError as exc:
            ok, message = False, str(exc)
        if not ok:
            return "failed", message, ""
        try:
            self._installed = self.adb.installed_packages(self.device.serial)
        except AdbError as exc:
            return "uncertain", f"Could not check user 0 after installation. Reconnect and retry. {exc}", ""
        if record["package"] not in self._installed:
            return "uncertain", "Could not verify installation for user 0. Check the phone and retry.", ""
        return "restored", message, ""

    def open_changes(self, packages: list[str] | None = None) -> list[dict]:
        """Apps with changes that can be undone, each with its records newest first."""
        apps: dict[str, dict] = {}
        for path, index, row in changes.outstanding((self.target.device_id, *self.target.aliases)):
            package = row["package"]
            app = apps.setdefault(package, {"package": package, "name": str(row.get("name") or package), "records": []})
            app["records"].append((path, index, row))
        return [apps[p] for p in (dict.fromkeys(packages) if packages is not None else apps) if p in apps]

    def undo_changes(self, app: dict) -> tuple[str, str]:
        """Reverse every open change to one app, newest first, so it ends in its original state."""
        try:
            hidden = any(row["action"] == "hide" for _, _, row in app["records"])
            if not hidden and app["package"] not in self.adb.installed_packages(self.device.serial):
                return "failed", "This app is not installed. Restore or reinstall it first."
            for path, index, row in app["records"]:
                errors = []
                for command in row["undo"]:
                    try:
                        check_undo(command, run_shell(self.adb, self.device.serial, command))
                    except Refusal as exc:
                        errors.append(str(exc))
                if errors:
                    return "failed", "\n".join(dict.fromkeys(errors))
                changes.mark_undone(path, index)
        except AdbError as exc:
            return "uncertain", f"Check the phone and retry. {exc}"
        return "undone", ""

    def installed_ids(self) -> set[str] | None:
        try:
            installed = self.adb.installed_packages(self.device.serial)
        except AdbError:
            return None
        return {package.lower() for package in installed} or None

    def connected(self) -> bool:
        try:
            return any(d.serial == self.device.serial and d.state == "device" for d in self.adb.devices())
        except AdbError:
            return False

    def record(self, item: AppItem) -> dict:
        return {"package": item.id, "name": item.name, "rating": item.rating}

"""Windows backend for the shared engine."""

from __future__ import annotations

from ..windows.catalog import WindowsApp, load_catalog
from ..windows.planner import build_plan, find_installed, match_win32_app, undo_status
from ..windows.system import WindowsHost, WinHostError
from .model import AppItem, Target, require_selection


class WindowsBackend:
    def __init__(self, host: WindowsHost):
        self.host = host
        info = host.host_info()
        device_id = info.get("machine") or "windows-pc"
        self.target = Target("windows", device_id, info.get("machine") or "This PC", info)
        self._entries = load_catalog()
        self._by_id = {entry.id.lower(): entry for entry in self._entries}
        self._appx: dict = {}
        self._win32: list = []

    def _read_inventory(self) -> set[str]:
        self._appx = self.host.installed_appx()
        self._win32 = self.host.installed_win32()
        return set(find_installed(self._entries, self._appx.keys(), self._win32))

    def _version(self, entry: WindowsApp) -> str:
        if entry.kind == "win32":
            app = match_win32_app(entry, self._win32)
            return app.version if app else ""
        return next((app.version for name, app in self._appx.items() if name.lower() == entry.id.lower()), "")

    def _item(self, entry: WindowsApp) -> AppItem:
        candidate = build_plan([entry], {entry.id}, profile="advanced")[0]
        return AppItem(
            id=entry.id,
            kind=entry.kind,
            name=entry.name,
            vendor=entry.vendor,
            category=entry.category,
            rating=entry.rating,
            reason=entry.reason,
            version=self._version(entry),
            undo=undo_status(entry),
            data_warning=entry.data_warning,
            selectable=candidate.planned,
            preselected=candidate.planned and entry.rating == "safe" and entry.kind == "appx",
            locked_reason=candidate.skip_reason,
        )

    def describe(self, entries: list[WindowsApp]) -> list[AppItem]:
        return [self._item(entry) for entry in entries]

    def items(self) -> list[AppItem]:
        installed = self._read_inventory()
        return self.describe([entry for entry in self._entries if entry.id in installed])

    def review(self, ids: list[str]) -> list[AppItem]:
        require_selection(ids, ids)
        plan = build_plan(self._entries, self._read_inventory(), profile="advanced", only=set(ids))
        planned = [candidate.entry for candidate in plan if candidate.planned]
        require_selection(ids, [entry.id for entry in planned])
        return self.describe(planned)

    def remove(self, item: AppItem) -> tuple[bool, str]:
        try:
            if item.kind == "appx":
                return self.host.remove_appx(item.id)
            return self.host.uninstall_win32(item.id)
        except WinHostError as exc:
            return False, str(exc)

    def is_present(self, item: AppItem) -> bool | None:
        try:
            if item.kind == "appx":
                names = {name.lower() for name in self.host.installed_appx()}
                return item.id.lower() in names if names else None
            apps = self.host.installed_win32()
            return match_win32_app(self._by_id[item.id.lower()], apps) is not None if apps else None
        except WinHostError:
            return None

    def connected(self) -> bool:
        return True

    def record(self, item: AppItem) -> dict:
        return {"kind": item.kind, "id": item.id, "name": item.name, "rating": item.rating}

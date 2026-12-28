"""Narrow UI automation for approved OEM store promotions. Never persist screen contents."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from .adb import AdbError

_VIVO = "com.vivo.appstore"
_OPPO = "com.heytap.market"
_WARNING = "App recommendations provided by V-Appstore will be unavailable"
_REMOVE = "The shortcut will disappear from the Home screen"


class Manual(Exception):
    """The screen could not be identified safely."""


def _one(nodes):
    if len(nodes) != 1:
        raise Manual
    return nodes[0]


def _bounds(node):
    m = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", node.get("bounds", ""))
    if not m or node.get("enabled") == "false":
        raise Manual
    left, top, right, bottom = map(int, m.groups())
    if right <= left or bottom <= top:
        raise Manual
    return left, top, right, bottom


class Screen:
    def __init__(self, xml, packages):
        try:
            root = ET.fromstring(xml)
        except ET.ParseError:
            raise Manual from None
        self.nodes = list(root.iter("node"))
        if root.tag != "hierarchy" or not self.nodes or len(root) != 1:
            raise Manual
        owners = {n.get("package") for n in self.nodes}
        if len(owners) != 1 or not owners <= packages:
            raise Manual
        x, y, self.w, self.h = _bounds(self.nodes[0])
        if x or y:
            raise Manual
        for n in self.nodes:
            if re.search(
                r"sign in|log in|terms of (use|service)|privacy policy|agree and continue",
                n.get("text", ""),
                re.I,
            ):
                raise Manual

    def named(self, label, attr="text"):
        return [n for n in self.nodes if n.get(attr) == label]

    def center(self, node):
        left, top, right, bottom = _bounds(node)
        if right > self.w or bottom > self.h:
            raise Manual
        return f"{(left + right) // 2} {(top + bottom) // 2}"

    def switch(self, label):
        if not self.named("Settings") or any(self.named(t) for t in ("Close", "Cancel", "OK", "Allow")):
            raise Manual
        if not self.named(label):
            return None
        _, top, right, bottom = _bounds(_one(self.named(label)))
        candidates = []
        for n in self.nodes:
            if n.get("checkable") != "true":
                continue
            n_left, n_top, n_right, n_bottom = _bounds(n)
            if right <= n_left and n_right - n_left < self.w / 3 and top <= (n_top + n_bottom) / 2 <= bottom:
                candidates.append(n)
        switch = _one(candidates)
        if switch.get("checked") not in ("true", "false"):
            raise Manual
        return switch


class Store:
    def __init__(self, adb, device, actions, pkg):
        self.adb, self.serial, self.actions = adb, device.serial, actions
        self.pkg = pkg
        self.vivo = pkg == _VIVO
        self.home = {"com.bbk.launcher2", "com.vivo.launcher"} if self.vivo else {"com.android.launcher"}

    def run(self, cmd):
        proc = self.adb.shell(self.serial, cmd, check=False)
        out = "\n".join(
            line
            for line in f"{proc.stdout or ''}\n{proc.stderr or ''}".splitlines()
            if not line.startswith("* daemon ")
        ).strip()
        if proc.returncode or (
            not cmd.startswith("cat ")
            and re.search(r"error|exception|denial|not exported|offline|unauthorized|not found", out, re.I)
        ):
            raise Manual
        return out

    def read(self, home=False):
        if "/sdcard/ui.xml" not in self.run("uiautomator dump /sdcard/ui.xml"):
            raise Manual
        try:
            xml = self.run("cat /sdcard/ui.xml")
        finally:
            self.run("rm /sdcard/ui.xml")
        return Screen(xml, self.home if home else {self.pkg})

    def disable(self, label):
        for attempt in range(5):
            screen = self.read()
            switch = screen.switch(label)
            if switch is not None:
                break
            if attempt == 4:
                raise Manual
            x, h = screen.w // 2, screen.h
            self.run(f"input swipe {x} {7 * h // 10} {x} {h // 4} 400")
        if switch.get("checked") == "false":
            return "Already off"
        self.actions.comment(f"Turn {label} back on in {self.pkg} Settings")
        self.run("input tap " + screen.center(switch))
        screen = self.read()
        if self.vivo and screen.named(_WARNING):
            _one(screen.named("Cancel"))
            self.run("input tap " + screen.center(_one(screen.named("Close"))))
            screen = self.read()
        switch = screen.switch(label)
        if switch is None or switch.get("checked") != "false":
            raise Manual
        return "Success"

    def remove(self, screen, label):
        tile = _one(screen.named(label, "content-desc"))
        xy = screen.center(tile)
        self.actions.comment(
            f"Removed {label}. To recreate, turn on Hot apps and hot games in App Market Settings"
        )
        self.run(f"input swipe {xy} {xy} 1200")
        menu = self.read(True)
        if menu.named(_REMOVE):
            raise Manual
        self.run("input tap " + menu.center(_one(menu.named("Remove"))))
        dialog = self.read(True)
        _one(dialog.named(_REMOVE))
        buttons = dialog.named("Remove")
        if not buttons:
            raise Manual
        self.run("input tap " + dialog.center(buttons[-1]))
        home = self.read(True)
        if home.named(label, "content-desc"):
            raise Manual
        return home

    def tiles(self):
        self.run("input keyevent KEYCODE_HOME")
        remaining = {"Apps", "Games"} if self.vivo else {"AppLong", "GameLong"}
        for page in range(5):
            screen = self.read(True)
            for label in sorted(remaining):
                if not screen.named(label, "content-desc"):
                    continue
                try:
                    if self.vivo:
                        raise Manual
                    screen = self.remove(screen, label)
                except Manual:
                    self.actions.log(label, "A", "remove home tile", "Check manually")
                    raise
                self.actions.log(label, "A", "remove home tile", "Success")
                remaining.remove(label)
            if page < 4 and remaining:
                y, w = screen.h // 2, screen.w
                self.run(f"input swipe {4 * w // 5} {y} {w // 5} {y} 300")
            else:
                break


def screens(adb, device, actions, approved: set[str], tap: bool = True) -> list[str]:
    brand = " ".join(actions.info.get(key, "") for key in ("brand", "manufacturer")).lower()
    if re.search("vivo|iqoo", brand):
        packages = [_VIVO]
        labels = ("Create Apps on the home screen", "Create Games on the home screen")
        path = "V-Appstore > Manage > gear icon"
        activity = _VIVO + "/.activity.SettingsActivity"
    elif re.search("oppo|realme|oneplus", brand):
        packages = [_OPPO, "com.oppo.market"]
        labels = ("Hot apps & hot games",)
        path = "App Market > Settings"
        activity = _OPPO + "/com.oplus.market.setting.ExpSettingActivity"
    else:
        return []
    for pkg in packages:
        if pkg not in approved:
            continue
        if not tap:
            # On the phone, tapping would land on Debloat Kit itself. Say what to switch off instead.
            return [f"{path}. Turn off {' and '.join(labels)}. Remove any sponsored Apps or Games tiles."]
        store = Store(adb, device, actions, pkg)
        try:
            installed = store.run(f"pm list packages --user 0 {pkg}")
            if any(not line.startswith("package:") for line in installed.splitlines()):
                raise AdbError("Could not confirm installed store")
            if "package:" + pkg not in installed.splitlines():
                continue
            if pkg == "com.oppo.market":
                raise Manual
            store.run("am start -n " + activity)
            for label in labels:
                result = store.disable(label)
                actions.log(label, "A", "switch off", result)
        except Manual:
            actions.log(pkg, "A", "switch off", "Check manually")
            return [f"{path}. Turn off {' and '.join(labels)}. Remove any sponsored Apps or Games tiles."]
        try:
            store.tiles()
        except Manual:
            return ["Check each home page. Long-press and remove only sponsored Apps and Games shortcuts."]
        break
    return []

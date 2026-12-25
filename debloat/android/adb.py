"""Thin wrapper around the Android Debug Bridge (adb) command line tool."""

from __future__ import annotations

import re
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, replace

from .. import settings
from ..errors import DebloatError


class AdbError(DebloatError):
    """Raised when ADB is missing or an ADB command fails."""


@dataclass
class Device:
    serial: str
    state: str
    manufacturer: str = ""
    model: str = ""
    android: str = ""

    @property
    def oem(self) -> str:
        return self.manufacturer.strip().lower()

    @property
    def label(self) -> str:
        brand = self.manufacturer.strip()
        if brand:
            brand = brand[0].upper() + brand[1:]
        name = " ".join(part for part in (brand, self.model) if part).strip()
        if self.android:
            name = f"{name} (Android {self.android})".strip()
        return name or "Android device"

    def to_dict(self) -> dict:
        return {
            "manufacturer": self.manufacturer,
            "model": self.model,
            "android": self.android,
            "oem": self.oem,
        }


def parse_devices(output: str) -> list[Device]:
    devices: list[Device] = []
    for raw in output.splitlines():
        line = raw.strip()
        if not line or line.startswith("*") or line.lower().startswith("list of devices"):
            continue
        # Wireless serials can contain spaces; adb separates the state with a tab.
        parts = line.rsplit("\t", 1) if "\t" in line else line.rsplit(None, 1)
        if len(parts) == 2:
            devices.append(Device(serial=parts[0].strip(), state=parts[1].strip()))
    return devices


def parse_package_list(output: str) -> set[str]:
    packages: set[str] = set()
    for raw in output.splitlines():
        line = raw.strip()
        if line.startswith("package:"):
            name = line[len("package:"):].strip()
            if name:
                packages.add(name)
    return packages


def find_adb() -> str | None:
    env = os.environ.get("ADB")
    if env:
        return env
    configured = settings.adb_path(settings.load().get("adb_folder")) or shutil.which("adb")
    if configured:
        return configured
    from pathlib import Path
    home = Path.home()
    folders = [Path("C:/platform-tools"), home / "AppData/Local/Android/Sdk/platform-tools",
               home / "Downloads/platform-tools", home / "Desktop/platform-tools",
               home / "Library/Android/sdk/platform-tools", home / "Android/Sdk/platform-tools"]
    return next((str(f / "adb.exe") for f in folders if os.name == "nt" and (f / "adb.exe").is_file()),
                next((str(f / "adb") for f in folders if os.name != "nt" and (f / "adb").is_file()), None))


def _combined(proc: subprocess.CompletedProcess) -> str:
    return ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()


class Adb:
    """Run adb commands against a connected Android device."""

    def __init__(self, executable: str | None = None, timeout: int = 30):
        self.executable = executable or find_adb()
        self.timeout = timeout

    @property
    def available(self) -> bool:
        if not self.executable:
            return False
        return os.path.isfile(self.executable) or shutil.which(self.executable) is not None

    def run(self, *args: str, check: bool = True, timeout: int | None = None) -> subprocess.CompletedProcess:
        if not self.available:
            raise AdbError(
                "ADB not found. Install Android SDK Platform-Tools, add it to PATH "
                "(or set the ADB environment variable), then retry."
            )
        try:
            proc = subprocess.run(
                [self.executable, *args],
                capture_output=True,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" and getattr(sys, "frozen", False) else 0,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout or self.timeout,
            )
        except OSError as exc:
            raise AdbError(f"Could not run adb at '{self.executable}'.") from exc
        except subprocess.TimeoutExpired as exc:
            raise AdbError("ADB command timed out") from exc
        if check and proc.returncode != 0:
            message = (proc.stderr or proc.stdout or "").strip()
            raise AdbError(message or f"adb {' '.join(args)} failed with exit code {proc.returncode}")
        return proc

    def version(self) -> str:
        lines = [line.strip() for line in self.run("version").stdout.splitlines() if line.strip()]
        return lines[0] if lines else "unknown"

    def devices(self) -> list[Device]:
        return parse_devices(self.run("devices").stdout)

    def shell(self, serial: str, *args: str, check: bool = True) -> subprocess.CompletedProcess:
        return self.run("-s", serial, "shell", " ".join(args), check=check)

    def hydrate(self, device: Device) -> Device:
        def prop(name: str) -> str:
            proc = self.shell(device.serial, "getprop", name, check=False)
            return (proc.stdout or "").strip() if proc.returncode == 0 else ""

        return replace(
            device,
            manufacturer=prop("ro.product.manufacturer") or prop("ro.product.brand"),
            model=prop("ro.product.model"),
            android=prop("ro.build.version.release"),
        )

    def installed_packages(self, serial: str) -> set[str]:
        return parse_package_list(self.shell(serial, "pm", "list", "packages", "--user", "0").stdout)

    def system_packages(self, serial: str) -> set[str]:
        return parse_package_list(self.shell(serial, "pm", "list", "packages", "-s", "--user", "0").stdout)

    def uninstall_user(self, serial: str, package: str) -> tuple[bool, str]:
        if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_.]*", package):
            raise AdbError("Invalid Android package")
        proc = self.shell(serial, "pm", "uninstall", "-k", "--user", "0", package, check=False)
        message = _combined(proc)
        return proc.returncode == 0 and message == "Success", message or "uninstall failed"

    def install_existing(self, serial: str, package: str) -> tuple[bool, str]:
        if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_.]*",package):
            raise AdbError("Invalid Android package")
        proc = self.shell(serial, "cmd", "package", "install-existing", "--user", "0", package, check=False)
        message = _combined(proc)
        ok = proc.returncode == 0 and bool(re.search(r"installed for user:? 0|^Success$", message, re.I))
        return ok and "not installed" not in message.lower(), message or "reinstall failed"

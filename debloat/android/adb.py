"""Thin wrapper around the Android Debug Bridge (adb) command line tool."""

from __future__ import annotations

import os
import re
import shlex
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
    hardware: str = ""  # ro.serialno; the same over USB and Wi-Fi

    @property
    def record_id(self) -> str:
        """Key for saved records. The ADB serial changes with the connection (USB, IP:port,
        mDNS name), so use the hardware serial when the phone reports one."""
        hardware = self.hardware.strip()
        return hardware if hardware and hardware.lower() != "unknown" else self.serial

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
        # With -l the transport state precedes the product and transport metadata.
        match = re.match(
            r"^(.+?)\s+(device|unauthorized|offline|recovery|sideload|bootloader|no permissions)(?:\s+.*)?$",
            line,
        )
        if match:
            devices.append(Device(serial=match[1], state=match[2]))
    return devices


def parse_package_list(output: str) -> set[str]:
    packages: set[str] = set()
    for raw in output.splitlines():
        line = raw.strip()
        if line.startswith("package:"):
            name = line[len("package:") :].strip()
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
    folders = [
        Path("C:/platform-tools"),
        home / "AppData/Local/Android/Sdk/platform-tools",
        home / "Downloads/platform-tools",
        home / "Desktop/platform-tools",
        home / "Library/Android/sdk/platform-tools",
        home / "Android/Sdk/platform-tools",
    ]
    return next(
        (str(f / "adb.exe") for f in folders if os.name == "nt" and (f / "adb.exe").is_file()),
        next((str(f / "adb") for f in folders if os.name != "nt" and (f / "adb").is_file()), None),
    )


def wireless_address(value: str) -> str:
    """Validate an IP:PORT (or [IPv6]:PORT / host:PORT) typed by the user."""
    text = (value or "").strip()
    match = re.fullmatch(r"(\[[0-9a-fA-F:.%\w]+\]|[A-Za-z0-9][A-Za-z0-9.\-]*):(\d{1,5})", text)
    if not match or not 0 < int(match[2]) < 65536:
        raise AdbError("Enter the IP address and port shown on the phone, for example 192.168.1.50:37891.")
    return text


def parse_mdns(output: str) -> dict[str, list[str]]:
    """Read 'adb mdns services': phones on this network that have Wireless debugging on."""
    found: dict[str, list[str]] = {"pair": [], "connect": []}
    for raw in output.splitlines():
        match = re.match(r"^\S+\s+_adb-tls-(pairing|connect)\._tcp\.?\s+(\S+:\d+)\s*$", raw.strip())
        if match:
            kind = "pair" if match[1] == "pairing" else "connect"
            if match[2] not in found[kind]:
                found[kind].append(match[2])
    return found


def is_wireless(serial: str) -> bool:
    return bool(re.search(r":\d+$", serial)) or "._adb-tls-connect." in serial


def _wireless_failure(prefix: str, message: str) -> str:
    detail = message.strip().splitlines()[-1].rstrip(".") if message.strip() else ""
    hint = (
        "Check that the phone and this computer are on the same Wi-Fi network, "
        "Wireless debugging is on, and the IP address and port match the phone."
    )
    return f"{prefix}: {detail}. {hint}" if detail else f"{prefix}. {hint}"


def _combined(proc: subprocess.CompletedProcess) -> str:
    return "\n".join(
        line
        for line in ((proc.stdout or "") + "\n" + (proc.stderr or "")).splitlines()
        if not line.startswith("* daemon ")
    ).strip()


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
                creationflags=subprocess.CREATE_NO_WINDOW
                if os.name == "nt" and getattr(sys, "frozen", False)
                else 0,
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
            if args[0] == "-s":
                message = message.replace(args[1], "[device]")
            raise AdbError(message or f"ADB failed with exit code {proc.returncode}")
        return proc

    def version(self) -> str:
        lines = [line.strip() for line in self.run("version").stdout.splitlines() if line.strip()]
        return lines[0] if lines else "unknown"

    def devices(self) -> list[Device]:
        devices = parse_devices(self.run("devices", "-l").stdout)
        if not any("._adb-tls-connect." in device.serial for device in devices):
            return devices
        # adb reconnects paired phones by their mDNS name ('adb-<hardware serial>-<id>'), so
        # 'connect IP:PORT' can list one phone twice. mDNS may have gone quiet, so ask the phone.
        named = [device.serial for device in devices if "._adb-tls-connect." in device.serial]
        twins = set()
        for device in devices:
            if device.state != "device" or not re.search(r":\d+$", device.serial):
                continue
            proc = self.shell(device.serial, "getprop", "ro.serialno", check=False)
            serial = (proc.stdout or "").strip() if proc.returncode == 0 else ""
            if serial and any(name.startswith(f"adb-{serial}-") for name in named):
                twins.add(device.serial)
        return [device for device in devices if device.serial not in twins]

    def _wireless_run(self, prefix: str, *args: str, timeout: int) -> subprocess.CompletedProcess:
        try:
            return self.run(*args, check=False, timeout=timeout)
        except AdbError as exc:
            if isinstance(exc.__cause__, subprocess.TimeoutExpired):
                raise AdbError(_wireless_failure(prefix, f"no answer from the phone after {timeout} seconds")) from exc
            raise

    def discover(self) -> dict[str, list[str]]:
        """Wireless debugging phones advertised on the network. Never raises: discovery is a convenience."""
        try:
            return parse_mdns(self.run("mdns", "services", check=False, timeout=10).stdout or "")
        except AdbError:
            return {"pair": [], "connect": []}

    def find_address(self, kind: str, address: str | None = None) -> str:
        """Use the typed address, or the only phone found on the network."""
        if address:
            return wireless_address(address)
        found = self.discover()[kind]
        screen = "the Pair device with pairing code popup" if kind == "pair" else "the Wireless debugging screen"
        if len(found) == 1:
            return found[0]
        if not found:
            raise AdbError(
                f"No phone found on this network. Keep {screen} open on the phone, check that both devices "
                "are on the same Wi-Fi with no VPN, or enter the IP address and port it shows."
            )
        raise AdbError(f"Several phones found ({', '.join(found)}). Enter the IP address and port shown on {screen}.")

    def pair(self, address: str, code: str) -> str:
        """Pair with a phone over Wi-Fi (Android 11+ Wireless debugging)."""
        address = wireless_address(address)
        code = code.strip()
        if not re.fullmatch(r"\d{6}", code):
            raise AdbError("Enter the 6-digit pairing code shown on the phone.")
        proc = self._wireless_run("Pairing failed", "pair", address, code, timeout=30)
        message = _combined(proc)
        if proc.returncode != 0 or "successfully paired" not in message.lower():
            raise AdbError(_wireless_failure("Pairing failed", message))
        return message

    def connect(self, address: str) -> str:
        """Connect to a paired phone over Wi-Fi. adb exits 0 even on failure, so read the text."""
        address = wireless_address(address)
        proc = self._wireless_run("Could not connect", "connect", address, timeout=20)
        message = _combined(proc)
        if proc.returncode != 0 or not re.search(r"^(already )?connected to ", message, re.I | re.M):
            raise AdbError(
                _wireless_failure("Could not connect", message)
                + " Not paired yet? Tap Pair device with pairing code on the phone and run debloat android pair CODE."
            )
        return message

    def shell(self, serial: str, *args: str, check: bool = True) -> subprocess.CompletedProcess:
        return self.run("-s", serial, "shell", " ".join(args), check=check)

    def sdk(self, serial: str) -> int:
        proc = self.shell(serial, "getprop ro.build.version.sdk", check=False)
        try:
            return int(proc.stdout.strip()) if proc.returncode == 0 else 0
        except (ValueError, AttributeError):
            return 0

    @staticmethod
    def _validate_setting(namespace: str, key: str) -> None:
        if namespace not in {"global", "secure", "system"} or not re.fullmatch(r"[A-Za-z0-9_.-]+", key):
            raise AdbError("Invalid Android setting namespace or key")

    def get_setting(self, serial: str, namespace: str, key: str) -> str | None:
        self._validate_setting(namespace, key)
        proc = self.shell(serial, " ".join(shlex.quote(x) for x in ("settings", "list", namespace)))
        for line in proc.stdout.splitlines():
            name, separator, value = line.partition("=")
            if separator and name == key:
                return value
        return None

    def put_setting(self, serial: str, namespace: str, key: str, value: str) -> None:
        self._validate_setting(namespace, key)
        self.shell(serial, " ".join(shlex.quote(x) for x in ("settings", "put", namespace, key, value)))

    def delete_setting(self, serial: str, namespace: str, key: str) -> None:
        self._validate_setting(namespace, key)
        self.shell(serial, " ".join(shlex.quote(x) for x in ("settings", "delete", namespace, key)))

    def hydrate(self, device: Device) -> Device:
        def prop(name: str) -> str:
            proc = self.shell(device.serial, "getprop", name, check=False)
            return (proc.stdout or "").strip() if proc.returncode == 0 else ""

        return replace(
            device,
            manufacturer=prop("ro.product.manufacturer") or prop("ro.product.brand"),
            model=prop("ro.product.model"),
            android=prop("ro.build.version.release"),
            hardware=prop("ro.serialno"),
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
        if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_.]*", package):
            raise AdbError("Invalid Android package")
        proc = self.shell(serial, "cmd", "package", "install-existing", "--user", "0", package, check=False)
        message = _combined(proc)
        ok = proc.returncode == 0 and bool(re.search(r"installed for user:? 0|^Success$", message, re.I))
        return ok and "not installed" not in message.lower(), message or "reinstall failed"

"""ADB-compatible transport for commands on the phone running Debloat Kit."""

from __future__ import annotations

import subprocess

from .adb import Adb, AdbError, Device

SERIAL = "local"
_STOPPED = "Shizuku stopped. Start it again and open Debloat Kit."


class LocalAdb(Adb):
    on_phone = True
    def __init__(self, bridge, timeout: int = 30):
        super().__init__("adb", timeout)
        self.bridge = bridge

    @property
    def available(self) -> bool:
        try:
            return bool(self.bridge.ready())
        except Exception:
            return False

    def run(self, *args, check=True, timeout=None):
        if not self.available:
            raise AdbError(_STOPPED)
        if args == ("version",):
            return subprocess.CompletedProcess(args, 0, "Debloat Kit phone bridge", "")
        if args == ("devices",):
            return subprocess.CompletedProcess(args, 0, "List of devices attached\nlocal\tdevice\n", "")
        if args[:3] != ("-s", SERIAL, "shell") or len(args) != 4:
            raise AdbError("Not available on the phone app")
        try:
            result = self.bridge.exec(args[3], int((timeout or self.timeout) * 1000))
            proc = subprocess.CompletedProcess(args, int(result.exitCode), str(result.stdout), str(result.stderr))
        except TimeoutError as exc:
            raise AdbError("Shizuku command timed out") from exc
        except Exception as exc:
            # The shell service reports its own timeout as an exception through Binder.
            if "timed out" in str(exc):
                raise AdbError("Shizuku command timed out") from exc
            raise AdbError(_STOPPED) from exc
        if proc.returncode == 124:
            raise AdbError("Shizuku command timed out")
        if check and proc.returncode:
            raise AdbError((proc.stderr or proc.stdout).strip() or f"Shell command failed with exit code {proc.returncode}")
        return proc

    def devices(self):
        return [Device(SERIAL, "device")] if self.available else []

    def reboot(self):
        try:
            self.shell(SERIAL, "svc power reboot")
        except AdbError as exc:
            # Shutting down ends the Shizuku service before it can answer: that is the restart starting.
            if str(exc) != _STOPPED:
                raise

    def pair(self, address, code):
        raise AdbError("Not available on the phone app")

    def connect(self, address):
        raise AdbError("Not available on the phone app")

    def discover(self):
        raise AdbError("Not available on the phone app")

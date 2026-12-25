"""Windows backend: PowerShell, Appx (Store) packages, classic programs and winget."""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass

from ..errors import DebloatError


class WinHostError(DebloatError):
    """Raised when a Windows command cannot be run or fails."""


APPX_NAME_RE = re.compile(r"^[A-Za-z0-9._-]+$")
WINGET_ID_RE = re.compile(r"^[A-Za-z0-9._+-]+$")
STORE_ID_RE = re.compile(r"^[A-Z0-9]{12}$")
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
PS_PREFIX = (
    "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
    "$OutputEncoding = [Console]::OutputEncoding; "
    "$ProgressPreference = 'SilentlyContinue'; "
)


@dataclass
class AppxPackage:
    name: str
    version: str = ""
    full_name: str = ""


@dataclass
class Win32App:
    display_name: str
    version: str = ""
    publisher: str = ""


def find_powershell() -> str | None:
    return shutil.which("powershell") or shutil.which("pwsh")


def find_winget() -> str | None:
    return shutil.which("winget")


def _exe_exists(path: str | None) -> bool:
    if not path:
        return False
    return os.path.isfile(path) or shutil.which(path) is not None


def _summarize(text: str, limit: int = 320) -> str:
    clean = ANSI_RE.sub("", text or "")
    lines = [line.strip() for line in re.split(r"[\r\n]+", clean) if line.strip()]
    joined = " ".join(lines)
    if len(joined) > limit:
        joined = joined[:limit].rstrip() + "..."
    return joined


def _parse_json(text: str, default):
    cleaned = (text or "").lstrip("\ufeff").strip()
    if not cleaned:
        return default
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise WinHostError(f"Could not parse PowerShell JSON output: {exc}") from exc


def _combined(proc: subprocess.CompletedProcess) -> str:
    return ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()


class WindowsHost:
    """Interact with this Windows PC through PowerShell and winget."""

    def __init__(
        self,
        powershell: str | None = None,
        winget: str | None = None,
        timeout: int = 120,
        shield: bool = False,
    ):
        self.powershell = powershell if powershell is not None else find_powershell()
        self.winget = winget if winget is not None else find_winget()
        self.timeout = timeout
        # With shield, Ctrl+C in our console does not reach the tools we started.
        # The value is CREATE_NEW_PROCESS_GROUP, which subprocess only has on Windows.
        self.creationflags = 0x200 if shield else 0
        if getattr(sys, "frozen", False) and os.name == "nt":
            self.creationflags |= subprocess.CREATE_NO_WINDOW

    @property
    def is_windows(self) -> bool:
        return os.name == "nt"

    @property
    def ps_available(self) -> bool:
        return _exe_exists(self.powershell)

    @property
    def winget_available(self) -> bool:
        return _exe_exists(self.winget)

    def _run(self, cmd: list[str], timeout: int | None = None) -> subprocess.CompletedProcess:
        try:
            return subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout or self.timeout,
                shell=False,
                creationflags=self.creationflags,
            )
        except FileNotFoundError as exc:
            raise WinHostError(f"Executable not found: {cmd[0]}") from exc
        except subprocess.TimeoutExpired as exc:
            raise WinHostError(f"Command timed out after {timeout or self.timeout}s: {cmd[0]}") from exc

    def _run_ps_raw(self, script: str, timeout: int | None = None) -> subprocess.CompletedProcess:
        if not self.is_windows:
            raise WinHostError("Windows commands only work on Windows. Run 'debloat windows ...' on the PC you want to debloat.")
        if not self.ps_available:
            raise WinHostError("Windows PowerShell was not found on this PC.")
        return self._run(
            [
                self.powershell,
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                PS_PREFIX + script,
            ],
            timeout=timeout,
        )

    def run_ps(self, script: str, timeout: int | None = None) -> str:
        proc = self._run_ps_raw(script, timeout=timeout)
        if proc.returncode != 0:
            message = _summarize(_combined(proc)) or f"PowerShell exited with code {proc.returncode}"
            raise WinHostError(message)
        return proc.stdout or ""

    def host_info(self) -> dict:
        return {
            "machine": platform.node(),
            "os": f"Windows {platform.release()}" if self.is_windows else platform.platform(),
            "os_version": platform.version(),
            "user": os.environ.get("USERNAME") or os.environ.get("USER") or "",
        }

    def powershell_version(self) -> str:
        return self.run_ps("$PSVersionTable.PSVersion.ToString()", timeout=60).strip() or "unknown"

    def winget_version(self) -> str:
        if not self.winget_available:
            return ""
        proc = self._run([self.winget, "--version"], timeout=30)
        if proc.returncode != 0:
            return ""
        lines = [line.strip() for line in (proc.stdout or "").splitlines() if line.strip()]
        return lines[0] if lines else ""

    def installed_appx(self) -> dict[str, AppxPackage]:
        script = (
            "$items = @(Get-AppxPackage -ErrorAction SilentlyContinue | Sort-Object Name "
            "| Select-Object Name, Version, PackageFullName); "
            "ConvertTo-Json -InputObject $items -Compress"
        )
        raw = _parse_json(self.run_ps(script, timeout=120), [])
        if isinstance(raw, dict):
            raw = [raw]
        packages: dict[str, AppxPackage] = {}
        for item in raw or []:
            if not isinstance(item, dict):
                continue
            name = str(item.get("Name") or "").strip()
            if not name:
                continue
            packages[name] = AppxPackage(
                name=name,
                version=str(item.get("Version") or ""),
                full_name=str(item.get("PackageFullName") or ""),
            )
        return packages

    def installed_win32(self) -> list[Win32App]:
        script = (
            "$paths = @("
            "'HKLM:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*',"
            "'HKLM:\\Software\\WOW6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*',"
            "'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*');"
            "$items = foreach ($p in $paths) { "
            "Get-ItemProperty -Path $p -ErrorAction SilentlyContinue "
            "| Where-Object { $_.DisplayName } "
            "| Select-Object DisplayName, DisplayVersion, Publisher }; "
            "ConvertTo-Json -InputObject @($items) -Compress"
        )
        raw = _parse_json(self.run_ps(script, timeout=120), [])
        if isinstance(raw, dict):
            raw = [raw]
        apps: list[Win32App] = []
        seen: set[str] = set()
        for item in raw or []:
            if not isinstance(item, dict):
                continue
            name = str(item.get("DisplayName") or "").strip()
            if not name or name.lower() in seen:
                continue
            seen.add(name.lower())
            apps.append(
                Win32App(
                    display_name=name,
                    version=str(item.get("DisplayVersion") or ""),
                    publisher=str(item.get("Publisher") or ""),
                )
            )
        return apps

    def remove_appx(self, package: str) -> tuple[bool, str]:
        if not APPX_NAME_RE.match(package):
            return False, f"Invalid Appx package name: {package}"
        script = (
            "$ErrorActionPreference = 'Stop'; "
            "try { "
            f"$pkgs = @(Get-AppxPackage -ErrorAction SilentlyContinue | Where-Object {{ $_.Name -eq '{package}' }}); "
            "if ($pkgs.Count -eq 0) { Write-Output 'Not installed for this user.'; exit 3 }; "
            "foreach ($p in $pkgs) { Remove-AppxPackage -Package $p.PackageFullName -ErrorAction Stop }; "
            "Write-Output 'Removed.' "
            "} catch { Write-Output $_.Exception.Message; exit 1 }"
        )
        proc = self._run_ps_raw(script, timeout=180)
        output = _summarize(_combined(proc))
        if proc.returncode == 0:
            return True, "Removed"
        return False, output or f"Remove-AppxPackage exited with code {proc.returncode}"

    def uninstall_win32(self, winget_id: str) -> tuple[bool, str]:
        if not WINGET_ID_RE.match(winget_id):
            return False, f"Invalid winget id: {winget_id}"
        if not self.winget_available:
            return False, (
                "winget was not found. Install 'App Installer' from the Microsoft Store "
                "to remove classic (Win32) apps automatically."
            )
        proc = self._run(
            [
                self.winget,
                "uninstall",
                "--id",
                winget_id,
                "--exact",
                "--source",
                "winget",
                "--disable-interactivity",
                "--accept-source-agreements",
            ],
            timeout=600,
        )
        output = _summarize(_combined(proc))
        lowered = output.lower()
        if "no installed package found" in lowered or "no package found matching" in lowered:
            return False, "winget could not find this app installed (it may already be removed or was installed outside winget)."
        if proc.returncode == 0:
            return True, "Uninstalled"
        return False, output or f"winget exited with code {proc.returncode}"

    def install_appx(self, store_id: str) -> tuple[bool, str]:
        if not STORE_ID_RE.match(store_id):
            return False, "No valid Microsoft Store product ID is recorded for this app."
        if not self.winget_available:
            return False, (
                "winget was not found. Install 'App Installer' from the Microsoft Store "
                "to reinstall Store apps automatically."
            )
        proc = self._run(
            [
                self.winget,
                "install",
                "--id",
                store_id,
                "--source",
                "msstore",
                "--exact",
                "--accept-package-agreements",
                "--accept-source-agreements",
                "--disable-interactivity",
            ],
            timeout=900,
        )
        output = _summarize(_combined(proc))
        lowered = output.lower()
        if proc.returncode == 0:
            return True, "Installed from Microsoft Store"
        if "already installed" in lowered:
            return True, "Already installed"
        return False, output or f"winget exited with code {proc.returncode}"

    def install_win32(self, winget_id: str) -> tuple[bool, str]:
        if not WINGET_ID_RE.match(winget_id):
            return False, f"Invalid winget id: {winget_id}"
        if not self.winget_available:
            return False, "winget was not found on this PC."
        proc = self._run(
            [
                self.winget,
                "install",
                "--id",
                winget_id,
                "--exact",
                "--source",
                "winget",
                "--accept-package-agreements",
                "--accept-source-agreements",
                "--disable-interactivity",
            ],
            timeout=900,
        )
        output = _summarize(_combined(proc))
        lowered = output.lower()
        if proc.returncode == 0:
            return True, "Installed with winget"
        if "already installed" in lowered or "no available upgrade found" in lowered:
            return True, "Already installed"
        return False, output or f"winget exited with code {proc.returncode}"

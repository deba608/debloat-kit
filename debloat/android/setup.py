"""Opt-in, per-user installation of Google's stable Platform-Tools."""

import hashlib
import io
import os
import re
import shutil
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

from .. import settings, state
from ..errors import DebloatError

REPOSITORY = "https://dl.google.com/android/repository/"
MIB = 1024 * 1024


class GoogleRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        if target.scheme != "https" or target.netloc != "dl.google.com":
            raise DebloatError("Unexpected download redirect. Use manual setup instead.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def urlopen(url: str, timeout: int):
    return build_opener(GoogleRedirect()).open(url, timeout=timeout)


def host_os() -> str:
    return {"win32": "windows", "darwin": "macosx", "linux": "linux"}.get(sys.platform, "")


def _download(filename: str, limit: int) -> bytes:
    with urlopen(REPOSITORY + filename, timeout=30) as response:
        data = response.read(limit + 1)
    if not data or len(data) > limit:
        raise DebloatError("Unexpected download size. Try manual setup.")
    return data


def _stable_archive() -> bytes:
    root = ET.fromstring(_download("repository2-3.xml", 16 * MIB))
    for package in root.findall("./remotePackage[@path='platform-tools']"):
        if package.find("channelRef[@ref='channel-0']") is None:
            continue
        for archive in package.findall("archives/archive"):
            if archive.findtext("host-os") != host_os():
                continue
            name = archive.findtext("complete/url", "")
            size = int(archive.findtext("complete/size", "0"))
            checksum = archive.find("complete/checksum")
            suffix = {"windows": "win", "macosx": "darwin", "linux": "linux"}.get(host_os())
            if not suffix or not re.fullmatch(rf"platform-tools_r[0-9.]+-{suffix}\.zip", name):
                raise DebloatError("Unexpected Platform-Tools filename.")
            if not 0 < size <= 64 * MIB or checksum is None or checksum.get("type") not in ("sha1", "sha256"):
                raise DebloatError("Google's package metadata could not be verified.")
            data = _download(name, size)
            digest = hashlib.new(checksum.get("type"), data, usedforsecurity=False).hexdigest()
            if len(data) != size or digest != checksum.text:
                raise DebloatError("Platform-Tools failed verification. Nothing was installed.")
            return data
    raise DebloatError("No stable Platform-Tools package found for this computer.")


def _extract(data: bytes, destination: Path) -> None:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if sum(entry.file_size for entry in archive.infolist()) > 256 * MIB:
            raise DebloatError("Platform-Tools archive is too large.")
        for entry in archive.infolist():
            name = entry.filename
            if (not name.startswith("platform-tools/") or ".." in name.split("/")
                    or "\\" in name or ":" in name):
                raise DebloatError("Unexpected path in Platform-Tools archive.")
        archive.extractall(destination)
    if os.name != "nt":
        (destination / "platform-tools" / "adb").chmod(0o755)


def install() -> None:
    """Use a fresh directory so a failed install never replaces working tools."""
    try:
        data = _stable_archive()
        home = state.home_dir().absolute()
        home.mkdir(parents=True, exist_ok=True)
        destination = Path(tempfile.mkdtemp(prefix="android-", dir=home))
        try:
            _extract(data, destination)
            folder = str(destination / "platform-tools")
            if not settings.adb_path(folder):
                raise DebloatError("The downloaded package does not contain ADB.")
            settings.save({**settings.load(), "adb_folder": folder})
        except Exception:
            shutil.rmtree(destination, ignore_errors=True)
            raise
    except (OSError, ValueError, ET.ParseError, zipfile.BadZipFile) as exc:
        raise DebloatError(f"Could not install Platform-Tools. Try manual setup. {exc}") from exc

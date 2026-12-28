"""Entry point for the packaged app on Windows and Linux, and its offline bundle check."""

import json
import os
import sys
import webbrowser
from http.client import HTTPConnection
from urllib.parse import urlsplit

from debloat.android.catalog import load_catalog as android_catalog
from debloat.ui import run_ui
from debloat.ui.server import STATIC_FILES
from debloat.windows.catalog import load_catalog as windows_catalog


def show_error(message: str) -> None:
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, message, "Debloat Kit", 0x10)
    else:
        print(f"Debloat Kit: {message}", file=sys.stderr)


def open_page(url: str) -> bool:
    if not webbrowser.open(url):
        raise RuntimeError("Could not open a browser. Set your default browser and try again.")
    return True


def check_bundle(url: str) -> bool:
    if not android_catalog() or not windows_catalog():
        raise RuntimeError("Empty app catalog")
    address = urlsplit(url)
    client = HTTPConnection(address.hostname, address.port, timeout=5)
    headers = {"Origin": "http://" + address.netloc, "Content-Type": "application/json"}

    def request(path, body=None):
        client.request("GET" if body is None else "POST", path,
                       None if body is None else json.dumps(body), headers)
        response = client.getresponse()
        data = response.read()
        if response.status != 200 or not data:
            raise RuntimeError(f"Bundle check failed for {path}")
        return data

    try:
        for path in STATIC_FILES:
            request(path)
        session = json.loads(request("/api/session", {"token": address.fragment}))
        headers["X-Debloat-Token"] = session["token"]
        request("/api/quit", {})
        return True
    finally:
        client.close()


def restore_library_path(environ=os.environ) -> None:
    """Give the browser and adb the user's LD_LIBRARY_PATH, not the bundle's.

    The Linux bootloader points LD_LIBRARY_PATH at the bundled libraries. This
    process has already loaded them, but programs it starts would load them too
    and can crash. The bootloader keeps the user's value in LD_LIBRARY_PATH_ORIG.
    """
    original = environ.pop("LD_LIBRARY_PATH_ORIG", None)
    if original is None:
        environ.pop("LD_LIBRARY_PATH", None)
    else:
        environ["LD_LIBRARY_PATH"] = original


def main(args: list[str]) -> int:
    if getattr(sys, "frozen", False) and sys.platform.startswith("linux"):
        restore_library_path()
    testing = args == ["--self-test"]
    try:
        return run_ui(opener=check_bundle if testing else open_page)
    except Exception as exc:
        if not testing:
            show_error(str(exc))
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

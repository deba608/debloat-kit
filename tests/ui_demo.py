"""Run the real UI against a fake PC: python -m tests.ui_demo [--no-winget] [--empty]

Nothing here runs PowerShell, winget or ADB, and history goes to a temporary folder.
"""

import argparse
import os
import tempfile
import threading
import time

from debloat.ui import run_ui
from debloat.ui.api import Api
from debloat.windows.catalog import load_catalog
from debloat.windows.system import Win32App
from debloat.android.adb import Device
from debloat.android.local import LocalAdb
from tests.fakes import FakeHost, FakeAdb, SAFE_THREE

APPX = (
    "Microsoft.BingNews", "Microsoft.BingWeather", "Microsoft.GetHelp", "Microsoft.WindowsFeedbackHub",
    "Microsoft.MicrosoftSolitaireCollection", "7EE7776C.LinkedInforWindows", "Microsoft.YourPhone",
    "Microsoft.MicrosoftStickyNotes", "Microsoft.WindowsCamera", "Clipchamp.Clipchamp",
    "Microsoft.WindowsStore", "Microsoft.LockApp", "Microsoft.Windows.SecHealthUI",
)


class DemoHost(FakeHost):
    def host_info(self):
        return {**super().host_info(), "machine": "DEMO-PC"}

    def installed_appx(self):
        time.sleep(1)  # reading apps through PowerShell takes a while
        return super().installed_appx()

    def remove_appx(self, package):
        time.sleep(1.5)
        return super().remove_appx(package)

    def uninstall_win32(self, winget_id):
        time.sleep(1.5)
        return super().uninstall_win32(winget_id)

    def install_appx(self, store_id):
        time.sleep(1)
        package = next(entry.id for entry in load_catalog() if entry.store_id == store_id)
        self.appx.update(FakeHost(appx=[package]).appx)
        return super().install_appx(store_id)


def demo_phone(mode):
    phone = FakeAdb(SAFE_THREE, system=SAFE_THREE - {"com.netflix.mediaclient"})
    if mode == "missing":
        phone.available = False
    elif mode == "empty":
        phone.device_list = []
    elif mode in ("unauthorized", "offline"):
        phone.device_list[0].state = mode
    elif mode == "two":
        phone.device_list.append(Device("SERIAL2", "device", "Google", "Pixel", "15"))
    elif mode == "disconnect":
        phone.disconnect_on = "com.facebook.appmanager"
    return phone


class DemoBridge:
    """Stands in for the Kotlin Shizuku bridge: the phone app's page against the fake phone."""

    def __init__(self, phone):
        self.phone = phone

    def ready(self):
        return True

    def exec(self, command, timeout_ms):
        from types import SimpleNamespace
        if command == "am get-current-user":
            return SimpleNamespace(exitCode=0, stdout="0", stderr="")
        result = self.phone.shell("local", command)
        return SimpleNamespace(exitCode=result.returncode, stdout=result.stdout, stderr=result.stderr)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-winget", action="store_true")
    parser.add_argument("--no-powershell", action="store_true")
    parser.add_argument("--empty", action="store_true")
    parser.add_argument("--phone-app", action="store_true", help="show the page as the Android app shows it")
    parser.add_argument("--phone", choices=("ready", "missing", "empty", "unauthorized", "offline", "two", "disconnect"),
                        default="ready")
    args = parser.parse_args()
    phone = demo_phone(args.phone)
    host = DemoHost(
        appx=() if args.empty else APPX,
        win32=[] if args.empty else [Win32App("Dropbox", "1.0")],
        remove_fail={"Microsoft.WindowsFeedbackHub"},
    )
    host.winget_available = not args.no_winget
    host.ps_available = not args.no_powershell
    os.environ.pop("ADB", None)

    def fake_install():
        phone.available = True

    with tempfile.TemporaryDirectory() as home:
        os.environ["DEBLOAT_HOME"] = home
        quit_event = threading.Event()
        if args.phone_app:
            api = Api(quit_event, make_host=lambda: host, make_adb=lambda: LocalAdb(DemoBridge(phone)), phone=True)
        else:
            api = Api(quit_event, make_host=lambda: host, make_adb=lambda: phone, installer=fake_install)
        run_ui(open_browser=False, api=api, quit_event=quit_event)


if __name__ == "__main__":
    main()

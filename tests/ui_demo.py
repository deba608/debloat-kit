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
from tests.fakes import FakeHost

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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-winget", action="store_true")
    parser.add_argument("--no-powershell", action="store_true")
    parser.add_argument("--empty", action="store_true")
    args = parser.parse_args()
    host = DemoHost(
        appx=() if args.empty else APPX,
        win32=[] if args.empty else [Win32App("Dropbox", "1.0")],
        remove_fail={"Microsoft.WindowsFeedbackHub"},
    )
    host.winget_available = not args.no_winget
    host.ps_available = not args.no_powershell
    with tempfile.TemporaryDirectory() as home:
        os.environ["DEBLOAT_HOME"] = home
        quit_event = threading.Event()
        run_ui(open_browser=False, api=Api(quit_event, make_host=lambda: host), quit_event=quit_event)


if __name__ == "__main__":
    main()

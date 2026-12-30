"""Fake phone and Windows PC used by the tests. Nothing here touches a real device."""

import io
import shlex
from contextlib import redirect_stderr, redirect_stdout

from debloat import cli
from debloat.android.adb import Adb, AdbError, Device
from debloat.windows.system import AppxPackage, Win32App, WinHostError

SAFE_THREE = {"com.facebook.katana", "com.facebook.appmanager", "com.netflix.mediaclient"}


class FakeAdb:
    available = True
    executable = "fake-adb"

    def __init__(self, installed=(), devices=None, uninstall_fail=(), install_fail=(), system=None,
                 uninstall_raise=None, install_raise=None, disconnect_on=None, rescan_fails=False,
                 settings=None, sdk=34):
        self.settings = dict(settings or {})
        self.sdk_version = sdk
        self.installed = set(installed)
        self.system = set(installed) if system is None else set(system)
        self.device_list = devices or [Device("SERIAL1", "device", "samsung", "SM-G991B", "14")]
        self.fail_uninstall = set(uninstall_fail)
        self.fail_install = set(install_fail)
        self.uninstall_raise = dict(uninstall_raise or {})
        self.install_raise = dict(install_raise or {})
        self.disconnect_on = disconnect_on
        self.rescan_fails = rescan_fails
        self.uninstall_calls = []
        self.install_calls = []

    def shell(self, serial, cmd, check=False):
        from subprocess import CompletedProcess
        tokens = shlex.split(cmd)
        if tokens and tokens[0] == "settings":
            operation, namespace = tokens[1:3]
            answer = ""
            if operation == "list":
                answer = "\n".join(f'{ref.split("/", 1)[1]}={value}' for ref, value in self.settings.items()
                                   if ref.startswith(namespace + "/"))
            elif operation == "get":
                answer = self.settings.get(namespace + "/" + tokens[3], "null")
            elif operation == "put":
                self.settings[namespace + "/" + tokens[3]] = tokens[4]
            elif operation == "delete":
                self.settings.pop(namespace + "/" + tokens[3], None)
            return CompletedProcess([], 0, answer, "")
        pm = "pm list packages --user 0"
        apps = self.installed_packages(serial) if cmd.startswith(pm) else set()
        def packages(names):
            return "\n".join("package:" + p for p in sorted(names))
        answer = {
            "getprop ro.build.version.sdk": str(self.sdk_version),
            "getprop ro.build.version.release": "14",
            "pm list users": "UserInfo{0:Secret:13}",
            "dumpsys device_policy": "Current Device Policy Manager state:",
            "cat /proc/uptime": "300 1" if getattr(self,"rebooted",False) else "1500 1",
            "getprop sys.boot_completed": "1",
            pm: packages(apps | {"android"}),
            pm+" -s": packages((self.system & apps) | {"android"}),
            pm+" -3": packages(apps-self.system),
            pm+" -f -u": "package:/system/app/base.apk=android",
        }.get(cmd,"")
        if cmd.startswith("pm uninstall "):
            _,answer = self.uninstall_user(serial, cmd.split()[-1])
        elif cmd.startswith(pm+" com."):
            answer = packages(apps & {cmd.split()[-1]})
        return CompletedProcess([],0,answer,"")

    def run(self,*args,**kwargs):
        if args[-1]=="reboot":
            self.rebooted=True

    def version(self):
        return "Android Debug Bridge version 1.0.41"

    mdns = {"pair": [], "connect": []}
    find_address = Adb.find_address
    sdk = Adb.sdk
    _validate_setting = staticmethod(Adb._validate_setting)
    get_setting = Adb.get_setting
    put_setting = Adb.put_setting
    delete_setting = Adb.delete_setting

    def discover(self):
        return {kind: list(found) for kind, found in self.mdns.items()}

    def pair(self, address, code):
        self.paired = (address, code)
        return f"Successfully paired to {address}"

    def connect(self, address):
        self.device_list = [*self.device_list, Device(address, "device", "google", "Pixel 8", "15")]
        return f"connected to {address}"

    def devices(self):
        return list(self.device_list)

    def hydrate(self, device):
        return device

    def installed_packages(self, serial):
        if not self.device_list:
            raise AdbError("error: device not found")
        if self.rescan_fails and self.uninstall_calls:
            raise AdbError("ADB command timed out: rescan")
        return set(self.installed)

    def system_packages(self, serial):
        return set(self.system)

    def uninstall_user(self, serial, package):
        self.uninstall_calls.append(package)
        if package == self.disconnect_on:
            self.device_list = []
            return False, "error: device not found"
        if package in self.uninstall_raise:
            raise self.uninstall_raise[package]
        if package in self.fail_uninstall:
            return False, "Failure [DELETE_FAILED_INTERNAL_ERROR]"
        self.installed.discard(package)
        return True, "Success"

    def install_existing(self, serial, package):
        self.install_calls.append(package)
        if package == self.disconnect_on:
            self.device_list = []
            return False, "error: device not found"
        if package in self.install_raise:
            raise self.install_raise[package]
        if package in self.fail_install:
            return False, "Failure [not installed for 0]"
        self.installed.add(package)
        return True, f"Package {package} installed for user: 0"


class FakeHost:
    is_windows = True
    powershell = "fake-powershell"
    winget = "fake-winget"
    ps_available = True
    winget_available = True

    def __init__(self, appx=(), win32=(), remove_fail=(), uninstall_fail=(), install_fail=(),
                 uninstall_raise=None, install_raise=None, rescan_fails=False, registry=None,
                 os_version="10.0"):
        self.registry = dict(registry or {})
        self.os_version = os_version
        self.appx = {
            name: AppxPackage(name=name, version="1.0.0.0", full_name=f"{name}_1.0.0.0_x64__test")
            for name in appx
        }
        self.win32 = list(win32)
        self.remove_fail = set(remove_fail)
        self.uninstall_fail = set(uninstall_fail)
        self.install_fail = set(install_fail)
        self.uninstall_raise = dict(uninstall_raise or {})
        self.install_raise = dict(install_raise or {})
        self.rescan_fails = rescan_fails
        self.remove_calls = []
        self.uninstall_calls = []
        self.install_appx_calls = []
        self.install_win32_calls = []

    def read_dwords(self, refs):
        return {ref: self.registry.get(ref) for ref in refs}

    def set_dword(self, key, name, value):
        self.registry[key, name] = value

    def delete_value(self, key, name):
        self.registry.pop((key, name), None)

    def host_info(self):
        return {"machine": "TEST-PC", "os": "Windows 11", "os_version": self.os_version, "user": "tester"}

    def powershell_version(self):
        return "5.1"

    def winget_version(self):
        return "v1.30"

    def _check_rescan(self):
        if self.rescan_fails and (self.remove_calls or self.uninstall_calls):
            raise WinHostError("Command timed out: rescan")

    def installed_appx(self):
        self._check_rescan()
        return dict(self.appx)

    def installed_win32(self):
        self._check_rescan()
        return list(self.win32)

    def remove_appx(self, package):
        self.remove_calls.append(package)
        if package in self.uninstall_raise:
            raise self.uninstall_raise[package]
        if package in self.remove_fail:
            return False, "Removal failed"
        self.appx.pop(package, None)
        return True, "Removed"

    def uninstall_win32(self, winget_id):
        self.uninstall_calls.append(winget_id)
        if winget_id in self.uninstall_raise:
            raise self.uninstall_raise[winget_id]
        if winget_id in self.uninstall_fail:
            return False, "winget failed"
        if winget_id == "Dropbox.Dropbox":
            self.win32 = [app for app in self.win32 if "dropbox" not in app.display_name.lower()]
        return True, "Uninstalled"

    def install_appx(self, store_id):
        self.install_appx_calls.append(store_id)
        if store_id in self.install_raise:
            raise self.install_raise[store_id]
        if store_id in self.install_fail:
            return False, "Store install failed"
        return True, "Installed"

    def install_win32(self, winget_id):
        self.install_win32_calls.append(winget_id)
        if winget_id in self.install_raise:
            raise self.install_raise[winget_id]
        if winget_id in self.install_fail:
            return False, "winget install failed"
        if winget_id == "Dropbox.Dropbox":
            self.win32.append(Win32App("Dropbox", "1.0"))
        return True, "Installed"


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = cli.main(argv)
    return code, out.getvalue(), err.getvalue()


class LimitAdb(FakeAdb):
    """A phone whose downloaded music app can be limited in the background and turned off."""

    APP = "com.sample.music"

    def __init__(self):
        super().__init__(installed={self.APP, "com.glance.internet"}, system={"com.glance.internet"})
        self.modes = {"RUN_IN_BACKGROUND": "allow", "RUN_ANY_IN_BACKGROUND": "allow"}
        self.bucket = "10"
        self.disabled = False
        self.refuse = ""  # commands starting with this fail
        self.unplugged = False
        self.changes = []

    def limited(self):
        return set(self.modes.values()) == {"ignore"} and self.bucket == "45"

    def shell(self, serial, cmd, check=False):
        from subprocess import CompletedProcess

        if self.unplugged:
            raise AdbError("Phone disconnected.")
        if self.refuse and cmd.startswith(self.refuse):
            return CompletedProcess([], 1, "", "Error: refused")
        words = cmd.split()
        if cmd.startswith(f"cmd appops get {self.APP}") and words[4] in self.modes:
            return CompletedProcess([], 0, f"{words[4]}: {self.modes[words[4]]}", "")
        if cmd.startswith("am get-standby-bucket"):
            return CompletedProcess([], 0, self.bucket, "")
        if cmd.startswith(f"cmd appops set {self.APP}"):
            self.modes[words[4]] = words[5]
        elif cmd.startswith("am set-standby-bucket"):
            self.bucket = {"active": "10", "restricted": "45"}[words[3]]
        elif cmd.startswith(("pm enable", "pm disable-user")):
            self.disabled = "disable" in words[1]
            state = "disabled-user" if self.disabled else "enabled"
            self.changes.append(cmd)
            return CompletedProcess([], 0, f"Package {words[-1]} new state: {state}", "")
        else:
            return super().shell(serial, cmd, check)
        self.changes.append(cmd)
        return CompletedProcess([], 0, "", "")

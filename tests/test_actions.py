import csv
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from subprocess import CompletedProcess

from debloat.android.actions import Actions
from debloat.android.adb import AdbError, Device


def row(package="com.feed", action="uninstall", group="A1"):
    return dict(package=package, action=action, group=group, name=package)


class TestActions(unittest.TestCase):
    executable = r"C:\some path\adb.exe"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.calls = []
        self.replies = {}
        self.info = dict(
            installed={"com.feed", "com.ads", "com.game"},
            downloaded={"com.game"},
            system={"com.feed", "com.ads"},
            disabled=set(),
            protected=set(),
            sdk=34,
            restore=True,
            skin="ColorOS",
        )
        self.device = Device("secret", "device")

    def actions(self):
        return Actions(
            SimpleNamespace(run=self.adb_run, shell=self.shell, executable=self.executable),
            self.device,
            self.folder,
            self.info,
        )

    def shell(self, serial, cmd, check=False):
        self.assertEqual(serial, "secret")
        self.calls.append(cmd)
        reply = self.replies[cmd]
        if callable(reply):
            reply = reply()
        if isinstance(reply, list):
            reply = reply.pop(0)
        if isinstance(reply, tuple):
            return CompletedProcess([], 1, *reply)
        return CompletedProcess([], 0, reply, "")

    def adb_run(self, *args, **kwargs):
        return self.shell(args[1], args[-1])

    def results(self):
        with (self.folder / "removal_log.csv").open(encoding="utf8", newline="") as f:
            return list(csv.DictReader(f))

    def test_rollback_before_change_and_recovery_newest_first(self):
        def check():
            for name in ("rollback.sh", "rollback.bat"):
                script = (self.folder / name).read_text()
                self.assertLess(script.index("com.ads"), script.index("com.feed"))
                self.assertNotIn("secret", script)
            return "* daemon started successfully\nSuccess"

        self.replies = {
            "pm uninstall -k --user 0 com.feed": "Success",
            "pm uninstall -k --user 0 com.ads": check,
            "cmd package install-existing --user 0 com.ads": "Package installed for user: 0",
            "cmd package install-existing --user 0 com.feed": "Package installed for user: 0",
        }
        actions = self.actions()
        actions.apply([row("com.ads", group="Advanced"), row()])
        self.assertEqual([r["result"] for r in self.results()], ["Success", "Success"])
        actions.recover()
        self.assertEqual(self.calls, list(self.replies))
        self.assertNotIn(b"\r", (self.folder / "rollback.sh").read_bytes())

    def test_rollback_checks_target_and_separates_rounds(self):
        import hashlib

        for number, package in enumerate(("com.feed", "com.ads"), 1):
            self.info["round_no"] = number
            self.replies[f"pm uninstall -k --user 0 {package}"] = "Success"
            self.actions().apply([row(package)])
        for ext in ("bat", "sh"):
            full = (self.folder / f"rollback.{ext}").read_text()
            self.assertIn(hashlib.sha256(b"secret").hexdigest(), full)
            self.assertNotIn("secret", full)
            self.assertIn("com.feed", full)
            current = (self.folder / f"rollback-2.{ext}").read_text()
            self.assertNotIn("com.feed", current)
            self.assertIn("com.ads", current)
            self.assertIn(" -s ", current)

    def test_rollback_runs_only_for_the_reviewed_device(self):
        windows = os.name == "nt"
        stub = self.folder / ("fake adb.cmd" if windows else "fake adb")
        stub.write_text("@echo %* > calls.txt\n" if windows else '#!/bin/sh\necho "$@" > calls.txt\n')
        stub.chmod(0o755)
        self.executable = str(stub)
        self.replies["pm uninstall -k --user 0 com.feed"] = "Success"
        self.actions().apply([row()])
        command = ["cmd.exe", "/d", "/c", r".\rollback.bat"] if windows else ["sh", "rollback.sh"]
        calls = self.folder / "calls.txt"
        for args in ([], ["different"]):
            self.assertNotEqual(subprocess.run(command + args, cwd=self.folder).returncode, 0)
            self.assertFalse(calls.exists())
        subprocess.run(command + ["secret"], cwd=self.folder, check=True)
        self.assertIn("-s secret shell", calls.read_text().replace('"', ""))

    def test_disable_timeout_stops_for_recovery(self):
        def timeout():
            raise AdbError("ADB command timed out")

        self.replies["pm disable-user --user 0 com.feed"] = timeout
        with self.assertRaisesRegex(AdbError, "rollback"):
            self.actions().apply([row(action="disable"), row("com.ads")])
        self.assertIn("pm enable --user 0 com.feed", (self.folder / "rollback.sh").read_text())

    def test_legacy_hide_system_and_delete_download(self):
        self.info.update(sdk=22, restore=False)
        self.replies = {
            "pm hide --user 0 com.feed": "new hidden state: true",
            "pm list packages --user 0 com.feed": "",
            "pm uninstall -k --user 0 com.game": "Success",
        }
        self.actions().apply([row(), row("com.game")])
        self.assertEqual([r["action"] for r in self.results()], ["hide", "uninstall"])
        script = (self.folder / "rollback.sh").read_text()
        self.assertIn("pm unhide --user 0 com.feed", script)
        self.assertNotIn("install-existing", script)

    def test_refusal_does_not_stop_pass_or_auto_disable(self):
        self.info["disabled"].add("com.ads")
        self.replies = {
            "pm uninstall -k --user 0 com.feed": ("", "Failure [-1000]"),
            "pm uninstall -k --user 0 com.game": "Success",
        }
        refused = self.actions().apply([row(), row("com.ads", "disable"), row("com.game")])
        self.assertEqual(refused[0]["action"], "disable")
        self.assertEqual(self.results()[0]["result"], "Failure [-1000]")
        self.assertNotIn("enable", (self.folder / "rollback.sh").read_text())
        self.assertEqual(self.calls, list(self.replies))

    def test_disconnect_stops_immediately(self):
        self.replies = {"pm uninstall -k --user 0 com.feed": ("", "device offline")}
        with self.assertRaises(AdbError):
            self.actions().apply([row(), row("com.ads")])

    def test_blocked_appops_still_restrict_bucket(self):
        error = "java.lang.SecurityException: uid 2000 does not have android.permission.MANAGE_APP_OPS_MODES"
        self.replies = {
            "am get-standby-bucket com.feed": ["20", "45"],
            "cmd appops get com.feed RUN_ANY_IN_BACKGROUND": "No operations.",
            "cmd appops get com.feed RUN_IN_BACKGROUND": "RUN_IN_BACKGROUND: allow",
            "cmd appops set com.feed RUN_ANY_IN_BACKGROUND ignore": error,
            "am set-standby-bucket com.feed restricted": "",
        }
        self.actions().apply([row(action="background", group="C")])
        self.assertIn(error, self.results()[-1]["result"])
        self.assertIn("working_set", (self.folder / "rollback.sh").read_text())

    def test_store_mute_after_refusal(self):
        self.replies = {
            "pm uninstall -k --user 0 com.ads": "Failure [-1000]",
            "dumpsys package com.ads": [
                "android.permission.POST_NOTIFICATIONS: granted=true",
                "android.permission.POST_NOTIFICATIONS: granted=false, flags=[USER_FIXED]",
            ],
            "pm revoke com.ads android.permission.POST_NOTIFICATIONS": "",
            "pm set-permission-flags com.ads android.permission.POST_NOTIFICATIONS user-set user-fixed": "",
        }
        for op in ("POST_NOTIFICATION", "RUN_ANY_IN_BACKGROUND", "RUN_IN_BACKGROUND"):
            self.replies[f"cmd appops get com.ads {op}"] = ["No operations.", f"{op}: ignore"]
            self.replies[f"cmd appops set com.ads {op} ignore"] = ""
        self.actions().apply([row("com.ads", group="A4")])
        self.assertEqual(self.results()[-1]["action"], "mute")
        self.assertEqual(self.results()[-1]["result"], "Success")
        self.assertIn("pm grant com.ads", (self.folder / "rollback.bat").read_text())

    def test_reboot_checks_uptime_and_retries_disable(self):
        self.replies = {
            "pm disable-user --user 0 com.feed": "new state: disabled-user",
            "cat /proc/uptime": ["100 20", "110 24", "12 8"],
            "reboot": "",
            "wait-for-device": "",
            "sleep 10": "",
            "getprop sys.boot_completed": "1",
            "pm list packages --user 0 -d": "",
            "sleep 30": "",
            "pm list packages --user 0 -d com.feed": "package:com.feed",
        }
        actions = self.actions()
        actions.apply([row(action="disable")])
        actions.restart()
        self.assertEqual(self.calls.count("reboot"), 1)
        self.assertEqual(self.calls.count("pm disable-user --user 0 com.feed"), 2)
        self.assertIn("sleep 30", self.calls)

    def test_optimize_named_app_only(self):
        self.replies = {
            "dumpsys thermalservice": "Thermal Status: 0",
            "cmd package resolve-activity --brief -a android.intent.action.MAIN -c android.intent.category.LAUNCHER com.game": "com.game/.Main$A",
            "am force-stop com.game": "",
            "am start -W -n 'com.game/.Main$A'": "TotalTime: 93",
            "cmd package compile -m speed -f com.game": "Success",
            "dumpsys package dexopt": "ok",
        }
        self.actions().optimize(False, ["com.game"])
        self.assertEqual(json.loads((self.folder / "launch_after.txt").read_text()), {"com.game": [93] * 5})
        self.assertIn("compile --reset com.game", (self.folder / "rollback.sh").read_text())

    def test_delete_requires_explicit_opt_in(self):
        self.info["delete_data"] = True
        self.replies = {"pm uninstall --user 0 com.feed": "Success"}
        self.actions().apply([row()])
        self.assertEqual(self.calls, list(self.replies))

    def test_custom_preload_is_downloaded_even_with_system_flag(self):
        self.info["system"].add("com.game")
        self.replies = {"pm uninstall -k --user 0 com.game": "Success"}
        self.actions().apply([row("com.game")])
        self.assertIn("Google Play", (self.folder / "rollback.sh").read_text())

    def test_restriction_rollback_preserved_across_rounds(self):
        self.replies = {
            "cmd appops get com.feed SYSTEM_ALERT_WINDOW": [
                "SYSTEM_ALERT_WINDOW: allow",
                "SYSTEM_ALERT_WINDOW: default",
            ],
            "cmd appops set com.feed SYSTEM_ALERT_WINDOW ignore": "",
            "pm uninstall -k --user 0 com.ads": "Success",
        }
        self.actions().apply([row(action="restrict", group="A3")])
        self.actions().apply([row("com.ads")])
        self.assertIn("did not stay ignored", self.results()[0]["result"])
        script = (self.folder / "rollback.sh").read_text()
        self.assertLess(script.index("com.ads"), script.index("com.feed SYSTEM_ALERT_WINDOW allow"))

    def test_protected_and_unsafe_names_are_never_executed(self):
        self.info["protected"].add("com.feed")
        self.info["installed"].add("com.x;echo")
        self.actions().apply([row(), row("com.x;echo")])
        self.assertFalse(self.calls)

    def test_unknown_failure_must_not_result_in_offering_disable(self):
        self.replies = {"pm uninstall -k --user 0 com.feed": ("", "unexpected response")}
        self.assertEqual(self.actions().apply([row()]), [])
        self.assertIn("unexpected response", self.results()[0]["result"])

    def test_cancelled_optimization_no_interactive_prompt(self):
        self.replies = {
            "dumpsys thermalservice": "Thermal Status: 0",
            "cmd package bg-dexopt-job": "Job cancelled",
        }
        self.actions().optimize(True, [])
        self.assertIn("cancelled", self.results()[-1]["result"])
        self.assertFalse(json.loads((self.folder / "launch_after.txt").read_text()))

    def test_error_log_and_scripts_do_not_expose_serial(self):
        self.replies = {"pm uninstall -k --user 0 com.feed": ("", "unexpected secret")}
        self.actions().apply([row()])
        for path in self.folder.iterdir():
            self.assertNotIn("secret", path.read_text())
        self.assertIn("unset ANDROID_SERIAL", (self.folder / "rollback.sh").read_text())
        self.assertIn("set ANDROID_SERIAL=", (self.folder / "rollback.bat").read_text())

    def test_optimization_rejects_arbitrary_shell_text(self):
        self.info["installed"].add("com.apps; echo")
        with self.assertRaises(AdbError):
            self.actions().optimize(False, ["com.apps; echo"])
        self.assertEqual(self.calls, [])

    def test_recovery_can_undo_only_last_tier(self):
        self.replies = {
            "pm uninstall -k --user 0 com.feed": "Success",
            "pm uninstall -k --user 0 com.ads": "Success",
            "cmd package install-existing --user 0 com.ads": "Package installed for user: 0",
            "cmd package install-existing --user 0 com.feed": "Package installed for user: 0",
        }
        actions = self.actions()
        actions.apply([row(), row("com.ads", group="Advanced")])
        actions.recover({"com.ads"})
        self.assertEqual([r["package"] for r in actions.successes], ["com.feed"])
        self.assertEqual(self.calls[-1], "cmd package install-existing --user 0 com.ads")
        actions.recover()
        self.assertEqual(self.calls[-1], "cmd package install-existing --user 0 com.feed")

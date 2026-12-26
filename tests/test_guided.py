import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from debloat.android.guided import choose, workflow, numbered
from debloat.android.policy import classify
from debloat.android.adb import Device
from tests.test_survey import Phone, PM


class GuidedTests(unittest.TestCase):
    def test_group_boundaries(self):
        info = dict(sdk=35, installed={"com.glance.internet", "com.google.android.gm", "com.facebook.katana"})
        rows = numbered(classify(info, {}))
        selected, *_ = choose("go + all Recommended", rows, info)
        self.assertEqual({r["package"] for r in selected}, info["installed"] - {"com.google.android.gm"})
        self.assertEqual(choose("go, except A1", rows, info)[0], [])
        with self.assertRaises(ValueError):
            choose("go + all Personal", rows, info)
        with self.assertRaises(ValueError):
            choose("go + R99", rows, info)

    def test_each_round_requires_approval_and_defaults_to_keep(self):
        for answer, keep in [("apply", "-k "), ("delete data", "")]:
            with (
                tempfile.TemporaryDirectory() as folder,
                patch("debloat.android.guided.load_uad", return_value={}),
                patch.dict("os.environ", {"DEBLOAT_HOME": folder}),
            ):
                adb = Phone()
                adb.version = lambda: "test"
                adb.devices = lambda: [Device("SECRET", "device")]
                adb.executable = "adb"
                for cmd in (PM, PM + " -s"):
                    adb.answers[cmd] += "\npackage:com.glance.internet"
                cmd = f"pm uninstall {keep}--user 0 com.glance.internet"
                adb.answers[cmd] = "Success"
                run = workflow(adb, Device("SECRET", "device"), Path(folder))
                self.assertIn("A1", next(run)["text"])
                self.assertIn("data", run.send("go")["text"])
                self.assertFalse(any("uninstall" in c for c in adb.calls))
                self.assertEqual(run.send(answer)["kind"], "restart")
                self.assertIn(cmd, adb.calls)
                run.close()

    def test_timeout_then_undo_restores_app_and_clears_history(self):
        import json
        from tests.fakes import FakeAdb
        from debloat.android.adb import AdbError

        class Delayed(FakeAdb):
            def uninstall_user(self, serial, package):
                super().uninstall_user(serial, package)
                raise AdbError("ADB command timed out")

            def shell(self, serial, cmd, check=False):
                if cmd.startswith("cmd package install-existing"):
                    from subprocess import CompletedProcess

                    _, answer = self.install_existing(serial, cmd.split()[-1])
                    return CompletedProcess([], 0, answer, "")
                return super().shell(serial, cmd, check)

        with (
            tempfile.TemporaryDirectory() as folder,
            patch("debloat.android.guided.load_uad", return_value={}),
            patch.dict("os.environ", {"DEBLOAT_HOME": folder}),
        ):
            phone = Delayed(installed={"com.glance.internet", "com.sample.extra"})
            run = workflow(phone, phone.device_list[0], Path(folder))
            next(run)
            run.send("go")
            run.send("apply")
            run.send("restart")
            phone.rebooted = False
            with self.assertRaises(StopIteration):
                run.send("undo")
            self.assertEqual(phone.install_calls, ["com.glance.internet"])
            store = json.loads((Path(folder) / "state.json").read_text())
            self.assertFalse(store["devices"]["android:SERIAL1"]["removed"])

    def test_deletion_never_carries_over_to_next_round(self):
        from tests.fakes import FakeAdb

        class TwoRounds(FakeAdb):
            def shell(self, serial, cmd, check=False):
                if cmd.startswith("pm uninstall "):
                    calls.append(cmd)
                return super().shell(serial, cmd, check)

        calls = []
        with (
            tempfile.TemporaryDirectory() as folder,
            patch("debloat.android.guided.load_uad", return_value={}),
            patch.dict("os.environ", {"DEBLOAT_HOME": folder}),
        ):
            phone = TwoRounds(installed={"com.glance.internet", "com.facebook.appmanager"})
            run = workflow(phone, phone.device_list[0], Path(folder))
            next(run)
            for name, mode in [("com.glance.internet", "delete data"), ("com.facebook.appmanager", "apply")]:
                phone.rebooted = False
                self.assertEqual(run.send(name)["kind"], "confirm")
                self.assertEqual(run.send(mode)["kind"], "restart")
                self.assertEqual(run.send("restart")["kind"], "health")
                self.assertEqual(run.send("ok")["kind"], "report")
                if mode == "delete data":
                    self.assertEqual(run.send("yes")["kind"], "review")
            self.assertEqual(
                calls,
                [
                    "pm uninstall --user 0 com.glance.internet",
                    "pm uninstall -k --user 0 com.facebook.appmanager",
                ],
            )
            run.close()

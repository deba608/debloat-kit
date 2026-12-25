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
        self.assertEqual({r["package"] for r in selected}, info["installed"]-{"com.google.android.gm"})
        self.assertEqual(choose("go, except A1", rows, info)[0], [])
        with self.assertRaises(ValueError):
            choose("go + all Personal", rows, info)
        with self.assertRaises(ValueError):
            choose("go + R99", rows, info)

    def test_each_round_requires_approval_and_defaults_to_keep(self):
        for answer, keep in [("apply", "-k "), ("delete data", "")]:
            with tempfile.TemporaryDirectory() as folder, patch("debloat.android.guided.load_uad", return_value={}), patch.dict(
                    "os.environ", {"DEBLOAT_HOME":folder}):
                adb = Phone()
                adb.version = lambda: "test"
                adb.devices = lambda: [Device("SECRET", "device")]
                adb.executable = "adb"
                for cmd in (PM,PM+" -s"):
                    adb.answers[cmd] += "\npackage:com.glance.internet"
                cmd = f"pm uninstall {keep}--user 0 com.glance.internet"
                adb.answers[cmd] = "Success"
                run = workflow(adb,Device("SECRET","device"),Path(folder))
                self.assertIn("A1",next(run)["text"])
                self.assertIn("data",run.send("go")["text"])
                self.assertFalse(any("uninstall" in c for c in adb.calls))
                self.assertEqual(run.send(answer)["kind"],"restart")
                self.assertIn(cmd,adb.calls)
                run.close()

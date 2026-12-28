import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from debloat.android import pending
from debloat.android.actions import Actions
from tests.fakes import FakeAdb


class PendingTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        env = patch.dict(os.environ, {"DEBLOAT_HOME": temp.name})
        env.start()
        self.addCleanup(env.stop)
        self.package = "com.glance.internet"
        self.adb = FakeAdb(installed=[self.package])
        self.device = self.adb.devices()[0]
        info = dict(sdk=34, installed={self.package}, system={self.package}, downloaded=set(),
                    disabled=set(), protected=set(), restore=True)
        self.actions = Actions(self.adb, self.device, self.folder, info)
        self.actions.apply([dict(package=self.package, name="Glance", group="A1", action="uninstall")])

    def test_round_trip_keeps_undo_data(self):
        self.actions._buckets.add(self.package)
        pending.save(self.actions, 1, {"o1": False, "o2": []})
        saved = pending.load()
        fresh = Actions.resume(self.adb, self.device, saved)
        for field in ("info", "successes", "_undo", "_buckets", "folder"):
            self.assertEqual(getattr(fresh, field), getattr(self.actions, field))
        pending.clear()
        self.assertIsNone(pending.load())

    def test_resume_does_not_reset_rollback_scripts(self):
        pending.save(self.actions, 1, {"o1": False, "o2": []})
        path = self.folder / "rollback.sh"
        before = path.read_bytes()
        Actions.resume(self.adb, self.device, pending.load())
        self.assertEqual(path.read_bytes(), before)

    def test_corrupt_pending_is_ignored(self):
        path = pending.pending_path()
        path.parent.mkdir(exist_ok=True)
        for raw in ("{", '{"version": 2}', '{"version": 1}'):
            path.write_text(raw, encoding="utf8")
            self.assertIsNone(pending.load())
            self.assertTrue(path.with_name("pending.bad.json").is_file())

    def test_unknown_restore_command_is_quarantined(self):
        pending.save(self.actions, 1, {"o1": False, "o2": []})
        path = pending.pending_path()
        data = json.loads(path.read_text(encoding="utf8"))
        data["undo"][0][1].append("svc power reboot")
        path.write_text(json.dumps(data), encoding="utf8")
        self.assertIsNone(pending.load())

    def test_checkpoint_refuses_wrong_inverse_or_external_session_folder(self):
        for field in ("undo", "folder"):
            pending.save(self.actions, 1, {"o1": False, "o2": []})
            path = pending.pending_path()
            data = json.loads(path.read_text(encoding="utf8"))
            if field == "folder":
                data[field] = str(self.folder.parent)
            else:
                data[field][0][1] = ["pm enable --user 0 " + self.package]
            path.write_text(json.dumps(data), encoding="utf8")
            self.assertIsNone(pending.load())

    def test_restart_still_reboots_on_desktop(self):
        with patch.object(self.adb, "run", wraps=self.adb.run) as run, patch.object(self.actions, "after_boot") as post:
            self.actions.restart()
        self.assertEqual([c.args[-1] for c in run.call_args_list], ["reboot", "wait-for-device"])
        post.assert_called_once()

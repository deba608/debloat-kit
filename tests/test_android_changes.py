"""Undo turned off, muted and limited apps from History, long after the round ended."""

import json
import os
import tempfile
import threading
import time
import unittest
from itertools import count
from pathlib import Path
from unittest.mock import patch

from debloat import state
from debloat.android import guided
from debloat.engine import AndroidBackend, list_history
from debloat.ui.api import Api
from tests.fakes import LimitAdb

APP = LimitAdb.APP
PHONE = {"platform": "android", "device_id": "SERIAL1"}


class ChangesTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        clock = count()
        for patcher in (
            patch.dict(os.environ, DEBLOAT_HOME=temp.name),
            patch("debloat.android.guided.load_uad", return_value={}),
            # Rounds on a real phone are never in the same second.
            patch("debloat.state.utc_now", lambda: f"2026-12-30T10:{next(clock):04d}+00:00"),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.adb = LimitAdb()
        self.api = Api(threading.Event(), make_adb=lambda: self.adb)

    def limit(self, *replies):
        """Limit the app in the background, then answer the restart page."""
        folder = self.home / "session"
        folder.mkdir(exist_ok=True)
        run = guided.workflow(self.adb, self.adb.device_list[0], folder)
        next(run)
        self.assertEqual(run.send("C1")["kind"], "confirm")
        self.assertEqual(run.send("apply")["kind"], "restart")
        page = None
        try:
            for reply in replies or ("stop",):
                self.adb.rebooted = False  # so every restart shows a fresh uptime
                page = run.send(reply)
        except StopIteration:
            return None
        self.addCleanup(run.close)
        return page

    def turned_off(self):
        """Record a turned off app the way the workflow does."""
        row = dict(package=APP, name="Music", group="Advanced", action="disable")
        actions = guided.Actions(self.adb, self.adb.device_list[0], self.session(), dict(sdk=34))
        success, _, _ = guided.history(self.adb.device_list[0], [row], actions)
        actions._package(APP, "disable")
        success(row)

    def session(self):
        folder = self.home / "session"
        folder.mkdir(exist_ok=True)
        return folder

    def history(self):
        status, reply = self.api.handle("/api/history", dict(PHONE))
        self.assertEqual(status, 200, reply)
        return reply

    def rows(self):
        return [row for run in self.history()["runs"] for row in run["changed"]]

    def undo(self, *ids):
        status, reply = self.api.handle("/api/undo", {**PHONE, "ids": list(ids or (APP,))})
        self.assertEqual(status, 200, reply)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            job = self.api.handle("/api/job", {"after": 0})[1]["job"]
            if not job["running"]:
                return job
            time.sleep(0.01)
        self.fail("job did not finish")

    def outcome(self, job):
        return [(e["app_id"], e["status"]) for e in job["events"] if e["type"] == "app_done"]

    def test_limit_is_undone_after_the_round_ended(self):
        self.limit()
        self.assertTrue(self.adb.limited())
        row, = self.rows()
        self.assertEqual((row["undoable"], row.get("undone_at")), (True, None))
        self.assertNotIn("undo", row)  # the page never needs the commands
        self.assertEqual(self.outcome(self.undo()), [(APP, "undone")])
        self.assertEqual((set(self.adb.modes.values()), self.adb.bucket), ({"allow"}, "10"))
        row, = self.rows()
        self.assertFalse(row["undoable"])
        self.assertTrue(row["undone_at"])

    def test_one_undo_reverses_every_round_newest_first(self):
        self.limit()
        self.limit()
        self.assertEqual([row["undoable"] for row in self.rows()], [True, False])
        self.undo()
        self.assertEqual((set(self.adb.modes.values()), self.adb.bucket), ({"allow"}, "10"))
        self.assertTrue(all(row["undone_at"] for row in self.rows()))

    def test_turned_off_app_is_turned_on(self):
        self.turned_off()
        self.assertTrue(self.adb.disabled)
        self.assertEqual(self.outcome(self.undo()), [(APP, "undone")])
        self.assertFalse(self.adb.disabled)

    def test_undo_in_the_restart_check_is_not_offered_again(self):
        self.limit("restart", "undo")
        self.assertFalse(self.adb.limited())
        row, = self.rows()
        self.assertFalse(row["undoable"])
        self.assertTrue(row["undone_at"])

    def test_undo_in_a_later_check_keeps_the_older_change_open(self):
        self.limit("restart", "ok", "no")
        self.limit("restart", "undo")
        newest, oldest = self.rows()
        self.assertTrue(newest["undone_at"])
        self.assertEqual((oldest.get("undone_at"), oldest["undoable"]), (None, True))
        self.undo()
        self.assertEqual(set(self.adb.modes.values()), {"allow"})

    def test_refused_undo_stays_available(self):
        self.limit()
        self.adb.refuse = "cmd appops set"
        job = self.undo()
        self.assertEqual(self.outcome(job), [(APP, "failed")])
        self.assertIn("refused", job["events"][-2]["message"])
        self.assertTrue(self.rows()[0]["undoable"])
        self.adb.refuse = ""
        self.assertEqual(self.outcome(self.undo()), [(APP, "undone")])

    def test_lost_phone_is_uncertain_and_stays_available(self):
        self.limit()
        real = self.adb.shell

        def unplug(serial, cmd, check=False):
            if cmd.startswith("cmd appops set"):
                self.adb.unplugged = True
            return real(serial, cmd, check)

        with patch.object(self.adb, "shell", unplug):
            job = self.undo()
        self.assertEqual(self.outcome(job), [(APP, "uncertain")])
        self.adb.unplugged = False
        self.assertTrue(self.rows()[0]["undoable"])

    def test_missing_app_cannot_be_undone(self):
        self.limit()
        self.adb.installed.discard(APP)
        self.assertFalse(self.rows()[0]["undoable"])
        self.adb.changes.clear()
        self.assertEqual(self.outcome(self.undo()), [(APP, "failed")])
        self.assertEqual(self.adb.changes, [])

    def test_changed_records_never_run_other_commands(self):
        self.limit()
        path, = (self.home / "backups").glob("*.json")
        good = json.loads(path.read_text(encoding="utf-8"))
        bad = (
            ["reboot"],
            [f"cmd appops set {APP} RUN_IN_BACKGROUND allow; reboot"],
            ["cmd appops set com.other.app RUN_IN_BACKGROUND allow"],
            [f"pm enable --user 0 {APP}"],  # not how a background limit is undone
            "reboot", [], [None],
        )
        self.adb.changes.clear()
        for commands in bad:
            with self.subTest(commands=commands):
                data = json.loads(json.dumps(good))
                data["changed"][0]["undo"] = commands
                path.write_text(json.dumps(data), encoding="utf-8")
                self.assertFalse(self.rows()[0]["undoable"])
                self.assertEqual(self.api.handle("/api/undo", {**PHONE, "ids": [APP]})[0], 400)
        self.assertEqual(self.adb.changes, [])

    def test_old_records_and_unknown_apps_are_refused(self):
        self.limit()
        path, = (self.home / "backups").glob("*.json")
        data = json.loads(path.read_text(encoding="utf-8"))
        del data["changed"][0]["undo"]  # as saved by 2.2.0
        path.write_text(json.dumps(data), encoding="utf-8")
        self.assertFalse(self.rows()[0]["undoable"])
        for ids in ([APP], ["com.never.changed"], []):
            self.assertEqual(self.api.handle("/api/undo", {**PHONE, "ids": ids})[0], 400)
        self.assertEqual(self.api.handle("/api/undo", {"platform": "windows", "device_id": "x", "ids": [APP]})[0], 400)

    def test_another_phone_never_offers_it(self):
        self.limit()
        self.adb.device_list[0].serial = "SERIAL2"
        runs = list_history(AndroidBackend(self.adb, self.adb.device_list[0]).target, {APP})
        self.assertEqual(runs, [])

    def test_damaged_state_does_not_block_undo(self):
        self.limit()
        state.state_path().write_text("{broken", encoding="utf-8")
        self.assertEqual(self.outcome(self.undo()), [(APP, "undone")])

    def test_phone_app_asks_first_and_undoes(self):
        from debloat.android.local import LocalAdb
        from tests.ui_demo import DemoBridge

        adb = LocalAdb(DemoBridge(self.adb))
        self.adb.device_list[0].serial = "local"
        self.api = Api(threading.Event(), make_adb=lambda: adb, phone=True)
        backend = self.api._backend({"platform": "android", "device_id": "local"})
        run = guided.workflow(adb, backend.device, self.session())
        next(run)
        run.send("C1")
        run.send("apply")
        run.close()
        body = {"platform": "android", "device_id": "local", "ids": [APP]}
        self.assertEqual(self.api.handle("/api/undo", body)[0], 400)
        self.assertTrue(self.adb.limited())
        status, reply = self.api.handle("/api/undo", {**body, "confirmed": True})
        self.assertEqual(status, 200, reply)
        self.api.jobs.current.thread.join(5)
        self.assertEqual(set(self.adb.modes.values()), {"allow"})


if __name__ == "__main__":
    unittest.main()

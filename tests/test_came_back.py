"""Apps that Debloat Kit removed and that are installed again."""

import json
import os
import tempfile
import unittest
from unittest.mock import patch

from debloat import state as state_store
from debloat.engine.history import came_back, list_history
from debloat.engine.model import Target
from tests.fakes import FakeAdb, FakeHost, run_cli

NEWS, WEATHER = "Microsoft.BingNews", "Microsoft.BingWeather"


class HelperTests(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        env = patch.dict(os.environ, DEBLOAT_HOME=home.name)
        env.start()
        self.addCleanup(env.stop)
        state = state_store.load_state()
        bucket = state_store.ensure_bucket(state, "android", "phone-1", {})
        bucket["removed"] = [
            {"package": "com.facebook.katana", "removed_at": "2026-12-01T10:00:00"},
            {"package": "com.netflix.mediaclient", "removed_at": "2026-12-02T10:00:00"},
            {"package": "com.facebook.katana", "removed_at": "2026-12-03T10:00:00"},
            {"package": 7},
        ]
        state_store.save_state(state)
        self.phone = Target("android", "phone-1", "Phone", {})

    def test_maps_returned_apps_to_latest_removal(self):
        self.assertEqual(came_back(self.phone, {"com.facebook.katana", "com.android.chrome"}),
                         {"com.facebook.katana": "2026-12-03T10:00:00"})

    def test_record_without_a_date_still_counts(self):
        state = state_store.load_state()
        state_store.get_bucket(state, "android", "phone-1")["removed"].append({"package": "com.old.app"})
        state_store.save_state(state)
        self.assertEqual(came_back(self.phone, {"com.old.app"}), {"com.old.app": ""})

    def test_unknown_inventory_and_other_devices_show_nothing(self):
        self.assertEqual(came_back(self.phone, None), {})
        other = Target("android", "phone-2", "Phone", {})
        self.assertEqual(came_back(other, {"com.facebook.katana"}), {})
        pc = Target("windows", "phone-1", "PC", {})
        self.assertEqual(came_back(pc, {"com.facebook.katana"}), {})


class WindowsCameBackTests(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        env = patch.dict(os.environ, DEBLOAT_HOME=home.name)
        env.start()
        self.addCleanup(env.stop)
        self.host = FakeHost(appx=[NEWS, WEATHER, "Microsoft.WindowsStore"])
        for name in ("debloat.windows.commands.get_host",):
            patcher = patch(name, return_value=self.host)
            patcher.start()
            self.addCleanup(patcher.stop)
        code, _, err = run_cli(["windows", "apply", "--yes", "--only", NEWS])
        self.assertEqual(code, 0, err)
        self.assertNotIn(NEWS, self.host.appx)

    def reinstall(self):
        self.host.appx[NEWS] = FakeHost(appx=[NEWS]).appx[NEWS]

    def test_nothing_is_back_while_the_app_stays_removed(self):
        code, out, _ = run_cli(["windows", "plan"])
        self.assertNotIn("came back", out)
        code, out, _ = run_cli(["windows", "plan", "--json"])
        self.assertEqual(json.loads(out)["came_back"], [])

    def test_plan_and_scan_show_returned_app(self):
        self.reinstall()
        code, out, err = run_cli(["windows", "plan"])
        self.assertEqual(code, 0, err)
        self.assertIn("1 app came back after Debloat Kit removed it", out)
        self.assertIn(NEWS, out)
        code, out, _ = run_cli(["windows", "plan", "--json"])
        rows = json.loads(out)["came_back"]
        self.assertEqual([row["id"] for row in rows], [NEWS])
        self.assertTrue(rows[0]["removed_at"])
        code, out, _ = run_cli(["windows", "scan"])
        self.assertIn("1 app came back", out)
        code, out, _ = run_cli(["windows", "scan", "--json"])
        self.assertEqual([row["id"] for row in json.loads(out)["came_back"]], [NEWS])

    def test_page_items_mark_returned_app_and_leave_it_unticked(self):
        from debloat.engine.windows import WindowsBackend
        self.reinstall()
        items = {item.id: item for item in WindowsBackend(self.host).items()}
        self.assertTrue(items[NEWS].back)
        self.assertTrue(items[NEWS].removed_at)
        self.assertFalse(items[NEWS].preselected)
        self.assertTrue(items[NEWS].selectable)
        self.assertFalse(items[WEATHER].back)
        self.assertTrue(items[WEATHER].preselected)

    def test_removing_again_adds_a_run_and_keeps_the_first(self):
        from debloat.engine.windows import WindowsBackend
        self.reinstall()
        code, _, err = run_cli(["windows", "apply", "--yes", "--only", NEWS])
        self.assertEqual(code, 0, err)
        self.assertNotIn(NEWS, self.host.appx)
        runs = list_history(WindowsBackend(self.host).target)
        self.assertEqual([[row["id"] for row in run.removed] for run in runs], [[NEWS], [NEWS]])
        self.assertFalse(any(item.back for item in WindowsBackend(self.host).items()))

    def test_restored_app_is_not_back(self):
        code, _, err = run_cli(["windows", "restore", "--all"])
        self.assertEqual(code, 0, err)
        self.reinstall()
        code, out, _ = run_cli(["windows", "plan", "--json"])
        self.assertEqual(json.loads(out)["came_back"], [])


class AndroidCameBackTests(unittest.TestCase):
    def test_scan_and_plan_show_returned_package(self):
        from debloat.engine.android import AndroidBackend
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        phone = FakeAdb(installed={"com.facebook.katana", "com.netflix.mediaclient"})
        with patch.dict(os.environ, DEBLOAT_HOME=home.name), \
                patch("debloat.android.commands.get_adb", return_value=phone):
            state = state_store.load_state()
            key = AndroidBackend(phone, phone.device_list[0]).target.device_id
            bucket = state_store.ensure_bucket(state, "android", key, {})
            bucket["removed"] = [{"package": "com.facebook.katana", "removed_at": "2026-12-01T10:00:00"}]
            state_store.save_state(state)
            for command in ("scan", "plan"):
                code, out, err = run_cli(["android", command])
                self.assertEqual(code, 0, err)
                self.assertIn("1 app came back", out)
                self.assertIn("com.facebook.katana (removed 2026-12-01)", out)
                code, out, err = run_cli(["android", command, "--json"])
                self.assertEqual(json.loads(out)["came_back"],
                                 [{"package": "com.facebook.katana", "removed_at": "2026-12-01T10:00:00"}])

    def test_backend_items_mark_returned_package(self):
        from debloat.engine.android import AndroidBackend
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        with patch.dict(os.environ, DEBLOAT_HOME=home.name):
            phone = FakeAdb(installed={"com.facebook.katana", "com.netflix.mediaclient"})
            backend = AndroidBackend(phone, phone.device_list[0])
            state = state_store.load_state()
            bucket = state_store.ensure_bucket(state, "android", backend.target.device_id, {})
            bucket["removed"] = [{"package": "com.facebook.katana", "removed_at": "2026-12-01T10:00:00"}]
            state_store.save_state(state)
            items = {item.id: item for item in backend.items()}
        self.assertTrue(items["com.facebook.katana"].back)
        self.assertEqual(items["com.facebook.katana"].removed_at, "2026-12-01T10:00:00")
        self.assertFalse(items["com.facebook.katana"].preselected)
        self.assertFalse(items["com.netflix.mediaclient"].back)


if __name__ == "__main__":
    unittest.main()

import json
import os
import tempfile
import unittest
from unittest.mock import patch

from debloat import state
from debloat.engine.lock import BusyError, RunLock
from debloat.windows import ads, commands
from debloat.windows.system import WinHostError
from tests.fakes import FakeHost, run_cli


class WindowsAdsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        env = patch.dict(os.environ, DEBLOAT_HOME=self.temp.name)
        env.start()
        self.addCleanup(env.stop)
        self.host = FakeHost()
        self.items = ads.load_settings()
        self.first = self.items[0]
        self.ref = (self.first.key, self.first.name)

    def record(self):
        return (state.get_bucket(state.load_state(), "windows", "TEST-PC") or {}).get("ads")

    def test_catalog_and_plan(self):
        self.assertEqual(len(self.items), 15)
        self.assertEqual(len({item.id for item in self.items}), 15)
        self.assertTrue(all(item.key.startswith("Software\\Microsoft\\Windows\\CurrentVersion\\") for item in self.items))
        self.host.registry[self.ref] = 0
        rows = ads.plan(self.host)
        self.assertEqual(rows[0].status, "already_off")
        self.assertTrue(all(row.status == "will_change" for row in rows[1:]))
        self.assertIsNone(self.record())

    def test_catalog_rejects_invalid_key_and_duplicate(self):
        from dataclasses import asdict
        from pathlib import Path
        path = Path(self.temp.name) / "catalog.json"
        for items in ([dict(asdict(self.first), key="SYSTEM\\X")], [asdict(self.first)] * 2):
            path.write_text(json.dumps(items))
            with self.assertRaises(ValueError):
                ads.load_settings(path)

    def test_apply_restore_preserves_present_and_absent(self):
        self.host.registry[self.ref] = 1
        rows = ads.apply(self.host)
        self.assertTrue(all(row.status == "changed" for row in rows))
        self.assertEqual(len(self.host.registry), 15)
        first = self.record()
        self.assertEqual(first["previous"][0]["data"], 1)
        self.assertTrue(all(item["off"] == 0 for item in first["previous"]))
        self.assertTrue(all(row.status == "already_off" for row in ads.apply(self.host)))
        self.assertEqual(self.record(), first)
        self.assertTrue(all(row.status == "restored" for row in ads.restore(self.host)))
        self.assertEqual(self.host.registry, {self.ref: 1})
        self.assertIsNone(self.record())

    def test_external_change_is_left_by_apply_and_restore(self):
        ads.apply(self.host)
        self.host.registry[self.ref] = 9
        self.assertEqual(ads.apply(self.host)[0].status, "left")
        self.assertEqual(ads.restore(self.host)[0].status, "left")
        self.assertEqual(self.host.registry, {self.ref: 9})
        self.assertEqual(len(self.record()["previous"]), 1)

    def test_setting_turned_back_on_is_reported_and_reapplied(self):
        self.host.registry[self.ref] = 1
        ads.apply(self.host)
        saved = self.record()
        self.host.registry[self.ref] = 1  # a Windows update puts the original value back
        rows = ads.plan(self.host)
        self.assertEqual(rows[0].status, "reverted")
        self.assertTrue(rows[0].ours)
        self.assertTrue(all(row.status == "already_off" for row in rows[1:]))
        rows = ads.apply(self.host)
        self.assertEqual(rows[0].status, "reapplied")
        self.assertEqual(self.host.registry[self.ref], 0)
        self.assertEqual(self.record(), saved)  # the original value stays saved for undo
        self.assertTrue(all(row.status == "restored" for row in ads.restore(self.host)))
        self.assertEqual(self.host.registry[self.ref], 1)

    def test_deleted_value_counts_as_turned_back_on(self):
        ads.apply(self.host)
        del self.host.registry[self.ref]  # original was absent, and Windows removed the value again
        self.assertEqual(ads.plan(self.host)[0].status, "reverted")
        self.assertEqual(ads.apply(self.host)[0].status, "reapplied")
        self.assertEqual(self.host.registry[self.ref], 0)

    def test_reverted_setting_not_selected_is_kept(self):
        ads.apply(self.host)
        del self.host.registry[self.ref]
        self.assertEqual(ads.apply(self.host, ids=[])[0].status, "reverted")
        self.assertNotIn(self.ref, self.host.registry)

    def test_restore_of_reverted_setting_only_clears_backup(self):
        ads.apply(self.host, ids=[self.first.id])
        del self.host.registry[self.ref]
        row = ads.restore(self.host, ids=[self.first.id])[0]
        self.assertEqual(row.status, "restored")
        self.assertIn("already", row.message)
        self.assertEqual(self.host.registry, {})
        self.assertIsNone(self.record())

    def test_reapply_failure_keeps_backup(self):
        ads.apply(self.host)
        saved = self.record()
        del self.host.registry[self.ref]
        with patch.object(self.host, "set_dword", side_effect=WinHostError("denied")):
            row = ads.apply(self.host)[0]
        self.assertEqual((row.status, row.message), ("failed", "denied"))
        self.assertEqual(self.record(), saved)

    def test_cli_plan_counts_settings_turned_back_on(self):
        ads.apply(self.host)
        del self.host.registry[self.ref]
        with patch.object(commands, "get_host", return_value=self.host):
            code, out, err = run_cli(["windows", "ads", "plan"])
        self.assertEqual(code, 0, err)
        self.assertIn("1 setting was turned back on", out)
        self.assertIn("debloat windows ads apply", out)

    def test_host_failure_continues_and_journal_allows_retry(self):
        real_set = self.host.set_dword
        def fail(key, name, value):
            if (key, name) == self.ref:
                raise WinHostError("write denied")
            real_set(key, name, value)
        with patch.object(self.host, "set_dword", side_effect=fail):
            rows = ads.apply(self.host)
        self.assertEqual(rows[0].status, "failed")
        self.assertTrue(all(row.status == "changed" for row in rows[1:]))
        self.assertEqual(len(self.record()["previous"]), 15)
        ads.restore(self.host)
        self.assertEqual(self.host.registry, {})
        self.assertIsNone(self.record())

    def test_readback_failure_and_restore_retry(self):
        with patch.object(self.host, "set_dword"):
            rows = ads.apply(self.host)
        self.assertTrue(all(row.status == "failed" for row in rows))
        ads.restore(self.host)
        ads.apply(self.host)
        with patch.object(self.host, "delete_value"):
            rows = ads.restore(self.host)
        self.assertTrue(all(row.status == "failed" for row in rows))
        self.assertEqual(len(self.record()["previous"]), 15)
        ads.restore(self.host)
        self.assertEqual(self.host.registry, {})

    def test_state_failure_stops_before_write_and_after_restore(self):
        with patch.object(state, "save_state", side_effect=state.StateError("full")):
            with self.assertRaises(state.StateError):
                ads.apply(self.host)
        self.assertEqual(self.host.registry, {})
        ads.apply(self.host)
        with patch.object(state, "save_state", side_effect=state.StateError("full")):
            with self.assertRaises(state.StateError):
                ads.restore(self.host)
        self.assertEqual(len(self.host.registry), 14)
        self.assertEqual(len(self.record()["previous"]), 15)
        ads.restore(self.host)
        self.assertEqual(self.host.registry, {})

    def test_restore_uses_recorded_off_after_catalog_changes(self):
        ads.apply(self.host)
        with patch.object(ads, "load_settings", return_value=[]):
            self.assertEqual(len(ads.restore(self.host)), 15)
        self.assertEqual(self.host.registry, {})

    def test_after_write_exception_retains_original_and_restore_reports_target(self):
        self.host.registry[self.ref] = 1
        original_set = self.host.set_dword
        def fail_after_write(key, name, value):
            original_set(key, name, value)
            raise WinHostError("lost connection after write")
        with patch.object(self.host, "set_dword", side_effect=fail_after_write):
            self.assertTrue(all(row.status == "failed" for row in ads.apply(self.host)))
        self.assertEqual(self.record()["previous"][0]["data"], 1)
        original_delete = self.host.delete_value
        def fail_after_delete(key, name):
            original_delete(key, name)
            raise WinHostError("lost connection after deletion")
        with patch.object(self.host, "delete_value", side_effect=fail_after_delete):
            rows = ads.restore(self.host)
        self.assertEqual(rows[0].message, "Restored original value 1.")
        self.assertTrue(all(row.status == "failed" for row in rows[1:]))
        self.assertEqual(len(self.record()["previous"]), 14)
        ads.restore(self.host)
        self.assertIsNone(self.record())
        self.assertEqual(self.host.registry, {self.ref: 1})

    def test_lock_before_state_read(self):
        with RunLock(), patch.object(state, "load_state", side_effect=AssertionError("state before lock")):
            for operation in (ads.apply, ads.restore):
                with self.assertRaises(BusyError):
                    operation(self.host)

    def test_cli_json_decline_and_partial_exit(self):
        with patch.object(commands, "get_host", return_value=self.host):
            code, out, err = run_cli(["windows", "ads", "plan", "--json"])
            self.assertEqual(code, 0, err)
            self.assertEqual(len(json.loads(out)["rows"]), 15)
            with patch("builtins.input", return_value="no"):
                code, out, err = run_cli(["windows", "ads", "apply"])
            self.assertEqual(code, 1)
            self.assertEqual(self.host.registry, {})
            code, out, err = run_cli(["windows", "ads", "apply", "--json"])
            self.assertEqual(code, 1)
            self.assertIn("--yes", json.loads(out)["error"])
            with patch.object(self.host, "set_dword", side_effect=WinHostError("denied")):
                code, out, err = run_cli(["windows", "ads", "apply", "--yes", "--json"])
            self.assertEqual(code, 1)
            self.assertTrue(all(row["status"] == "failed" for row in json.loads(out)["results"]))


class WindowsAdsSelectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        env = patch.dict(os.environ, DEBLOAT_HOME=self.temp.name)
        env.start()
        self.addCleanup(env.stop)
        self.host = FakeHost()
        self.items = ads.load_settings()
        self.ids = [item.id for item in self.items]

    def test_apply_only_selected_ids(self):
        rows = ads.apply(self.host, ids=self.ids[:2])
        by_id = {row.setting.id: row.status for row in rows}
        self.assertEqual([by_id[i] for i in self.ids[:2]], ["changed", "changed"])
        self.assertTrue(all(by_id[i] == "kept" for i in self.ids[2:]))
        self.assertEqual(len(self.host.registry), 2)

    def test_apply_empty_selection_changes_nothing(self):
        rows = ads.apply(self.host, ids=[])
        self.assertTrue(all(row.status == "kept" for row in rows))
        self.assertEqual(self.host.registry, {})

    def test_restore_only_selected_ids(self):
        ads.apply(self.host)
        rows = ads.restore(self.host, ids=[self.ids[0]])
        self.assertEqual([(row.setting.id, row.status) for row in rows], [(self.ids[0], "restored")])
        self.assertEqual(len(self.host.registry), 14)
        remaining = [row.setting.id for row in ads.plan(self.host) if row.ours]
        self.assertEqual(remaining, self.ids[1:])

    def test_unknown_id_is_refused_before_any_write(self):
        for operation in (ads.apply, ads.restore):
            with self.assertRaises(ads.AdsError):
                operation(self.host, ids=["no-such-setting"])
        self.assertEqual(self.host.registry, {})

    def test_plan_marks_settings_turned_off_by_us(self):
        self.host.registry[(self.items[1].key, self.items[1].name)] = 0
        ads.apply(self.host, ids=[self.ids[0]])
        rows = {row.setting.id: row for row in ads.plan(self.host)}
        self.assertTrue(rows[self.ids[0]].ours)
        self.assertFalse(rows[self.ids[1]].ours)
        self.assertEqual(rows[self.ids[1]].status, "already_off")
        self.assertIn("ours", ads.rows_json(list(rows.values()))[0])

    def test_cli_only_option(self):
        with patch.object(commands, "get_host", return_value=self.host):
            code, out, err = run_cli(["windows", "ads", "apply", "--yes", "--only", self.ids[0], "--only", self.ids[1]])
            self.assertEqual(code, 0, err)
            self.assertEqual(len(self.host.registry), 2)
            code, out, err = run_cli(["windows", "ads", "restore", "--only", self.ids[0]])
            self.assertEqual(code, 0, err)
            self.assertEqual(len(self.host.registry), 1)
            code, out, err = run_cli(["windows", "ads", "apply", "--yes", "--only", "bogus"])
            self.assertEqual(code, 1)
            self.assertIn("bogus", err)

    def test_unselected_outside_change_does_not_fail_the_apply(self):
        ref = next((item.key, item.name) for item in ads.load_settings() if item.id == self.ids[0])
        ads.apply(self.host, [self.ids[0]])
        self.host.registry[ref] = 7
        rows = {row.setting.id: row.status for row in ads.apply(self.host, [self.ids[1]])}
        self.assertEqual((rows[self.ids[0]], rows[self.ids[1]]), ("kept", "changed"))
        self.assertEqual(self.host.registry[ref], 7)

    def test_selected_outside_change_is_still_reported(self):
        ref = next((item.key, item.name) for item in ads.load_settings() if item.id == self.ids[0])
        ads.apply(self.host, [self.ids[0]])
        self.host.registry[ref] = 7
        for ids in (None, [self.ids[0]]):
            rows = {row.setting.id: row.status for row in ads.apply(self.host, ids)}
            self.assertEqual(rows[self.ids[0]], "left")


class AdsPlanCheckTests(unittest.TestCase):
    """plan --check is for Task Scheduler: only its exit code says that a setting came back."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.host = FakeHost()
        for patcher in (patch.dict(os.environ, DEBLOAT_HOME=temp.name),
                        patch("debloat.windows.commands.get_host", return_value=self.host)):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.first, self.second = ads.load_settings()[:2]
        ads.apply(self.host, [self.first.id, self.second.id])

    def plan(self, *extra):
        from tests.fakes import run_cli
        return run_cli(["windows", "ads", "plan", *extra])

    def turn_back_on(self):
        del self.host.registry[self.first.key, self.first.name]

    def test_passes_while_settings_stay_off(self):
        self.assertEqual(self.plan("--check")[0], 0)

    def test_fails_when_a_setting_came_back_and_changes_nothing(self):
        self.turn_back_on()
        before = dict(self.host.registry)
        code, out, _ = self.plan("--check")
        self.assertEqual(code, 1)
        self.assertIn("1 setting was turned back on", out)
        self.assertEqual(self.host.registry, before)
        self.assertEqual(self.plan()[0], 0)

    def test_checks_only_the_named_settings_and_keeps_json_valid(self):
        import json
        self.turn_back_on()
        self.assertEqual(self.plan("--check", "--only", self.second.id)[0], 0)
        code, out, _ = self.plan("--check", "--json", "--only", self.first.id)
        self.assertEqual((code, json.loads(out)["rows"][0]["status"]), (1, "reverted"))

    def test_completion_offers_check_for_windows_only(self):
        from debloat.completion import _words
        options = _words()
        self.assertIn("--check", options["windows:ads:plan"].split())
        for key in ("windows:ads:apply", "android:ads:plan"):
            self.assertNotIn("--check", options[key].split())

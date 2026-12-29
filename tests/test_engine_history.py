import json
import subprocess
import sys
from unittest.mock import patch

from debloat import state as state_store
from debloat.engine import AndroidBackend, list_history, run_apply, run_restore
from tests.fakes import SAFE_THREE, FakeAdb
from tests.test_engine_run import ROOT, EngineTestCase

KATANA, APPMANAGER = "com.facebook.katana", "com.facebook.appmanager"


class HistoryTests(EngineTestCase):
    def test_unresolved_inventory_is_evidence_only(self):
        _, backend = self.crash("after")
        for inventory, expected in ((None, None), ({APPMANAGER}, False), ({KATANA}, True)):
            run, = list_history(backend.target, inventory)
            self.assertIs(run.unknown[0]["installed"], expected)
            self.assertEqual(run.removed, [])
        self.assertEqual(self.recorded(), [])

    def test_fresh_reader_does_not_replay_or_mix_targets(self):
        self.crash("after")
        before = {p: p.read_bytes() for p in self.home.rglob("*.json")}
        reader = """
import json
from debloat import state
from debloat.engine import AndroidBackend, list_history
from tests.fakes import FakeAdb

inventory = json.loads((state.home_dir() / "inventory").read_text())
adb = FakeAdb(installed=inventory)
backend = AndroidBackend(adb, adb.device_list[0])
run, = list_history(backend.target, backend.installed_ids())
print(json.dumps([run.unknown, adb.uninstall_calls]))
"""
        other = state_store.create_backup("android", "OTHER", {}, "safe", [{"package": APPMANAGER}])
        path = state_store.save_backup(other)
        before[path] = path.read_bytes()
        raw = subprocess.check_output([sys.executable, "-c", reader], cwd=ROOT, timeout=20)
        rows, calls = json.loads(raw)
        self.assertEqual([(r["package"], r["installed"]) for r in rows], [(KATANA, False)])
        self.assertEqual(calls, [])
        self.assertEqual(before, {p: p.read_bytes() for p in self.home.rglob("*.json")})

    def test_malformed_row_does_not_hide_valid_removal(self):
        backend = self.remove([KATANA], "2026-01-01T10:00:00+00:00")
        path = next(state_store.backup_dir().glob("*.json"))
        data = self.backup()
        data["removed"].extend([{}, {"package": []}, "invalid"])
        path.write_text(json.dumps(data), encoding="utf-8")
        state_store.state_path().unlink()
        run, = list_history(backend.target, {APPMANAGER})
        self.assertEqual([r["package"] for r in run.removed], [KATANA])
        self.assertTrue(run.removed[0]["restorable"])

    def crash(self, phase):
        # Persist fake inventory and exit without unwinding the runner or its lock.
        child = """
import json, os, sys
from debloat import state
from debloat.engine import AndroidBackend, run_apply, run_restore
from tests.fakes import FakeAdb, SAFE_THREE

phase, package = sys.argv[1:]
adb = FakeAdb(installed=SAFE_THREE)
backend = AndroidBackend(adb, adb.device_list[0])
state.utc_now = lambda: "2026-01-01T10:00:00+00:00"

def stop(*args):
    (state.home_dir() / "inventory").write_text(json.dumps(sorted(adb.installed)))
    os._exit(42)

if phase == "before":
    backend.remove = stop
elif phase == "after":
    state.save_state = stop
elif phase == "between":
    save = state.save_state
    def persist(data):
        save(data)
        stop()
    state.save_state = persist
result = run_apply(backend, [package], "safe")
if phase == "restore":
    state.save_restored = stop
    run_restore(backend, result.done)
"""
        proc = subprocess.run([sys.executable, "-c", child, phase, KATANA], cwd=ROOT, timeout=20, check=False)
        self.assertEqual(proc.returncode, 42)
        installed = json.loads((self.home / "inventory").read_text())
        return self.phone(FakeAdb(installed=installed, system=SAFE_THREE))[:2]

    def test_retry_preserves_interrupted_plan_in_same_second(self):
        adb, backend = self.crash("after")
        self.assertNotIn(KATANA, adb.installed)
        with patch("debloat.state.utc_now", return_value="2026-01-01T10:00:00+00:00"):
            run_apply(backend, [APPMANAGER], "safe")
        runs = list_history(backend.target, backend.installed_ids())
        self.assertEqual([r["package"] for run in runs for r in run.unknown], [KATANA])
        self.assertEqual([r["package"] for run in runs for r in run.removed], [APPMANAGER])

    def test_exit_before_removal_does_not_replay(self):
        adb, backend = self.crash("before")
        runs = list_history(backend.target, backend.installed_ids())
        self.assertEqual([r["package"] for r in runs[0].unknown], [KATANA])
        self.assertIn(KATANA, adb.installed)
        self.assertEqual(self.recorded(), [])

    def test_exit_between_writes_keeps_restore_available(self):
        _, backend = self.crash("between")
        runs = list_history(backend.target, backend.installed_ids())
        self.assertEqual([r["package"] for run in runs for r in run.removed if r["restorable"]], [KATANA])

    def test_exit_during_restore_retries_without_reinstall(self):
        adb, backend = self.crash("restore")
        self.assertEqual(self.recorded(), [KATANA])
        with patch.object(adb, "install_existing") as install:
            result = run_restore(backend, [{"package": KATANA}])
            install.assert_not_called()
        self.assertEqual(result.done[0]["status"], "already_installed")
        self.assertEqual(self.recorded(), [])

    def remove(self, packages, when):
        adb = FakeAdb(installed=SAFE_THREE)
        backend = AndroidBackend(adb, adb.device_list[0])
        with patch("debloat.state.utc_now", return_value=when):
            run_apply(backend, packages, "safe")
        return backend

    def test_newest_first_and_restorable(self):
        backend = self.remove([KATANA, APPMANAGER], "2026-01-01T10:00:00+00:00")
        self.remove([KATANA], "2026-01-02T10:00:00+00:00")
        runs = list_history(backend.target)
        self.assertEqual([run.created_at[:10] for run in runs], ["2026-01-02", "2026-01-01"])
        self.assertEqual([(row["package"], row["restorable"]) for row in runs[0].removed], [(KATANA, True)])
        self.assertEqual({row["package"]: row["restorable"] for row in runs[1].removed}, {KATANA: False, APPMANAGER: True})

    def test_restored_app_is_not_restorable(self):
        self.remove([KATANA], "2026-01-01T10:00:00+00:00")
        adb = FakeAdb()
        backend = AndroidBackend(adb, adb.device_list[0])
        run_restore(backend, [{"package": KATANA}])
        self.assertFalse(list_history(backend.target)[0].removed[0]["restorable"])

    def test_skips_other_devices_and_damaged_files(self):
        backend = self.remove([KATANA], "2026-01-01T10:00:00+00:00")
        folder = state_store.backup_dir()
        other = state_store.create_backup("android", "OTHER", {}, "safe", [])
        # A misleading filename: only the contents decide which device a backup belongs to.
        (folder / "backup-android-SERIAL1-copy.json").write_text(json.dumps(other), encoding="utf-8")
        (folder / "broken.json").write_text("{not json", encoding="utf-8")
        (folder / "binary.json").write_bytes(b"\xff\xfe\x00")
        (folder / "list.json").write_text("[]", encoding="utf-8")
        mine = {"platform": "android", "device_id": "SERIAL1"}
        (folder / "wrong-types.json").write_text(json.dumps({**mine, "removed": "oops"}), encoding="utf-8")
        (folder / "wrong-rows.json").write_text(json.dumps({**mine, "removed": ["oops"]}), encoding="utf-8")
        self.assertEqual(len(list_history(backend.target)), 1)

    def test_old_backup_without_not_attempted(self):
        backend = self.remove([KATANA], "2026-01-01T10:00:00+00:00")
        path = next(state_store.backup_dir().glob("*.json"))
        data = json.loads(path.read_text(encoding="utf-8"))
        del data["not_attempted"]
        path.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(list_history(backend.target)[0].not_attempted, [])

    def test_killed_run_shows_unknown_apps(self):
        """A run that was cut off never recorded what happened to its remaining apps."""
        backend = self.remove([KATANA, APPMANAGER], "2026-01-01T10:00:00+00:00")
        path = next(state_store.backup_dir().glob("*.json"))
        data = json.loads(path.read_text(encoding="utf-8"))
        data["removed"] = [row for row in data["removed"] if row["package"] == KATANA]
        path.write_text(json.dumps(data), encoding="utf-8")
        state = state_store.load_state()
        bucket = state_store.get_bucket(state, "android", "SERIAL1")
        bucket["removed"] = [row for row in bucket["removed"] if row["package"] == KATANA]
        state_store.save_state(state)
        runs = list_history(backend.target)
        self.assertEqual(len(runs), 1)
        self.assertEqual([row["package"] for row in runs[0].unknown], [APPMANAGER])

    def test_complete_run_has_no_unknown_apps(self):
        backend = self.remove([KATANA], "2026-01-01T10:00:00+00:00")
        self.assertEqual(list_history(backend.target)[0].unknown, [])

    def test_damaged_state_still_lists_runs(self):
        backend = self.remove([KATANA], "2026-01-01T10:00:00+00:00")
        state_store.state_path().write_text("{broken", encoding="utf-8")
        runs = list_history(backend.target)
        self.assertEqual([row["restorable"] for row in runs[0].removed], [False])

    def test_removal_without_backup_is_still_restorable(self):
        backend = self.remove([KATANA], "2026-01-01T10:00:00+00:00")
        self.remove([APPMANAGER], "2026-01-02T10:00:00+00:00")
        for path in state_store.backup_dir().glob("*.json"):
            if KATANA in path.read_text(encoding="utf-8"):
                path.write_text("{broken", encoding="utf-8")
        runs = list_history(backend.target)
        found = {row["package"]: row["restorable"] for run in runs for row in run.removed}
        self.assertEqual(found, {KATANA: True, APPMANAGER: True})
        self.assertEqual(runs[-1].created_at, "")

    def test_failed_apps_have_names(self):
        adb = FakeAdb(installed=SAFE_THREE, uninstall_fail={KATANA})
        backend = AndroidBackend(adb, adb.device_list[0])
        run_apply(backend, [KATANA], "safe")
        self.assertEqual(list_history(backend.target)[0].failed[0]["name"], "Facebook")

    def test_no_history(self):
        adb = FakeAdb()
        self.assertEqual(list_history(AndroidBackend(adb, adb.device_list[0]).target), [])

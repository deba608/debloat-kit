import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from debloat import state as state_store
from debloat.engine import AndroidBackend, BusyError, RunInterrupted, RunLock, WindowsBackend, run_apply
from debloat.windows.system import Win32App
from tests.fakes import SAFE_THREE, FakeAdb, FakeHost

ROOT = Path(__file__).parent.parent


class EngineTestCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        env = patch.dict(os.environ, {"DEBLOAT_HOME": tmp.name})
        env.start()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(env.stop)
        self.home = Path(tmp.name)
        self.events = []

    def phone(self, adb=None, **kwargs):
        """Return (adb, backend, items) for three removable packages."""
        adb = adb or FakeAdb(installed=SAFE_THREE, **kwargs)
        backend = AndroidBackend(adb, adb.device_list[0])
        return adb, backend, [item for item in backend.items() if item.selectable]

    def recorded(self, key="android:SERIAL1"):
        bucket = state_store.load_state()["devices"].get(key, {"removed": []})
        return [row.get("package") or row["id"] for row in bucket["removed"]]

    def backup(self):
        return json.loads(next((self.home / "backups").glob("*.json")).read_text(encoding="utf-8"))


class ApplyTests(EngineTestCase):
    def test_event_order(self):
        _, backend, items = self.phone()
        result = run_apply(backend, items[:2], "safe", self.events.append)
        first, second = items[0].id, items[1].id
        self.assertEqual(
            [(event.type, event.index, event.app_id, event.status) for event in self.events],
            [
                ("started", -1, "", ""),
                ("app_started", 0, first, ""),
                ("app_done", 0, first, "removed"),
                ("app_started", 1, second, ""),
                ("app_done", 1, second, "removed"),
                ("finished", -1, "", ""),
            ],
        )
        self.assertTrue(all(event.total == 2 for event in self.events))
        self.assertEqual([row["package"] for row in result.done], [first, second])
        self.assertEqual((result.stopped, result.backup_path.exists()), ("", True))
        self.assertEqual(self.recorded(), [first, second])

    def test_windows_records(self):
        backend = WindowsBackend(FakeHost(appx=["Microsoft.BingNews"], win32=[Win32App("Dropbox")]))
        run_apply(backend, backend.items(), "advanced")
        self.assertCountEqual(self.recorded("windows:TEST-PC"), ["Microsoft.BingNews", "Dropbox.Dropbox"])
        self.assertEqual(self.backup()["profile"], "advanced")

    def test_stop_after_current_app(self):
        adb, backend, items = self.phone()
        result = run_apply(backend, items, "safe", should_stop=lambda: bool(adb.uninstall_calls))
        self.assertEqual((len(result.done), len(result.not_attempted), result.stopped), (1, 2, "user"))
        self.assertEqual(self.backup()["not_attempted"], result.not_attempted)

    def test_stop_during_last_app_is_a_normal_finish(self):
        _, backend, items = self.phone()
        result = run_apply(backend, items[:1], "safe", should_stop=lambda: True)
        self.assertEqual((len(result.done), result.not_attempted, result.stopped), (1, [], ""))

    def test_disconnect_stops(self):
        adb, backend, items = self.phone()
        adb.disconnect_on = items[0].id
        result = run_apply(backend, items, "safe")
        self.assertEqual(
            (len(result.failed), len(result.not_attempted), result.stopped, len(adb.uninstall_calls)),
            (1, 2, "disconnected", 1),
        )
        self.assertIn("status unknown", result.failed[0]["error"])

    def test_interrupt_records_then_raises(self):
        adb, backend, items = self.phone()
        adb.uninstall_raise = {items[0].id: KeyboardInterrupt()}
        with self.assertRaises(KeyboardInterrupt) as caught:
            run_apply(backend, items, "safe")
        self.assertIsInstance(caught.exception, RunInterrupted)
        self.assertEqual(caught.exception.result.stopped, "interrupted")
        self.assertEqual(self.backup()["failed"][0]["package"], items[0].id)
        self.assertEqual(len(self.backup()["not_attempted"]), 2)

    def test_interrupt_during_check_is_recorded(self):
        for method in ("installed_packages", "devices"):
            with self.subTest(method), tempfile.TemporaryDirectory() as home:
                with patch.dict(os.environ, {"DEBLOAT_HOME": home}):
                    adb, backend, items = self.phone(uninstall_fail=SAFE_THREE)
                    with patch.object(adb, method, side_effect=KeyboardInterrupt), self.assertRaises(RunInterrupted):
                        run_apply(backend, items, "safe")
                    saved = json.loads(next((Path(home) / "backups").glob("*.json")).read_text(encoding="utf-8"))
                self.assertEqual((len(saved["failed"]), len(saved["not_attempted"])), (1, 2))

    def test_returned_failure_but_gone(self):
        class GoneAdb(FakeAdb):
            def uninstall_user(self, serial, package):
                self.installed.discard(package)
                return False, "Failure [not installed for 0]"

        _, backend, items = self.phone(GoneAdb(installed=SAFE_THREE))
        result = run_apply(backend, items[:1], "safe", self.events.append)
        self.assertEqual((len(result.done), result.failed), (1, []))
        self.assertEqual(self.events[2].status, "removed")

    def test_listener_error_keeps_record(self):
        def listener(event):
            if event.type == "app_done":
                raise RuntimeError("page closed")

        adb, backend, items = self.phone()
        with self.assertRaises(RuntimeError):
            run_apply(backend, items, "safe", listener)
        self.assertEqual(self.recorded(), [items[0].id])
        self.assertEqual(self.backup()["removed"][0]["package"], items[0].id)
        self.assertEqual(adb.uninstall_calls, [items[0].id])

    def test_state_error_stops_run(self):
        adb, backend, items = self.phone()
        with patch("debloat.state.save_state", side_effect=state_store.StateError("disk full")):
            with self.assertRaises(state_store.StateError):
                run_apply(backend, items, "safe")
        self.assertEqual(len(adb.uninstall_calls), 1)
        self.assertEqual(len(self.backup()["removed"]), 1)


class LockTests(EngineTestCase):
    def test_second_run_is_busy(self):
        adb, backend, items = self.phone()
        with RunLock(), self.assertRaises(BusyError) as caught:
            run_apply(backend, items, "safe")
        self.assertEqual(
            str(caught.exception),
            "Another Debloat Kit removal or restore is running. Wait for it to finish, then try again.",
        )
        self.assertEqual(adb.uninstall_calls, [])
        run_apply(backend, items, "safe")
        with RunLock():
            pass

    def test_lock_released_when_process_dies(self):
        script = (
            "import time\nfrom debloat.engine import RunLock\n"
            "with RunLock():\n    print('held', flush=True)\n    time.sleep(60)\n"
        )
        child = subprocess.Popen([sys.executable, "-c", script], cwd=ROOT, stdout=subprocess.PIPE, text=True)
        try:
            self.assertEqual(child.stdout.readline().strip(), "held")
            with self.assertRaises(BusyError), RunLock():
                pass
        finally:
            child.kill()
            child.wait()
            child.stdout.close()
        with RunLock():
            pass


if __name__ == "__main__":
    unittest.main()

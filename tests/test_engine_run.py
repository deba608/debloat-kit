import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from debloat import state as state_store
from debloat.android.adb import AdbError
from debloat.engine import (
    AndroidBackend,
    BusyError,
    RunInterrupted,
    RunLock,
    SelectionError,
    WindowsBackend,
    run_apply,
    run_restore,
)
from debloat.windows.system import Win32App, WinHostError
from tests.fakes import SAFE_THREE, FakeAdb, FakeHost

ROOT = Path(__file__).parent.parent


def ids(items):
    return [item.id for item in items]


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
        result = run_apply(backend, ids(items[:2]), "safe", self.events.append)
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
        run_apply(backend, ids(backend.items()), "advanced")
        self.assertCountEqual(self.recorded("windows:TEST-PC"), ["Microsoft.BingNews", "Dropbox.Dropbox"])
        self.assertEqual(self.backup()["profile"], "advanced")

    def test_stop_after_current_app(self):
        adb, backend, items = self.phone()
        result = run_apply(backend, ids(items), "safe", should_stop=lambda: bool(adb.uninstall_calls))
        self.assertEqual((len(result.done), len(result.not_attempted), result.stopped), (1, 2, "user"))
        self.assertEqual(self.backup()["not_attempted"], result.not_attempted)

    def test_stop_during_last_app_is_a_normal_finish(self):
        _, backend, items = self.phone()
        result = run_apply(backend, ids(items[:1]), "safe", should_stop=lambda: True)
        self.assertEqual((len(result.done), result.not_attempted, result.stopped), (1, [], ""))

    def test_disconnect_stops(self):
        adb, backend, items = self.phone()
        adb.disconnect_on = items[0].id
        result = run_apply(backend, ids(items), "safe")
        self.assertEqual(
            (len(result.failed), len(result.not_attempted), result.stopped, len(adb.uninstall_calls)),
            (1, 2, "disconnected", 1),
        )
        self.assertIn("status unknown", result.failed[0]["error"])

    def test_interrupt_records_then_raises(self):
        adb, backend, items = self.phone()
        adb.uninstall_raise = {items[0].id: KeyboardInterrupt()}
        with self.assertRaises(KeyboardInterrupt) as caught:
            run_apply(backend, ids(items), "safe")
        self.assertIsInstance(caught.exception, RunInterrupted)
        self.assertEqual(caught.exception.result.stopped, "interrupted")
        self.assertEqual(self.backup()["failed"][0]["package"], items[0].id)
        self.assertEqual(len(self.backup()["not_attempted"]), 2)

    def test_interrupt_during_check_is_recorded(self):
        for method in ("installed_packages", "devices"):
            with self.subTest(method), tempfile.TemporaryDirectory() as home:
                with patch.dict(os.environ, {"DEBLOAT_HOME": home}):
                    adb, backend, items = self.phone(uninstall_fail=SAFE_THREE)
                    real = getattr(adb, method)

                    def interrupt(*args):
                        if adb.uninstall_calls:
                            raise KeyboardInterrupt
                        return real(*args)

                    with patch.object(adb, method, interrupt), self.assertRaises(RunInterrupted):
                        run_apply(backend, ids(items), "safe")
                    saved = json.loads(next((Path(home) / "backups").glob("*.json")).read_text(encoding="utf-8"))
                self.assertEqual((len(saved["failed"]), len(saved["not_attempted"])), (1, 2))

    def test_returned_failure_but_gone(self):
        class GoneAdb(FakeAdb):
            def uninstall_user(self, serial, package):
                self.installed.discard(package)
                return False, "Failure [not installed for 0]"

        _, backend, items = self.phone(GoneAdb(installed=SAFE_THREE))
        result = run_apply(backend, ids(items[:1]), "safe", self.events.append)
        self.assertEqual((len(result.done), result.failed), (1, []))
        self.assertEqual(self.events[2].status, "removed")

    def test_listener_error_keeps_record(self):
        def listener(event):
            if event.type == "app_done":
                raise RuntimeError("page closed")

        adb, backend, items = self.phone()
        with self.assertRaises(RuntimeError):
            run_apply(backend, ids(items), "safe", listener)
        self.assertEqual(self.recorded(), [items[0].id])
        self.assertEqual(self.backup()["removed"][0]["package"], items[0].id)
        self.assertEqual(adb.uninstall_calls, [items[0].id])

    def test_state_error_stops_run(self):
        adb, backend, items = self.phone()
        with patch("debloat.state.save_state", side_effect=state_store.StateError("disk full")):
            with self.assertRaises(state_store.StateError) as caught:
                run_apply(backend, ids(items), "safe", self.events.append)
        self.assertEqual(len(adb.uninstall_calls), 1)
        self.assertEqual(len(self.backup()["removed"]), 1)
        self.assertEqual(len(self.backup()["not_attempted"]), 2)
        # The user must still learn that the app is gone.
        self.assertEqual((self.events[-1].type, self.events[-1].status), ("app_done", "removed"))
        self.assertEqual([row["package"] for row in caught.exception.result.done], [items[0].id])

    def test_rejects_empty_locked_and_stale_selection(self):
        adb, backend, items = self.phone(FakeAdb(installed=SAFE_THREE | {"com.google.android.gms"}))
        selected = ids(items)
        for bad in ([], [*selected, "com.google.android.gms"]):
            with self.subTest(bad), self.assertRaises(SelectionError):
                run_apply(backend, bad, "safe")
        adb.installed.discard(selected[0])  # another run removed it after the review
        with self.assertRaises(SelectionError) as caught:
            run_apply(backend, selected, "safe")
        self.assertEqual(caught.exception.ids, selected[:1])
        self.assertEqual((adb.uninstall_calls, self.recorded()), ([], []))
        self.assertFalse((self.home / "backups").exists())

    def test_runs_in_background_thread(self):
        _, backend, items = self.phone()
        thread = threading.Thread(target=run_apply, args=(backend, ids(items), "safe", self.events.append))
        thread.start()
        thread.join(10)
        self.assertEqual(self.events[-1].type, "finished")
        self.assertCountEqual(self.recorded(), SAFE_THREE)


class RestoreTests(EngineTestCase):
    def removed_phone(self, **kwargs):
        """Remove three packages, then return (adb, backend, records) for an empty phone."""
        _, backend, items = self.phone()
        records = run_apply(backend, ids(items), "safe").done
        adb = FakeAdb(**kwargs)
        return adb, AndroidBackend(adb, adb.device_list[0]), records

    def removed_pc(self, host):
        before = WindowsBackend(FakeHost(appx=["Microsoft.BingNews", "Microsoft.GetHelp"], win32=[Win32App("Dropbox")]))
        records = run_apply(before, ids(before.items()), "safe").done
        return WindowsBackend(host), records

    def test_restored(self):
        adb, backend, records = self.removed_phone()
        result = run_restore(backend, records, self.events.append)
        self.assertEqual([row["status"] for row in result.done], ["restored"] * 3)
        self.assertEqual((adb.installed, self.recorded()), (SAFE_THREE, []))
        self.assertEqual([event.type for event in self.events], ["started"] + ["app_started", "app_done"] * 3 + ["finished"])

    def test_unverified_android_reinstall_retains_record(self):
        adb, backend, records = self.removed_phone()
        with patch.object(adb, "install_existing", return_value=(True, "Success")):
            result = run_restore(backend, records[:1])
        self.assertFalse(result.done)
        self.assertIn("user 0", result.failed[0]["error"])
        self.assertIn(records[0]["package"], self.recorded())

    def test_failed_readback_is_uncertain_after_successful_install(self):
        adb, backend, records = self.removed_phone()
        with patch.object(adb, "installed_packages", side_effect=[set(), AdbError("timeout")]):
            result = run_restore(backend, records[:1])
        self.assertEqual(result.failed[0]["status"], "uncertain")
        self.assertIn(records[0]["package"], self.recorded())

    def test_already_installed(self):
        adb, backend, records = self.removed_phone(installed=SAFE_THREE)
        result = run_restore(backend, records)
        self.assertEqual([row["status"] for row in result.done], ["already_installed"] * 3)
        self.assertEqual((adb.install_calls, self.recorded()), ([], []))

    def test_windows_statuses(self):
        backend, records = self.removed_pc(FakeHost(install_fail={"Dropbox.Dropbox"}))
        result = run_restore(backend, [*records, {"kind": "other", "id": "X"}], self.events.append)
        self.assertEqual([(row["id"], row["status"]) for row in result.done], [("Microsoft.BingNews", "restored")])
        failed = {row["id"]: row for row in result.failed}
        self.assertEqual(failed["Microsoft.GetHelp"]["status"], "manual")
        self.assertEqual(failed["Microsoft.GetHelp"]["link"], "https://apps.microsoft.com/search?query=Get+Help")
        self.assertIn("No Microsoft Store product ID", failed["Microsoft.GetHelp"]["error"])
        self.assertEqual((failed["Dropbox.Dropbox"]["status"], failed["Dropbox.Dropbox"]["link"]), ("manual", ""))
        self.assertEqual(failed["X"]["status"], "failed")
        links = [event.link for event in self.events if event.app_id == "Microsoft.GetHelp" and event.type == "app_done"]
        self.assertEqual(links, ["https://apps.microsoft.com/search?query=Get+Help"])
        self.assertCountEqual(self.recorded("windows:TEST-PC"), ["Microsoft.GetHelp", "Dropbox.Dropbox"])

    def test_timeout_then_continue(self):
        adb, backend, records = self.removed_phone()
        adb.install_raise = {records[0]["package"]: AdbError("ADB command timed out")}
        result = run_restore(backend, records)
        self.assertEqual((len(result.done), result.failed[0]["error"]), (2, "ADB command timed out"))
        self.assertEqual(self.recorded(), [records[0]["package"]])

        backend, records = self.removed_pc(FakeHost(install_raise={"9WZDNCRFHVFW": WinHostError("Command timed out")}))
        result = run_restore(backend, records)
        self.assertIn("Dropbox.Dropbox", [row["id"] for row in result.done])

    def test_disconnect_and_stop(self):
        adb, backend, records = self.removed_phone()
        adb.disconnect_on = records[0]["package"]
        result = run_restore(backend, records)
        self.assertEqual((len(result.failed), len(result.not_attempted), result.stopped), (1, 2, "disconnected"))

        adb, backend, records = self.removed_phone()
        result = run_restore(backend, records, should_stop=lambda: True)
        self.assertEqual((len(result.done), len(result.not_attempted), result.stopped), (1, 2, "user"))

    def test_interrupt_keeps_earlier_restores(self):
        adb, backend, records = self.removed_phone()
        adb.install_raise = {records[1]["package"]: KeyboardInterrupt()}
        with self.assertRaises(RunInterrupted) as caught:
            run_restore(backend, records)
        self.assertEqual(self.recorded(), [row["package"] for row in records[1:]])
        self.assertEqual(len(caught.exception.result.not_attempted), 1)

    def test_save_failure_still_reports_restored_app(self):
        _, backend, records = self.removed_phone()
        with patch("debloat.state.save_state", side_effect=state_store.StateError("disk full")):
            with self.assertRaises(state_store.StateError) as caught:
                run_restore(backend, records, self.events.append)
        self.assertEqual((self.events[-1].type, self.events[-1].status), ("app_done", "restored"))
        result = caught.exception.result
        self.assertEqual((len(result.done), len(result.not_attempted)), (1, 2))

    def test_restore_is_busy(self):
        adb, backend, records = self.removed_phone()
        with RunLock(), self.assertRaises(BusyError):
            run_restore(backend, records)
        self.assertEqual(adb.install_calls, [])


class LockTests(EngineTestCase):
    def test_second_run_is_busy(self):
        adb, backend, items = self.phone()
        with RunLock(), self.assertRaises(BusyError) as caught:
            run_apply(backend, ids(items), "safe")
        self.assertEqual(
            str(caught.exception),
            "Another Debloat Kit removal or restore is running. Wait for it to finish, then try again.",
        )
        self.assertEqual(adb.uninstall_calls, [])
        run_apply(backend, ids(items), "safe")
        with RunLock():
            pass

    def test_lock_released_when_process_dies(self):
        script = (
            "import sys, time\nfrom pathlib import Path\nfrom debloat.engine import RunLock\n"
            "with RunLock():\n    Path(sys.argv[1]).touch()\n    time.sleep(60)\n"
        )
        ready = self.home / "held"
        child = subprocess.Popen([sys.executable, "-c", script, str(ready)], cwd=ROOT)
        try:
            deadline = time.monotonic() + 10
            while not ready.exists():
                if child.poll() is not None or time.monotonic() >= deadline:
                    self.fail(f"Lock holder never signalled readiness (exit={child.returncode})")
                time.sleep(0.01)
            with self.assertRaises(BusyError), RunLock():
                pass
        finally:
            child.kill()
            child.wait(timeout=5)
        # Windows can report a busy byte-range lock briefly after process exit.
        deadline = time.monotonic() + 2
        while True:
            try:
                with RunLock():
                    return
            except BusyError:
                if time.monotonic() >= deadline:
                    self.fail(f"Lock still held after child exit (exit={child.returncode})")
                time.sleep(0.01)


class BlockedToolTests(EngineTestCase):
    def test_denied_powershell_is_recorded_as_a_failure(self):
        """Windows can refuse to start a tool. That must not abort the run without an outcome."""
        from debloat.windows.system import WindowsHost

        host = FakeHost(appx=["Microsoft.BingNews", "Clipchamp.Clipchamp"])
        real = WindowsHost(powershell=sys.executable, winget=sys.executable)
        host.remove_appx = real.remove_appx
        with patch.object(WindowsHost, "is_windows", True), \
                patch("debloat.windows.system.subprocess.run", side_effect=PermissionError(13, "Access is denied")):
            result = run_apply(WindowsBackend(host), ["Microsoft.BingNews", "Clipchamp.Clipchamp"], "safe")
        self.assertEqual(len(result.failed), 2)
        self.assertIn("Access is denied", result.failed[0]["error"])


if __name__ == "__main__":
    unittest.main()

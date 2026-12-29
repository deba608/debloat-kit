import os
import tempfile
import unittest
from pathlib import Path
from subprocess import CompletedProcess
from types import SimpleNamespace
from unittest.mock import patch

from debloat.android import guided, pending
from debloat.android.adb import Device
from debloat.android.local import LocalAdb
from debloat.engine import AndroidBackend, list_history
from tests.fakes import FakeAdb

APPS = {"com.glance.internet", "com.facebook.appmanager"}


class Phone(FakeAdb):
    """Fake phone answering shell commands; restores and reboot requests are recorded."""

    def __init__(self, reboot_exit=0):
        super().__init__(installed=APPS)
        self.commands = []
        self.reboot_exit = reboot_exit
        self.boot = "boot-1"

    def shell(self, serial, cmd, check=False):
        self.commands.append(cmd)
        if cmd == "cat /proc/sys/kernel/random/boot_id":
            return CompletedProcess([], 0, self.boot, "")
        if cmd.startswith("cmd package install-existing"):
            package = cmd.split()[-1]
            self.installed.add(package)
            return CompletedProcess([], 0, f"Package {package} installed for user: 0", "")
        return super().shell(serial, cmd, check)


class Bridge:
    def __init__(self, phone):
        self.phone = phone

    def ready(self):
        return True

    def exec(self, command, timeout_ms):
        if command == "svc power reboot":
            self.phone.commands.append(command)
            if not self.phone.reboot_exit:
                self.phone.boot = "boot-2"
            return SimpleNamespace(exitCode=self.phone.reboot_exit, stdout="", stderr="")
        result = self.phone.shell("local", command)
        return SimpleNamespace(exitCode=result.returncode, stdout=result.stdout, stderr=result.stderr)


class GuidedPhoneTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = temp.name
        for patcher in (patch("debloat.android.guided.load_uad", return_value={}),
                        patch.dict(os.environ, {"DEBLOAT_HOME": temp.name})):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.phone = Phone()
        self.adb = LocalAdb(Bridge(self.phone))
        self.device = Device("local", "device", "samsung", "SM-G991B", "14")
        self.pages = []

    def send(self, run, reply=None):
        page = next(run) if reply is None else run.send(reply)
        self.pages.append(page)
        return page

    def start_round(self, package="com.glance.internet"):
        folder = Path(self.home) / "session"
        folder.mkdir(exist_ok=True)
        run = guided.workflow(self.adb, self.device, folder)
        self.send(run)
        self.assertEqual(self.send(run, package)["kind"], "confirm")
        page = self.send(run, "apply")
        self.assertEqual(page["kind"], "restart")
        return run

    def finish(self, run, reply):
        with self.assertRaises(StopIteration) as end:
            run.send(reply)
        return str(end.exception.value)

    def resume(self):
        saved = pending.load()
        self.assertIsNotNone(saved)
        run = guided.resume(self.adb, self.device, saved)
        page = self.send(run)
        self.assertEqual(page["kind"], "health")
        return run

    def test_pending_saved_before_restart_prompt(self):
        self.start_round()
        saved = pending.load()
        self.assertIsNotNone(saved)
        self.assertIn("com.glance.internet", {row["package"] for row in saved["successes"]})

    def test_restart_reboots_once_and_stops(self):
        run = self.start_round()
        self.assertEqual(self.finish(run, "restart"), guided.RESTARTING)
        self.assertEqual(self.phone.commands.count("svc power reboot"), 1)
        self.assertIsNotNone(pending.load())

    def test_reboot_failure_keeps_pending(self):
        self.phone.reboot_exit = 1
        run = self.start_round()
        self.assertEqual(self.finish(run, "restart"), guided.REBOOT_FAILED)
        self.assertIsNotNone(pending.load())

    def test_stop_keeps_pending(self):
        run = self.start_round()
        self.assertEqual(self.finish(run, "stop"), guided.PHONE_LATER)
        self.assertIsNotNone(pending.load())

    def test_resume_ok_clears_pending(self):
        run = self.start_round()
        self.finish(run, "restart")
        run = self.resume()
        text = self.finish(run, "ok")
        self.assertIn(guided.PHONE_DONE, text)
        self.assertIsNone(pending.load())

    def test_resume_undo_restores_every_round(self):
        run = self.start_round()
        self.assertEqual(self.send(run, "more")["kind"], "review")
        self.assertEqual(self.send(run, "com.facebook.appmanager")["kind"], "confirm")
        self.assertEqual(self.send(run, "apply")["waiting"], 1)
        self.finish(run, "restart")
        run = self.resume()
        self.assertIn("Restart your phone", self.finish(run, "undo"))
        restored = {c.split()[-1] for c in self.phone.commands if c.startswith("cmd package install-existing")}
        self.assertEqual(restored, APPS)
        self.assertIsNone(pending.load())

    def test_resume_undo_tier_restarts_again(self):
        run = self.start_round()
        self.finish(run, "restart")
        run = self.resume()
        self.assertEqual(self.finish(run, "undo tier"), guided.RESTARTING)
        self.assertEqual(self.phone.commands.count("svc power reboot"), 2)
        self.assertEqual(pending.load()["restored"], ["com.glance.internet"])

    def test_failure_after_boot_still_asks_the_check(self):
        run = self.start_round()
        self.finish(run, "restart")
        with patch("debloat.android.actions.Actions.after_boot",
                   side_effect=guided.AdbError("Unexpected standby bucket")):
            run = self.resume()
            self.assertIn(guided.PHONE_DONE, self.finish(run, "ok"))
        self.assertIsNone(pending.load())

    def test_unusable_saved_check_is_set_aside(self):
        run = self.start_round()
        self.finish(run, "stop")
        saved = pending.load()
        del saved["info"]["sdk"]
        run = guided.resume(self.adb, self.device, saved)
        with self.assertRaises(StopIteration) as end:
            next(run)
        self.assertIn("could not be read", str(end.exception.value))
        self.assertIsNone(pending.load())
        self.assertTrue(pending.pending_path().with_name("pending.bad.json").exists())

    def test_saved_check_leaves_out_the_uad_list(self):
        self.start_round()
        self.assertNotIn("uad", pending.load()["info"])

    def test_exit_after_phone_change_keeps_outcome_unresolved(self):
        with patch.object(guided.Actions, "log", side_effect=SystemExit):
            with self.assertRaises(SystemExit):
                self.start_round()
        self.assertNotIn("com.glance.internet", self.phone.installed)
        target = AndroidBackend(self.adb, self.device).target
        run, = list_history(target)
        self.assertEqual([r["package"] for r in run.unknown], ["com.glance.internet"])
        self.assertEqual(run.not_attempted, [])
        self.assertEqual(run.removed, [])

    def test_completed_disable_is_neither_unknown_nor_removed(self):
        row = dict(package="com.glance.internet", name="Glance", group="A1", action="disable")
        success, _, _ = guided.history(self.device, [row])
        success(row)
        run, = list_history(AndroidBackend(self.adb, self.device).target)
        self.assertEqual([r["action"] for r in run.changed], ["disable"])
        self.assertFalse(run.unknown or run.removed or run.not_attempted)

    def test_undo_saved_before_the_app_is_recorded(self):
        def killed(*row):
            raise KeyboardInterrupt
        with patch("debloat.android.guided.history", return_value=(killed, lambda *a: None, lambda *a: None)):
            with self.assertRaises(KeyboardInterrupt):
                self.start_round()
        self.assertIn("com.glance.internet", [package for package, _ in pending.load()["undo"]])

    def test_check_without_restart_offers_restart_first(self):
        run = self.start_round()
        self.finish(run, "stop")
        run = guided.resume(self.adb, self.device, pending.load())
        page = self.send(run)
        self.assertEqual((page["kind"], page["choices"]), ("restart", ["restart", "check"]))
        self.assertEqual(self.send(run, "check")["kind"], "health")

    def test_restart_from_resume_reboots(self):
        run = self.start_round()
        self.finish(run, "stop")
        run = guided.resume(self.adb, self.device, pending.load())
        self.send(run)
        self.assertEqual(self.finish(run, "restart"), guided.RESTARTING)
        self.assertEqual(self.phone.commands.count("svc power reboot"), 1)
        self.assertIsNotNone(pending.load())

    def test_phone_status_unknown_text_has_no_cable(self):
        from debloat.android.actions import Actions
        actions = Actions(self.adb, self.device, Path(self.home), dict(sdk=34))
        self.assertNotIn("disconnected", actions.lost.lower())

    def test_phone_prompts_have_no_pc_text(self):
        run = self.start_round()
        self.finish(run, "restart")
        run = self.resume()
        texts = [page.get("text", "") for page in self.pages] + [self.finish(run, "ok")]
        for text in texts:
            for word in ("USB", "rollback.", "Session files", "Rollback files", self.home):
                self.assertNotIn(word, text)

    def test_screens_never_tap_on_phone(self):
        self.device = Device("local", "device", "vivo", "V2", "14")
        run = self.start_round()
        self.finish(run, "restart")
        run = self.resume()
        self.finish(run, "ok")
        self.assertFalse([c for c in self.phone.commands if c.startswith(("input tap", "uiautomator"))])


if __name__ == "__main__":
    unittest.main()

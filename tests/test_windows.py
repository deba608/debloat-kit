import json
import os
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from debloat.windows.catalog import WindowsApp, load_catalog
from debloat.windows.planner import build_plan, find_installed, is_protected, undo_status
from debloat.windows.system import Win32App, WindowsHost, WinHostError
from debloat.engine import RunLock
from debloat.ui.api import Api
from tests.fakes import FakeHost, run_cli


NEW_GROUP = 0x200  # subprocess.CREATE_NEW_PROCESS_GROUP, which only exists on Windows


class WindowsPlannerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.entries = load_catalog()
        cls.catalog = {entry.id: entry for entry in cls.entries}

    def test_undo_status(self):
        self.assertEqual(undo_status(self.catalog["Microsoft.BingNews"]), "automatic")
        self.assertEqual(undo_status(self.catalog["Microsoft.GetHelp"]), "manual")
        self.assertEqual(undo_status(self.catalog["Dropbox.Dropbox"]), "automatic")

    def test_protected_apps_and_frameworks(self):
        for app_id in (
            "Microsoft.WindowsStore",
            "Microsoft.DesktopAppInstaller",
            "Microsoft.Windows.SecHealthUI",
            "Microsoft.Windows.StartMenuExperienceHost",
            "Microsoft.MicrosoftEdge.Stable",
            "Microsoft.VCLibs.140.00",
            "Microsoft.UI.Xaml.2.8",
            "Microsoft.NET.Native.Framework.1.7",
            "Microsoft.WindowsAppRuntime.1.5",
        ):
            self.assertTrue(is_protected(app_id), app_id)
        for app_id in ("Microsoft.BingNews", "Microsoft.GamingApp", "Dropbox.Dropbox", "Clipchamp.Clipchamp"):
            self.assertFalse(is_protected(app_id), app_id)

    def test_win32_display_name_matching(self):
        dropbox = self.catalog["Dropbox.Dropbox"]
        self.assertTrue(dropbox.matches_display_name(["Dropbox"]))
        self.assertTrue(dropbox.matches_display_name(["Dropbox 281.4"]))
        self.assertFalse(dropbox.matches_display_name(["WinRAR"]))
        self.assertFalse(self.catalog["Microsoft.BingNews"].matches_display_name(["Microsoft News"]))

    def test_find_installed(self):
        appx_names = {"microsoft.bingnews": "Microsoft.BingNews", "Microsoft.GamingApp": "Microsoft.GamingApp"}
        win32_apps = [Win32App("Dropbox", "1.0"), Win32App("Unrelated App", "2.0")]
        found = find_installed(self.entries, appx_names.keys(), win32_apps)
        self.assertEqual(set(found), {"Microsoft.BingNews", "Microsoft.GamingApp", "Dropbox.Dropbox"})
        self.assertNotIn("Microsoft.XboxApp", found)
        self.assertNotIn("Spotify.Spotify", found)

    def test_safe_plan_skips_advanced_and_protected(self):
        installed = {"Microsoft.BingNews", "Microsoft.GamingApp", "Microsoft.WindowsStore", "Dropbox.Dropbox"}
        plan = build_plan(self.entries, installed, profile="safe")
        planned = {c.entry.id for c in plan if c.planned}
        self.assertEqual(planned, {"Microsoft.BingNews", "Dropbox.Dropbox"})
        reasons = {c.entry.id: c.skip_reason for c in plan if not c.planned}
        self.assertIn("advanced", reasons["Microsoft.GamingApp"])
        self.assertEqual(reasons["Microsoft.WindowsStore"], "protected core app")

    def test_advanced_plan_includes_optional_apps(self):
        installed = {"Microsoft.BingNews", "Microsoft.GamingApp"}
        plan = build_plan(self.entries, installed, profile="advanced")
        self.assertEqual({c.entry.id for c in plan if c.planned}, {"Microsoft.BingNews", "Microsoft.GamingApp"})

    def test_only_exclude_and_protected_guard(self):
        installed = {"Microsoft.BingNews", "Microsoft.GamingApp", "Dropbox.Dropbox"}
        plan = build_plan(
            self.entries,
            installed,
            only={"Microsoft.BingNews", "Microsoft.GamingApp"},
            exclude={"Microsoft.GamingApp"},
        )
        self.assertEqual({c.entry.id for c in plan if c.planned}, {"Microsoft.BingNews"})
        reasons = {c.entry.id: c.skip_reason for c in plan if not c.planned}
        self.assertEqual(reasons["Microsoft.GamingApp"], "excluded")
        self.assertEqual(reasons["Dropbox.Dropbox"], "not selected")

        fake_core = WindowsApp(
            id="Microsoft.WindowsStore",
            kind="appx",
            name="Store",
            vendor="Microsoft",
            category="system",
            rating="safe",
            reason="test",
        )
        plan = build_plan([fake_core], {"Microsoft.WindowsStore"}, only={"Microsoft.WindowsStore"})
        self.assertFalse(plan[0].planned)
        self.assertEqual(plan[0].skip_reason, "protected core app")


class WindowsCliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {"DEBLOAT_HOME": self.tmp.name})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.addCleanup(self.tmp.cleanup)

    def run_with(self, host, argv):
        with patch("debloat.windows.commands.get_host", return_value=host):
            return run_cli(argv)

    def plan_json(self, host, extra=()):
        code, out, err = self.run_with(host, ["windows", "plan", "--json", *extra])
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def test_doctor(self):
        host = FakeHost(appx=["Microsoft.BingNews"], win32=[Win32App("Dropbox")])
        code, out, _ = self.run_with(host, ["windows", "doctor"])
        self.assertEqual(code, 0)
        self.assertIn("[ OK ] PowerShell", out)
        self.assertIn("[ OK ] winget", out)
        self.assertIn("Catalog apps detected on this PC: 2", out)

        host.is_windows = False
        code, out, _ = self.run_with(host, ["windows", "doctor"])
        self.assertEqual(code, 1)
        self.assertIn("[FAIL]", out)

    def test_scan_default_and_all(self):
        host = FakeHost(
            appx=["Microsoft.BingNews", "Microsoft.GamingApp", "Vendor.UnknownApp"],
            win32=[Win32App("Dropbox", "281.4"), Win32App("Something Else", "1.0")],
        )
        code, out, _ = self.run_with(host, ["windows", "scan"])
        self.assertEqual(code, 0)
        self.assertIn("Microsoft.BingNews", out)
        self.assertIn("Microsoft.GamingApp", out)
        self.assertIn("Dropbox.Dropbox", out)
        self.assertNotIn("Vendor.UnknownApp", out)
        self.assertNotIn("Something Else", out)

        code, out, _ = self.run_with(host, ["windows", "scan", "--all"])
        self.assertEqual(code, 0)
        self.assertIn("Vendor.UnknownApp", out)
        self.assertIn("Dropbox.Dropbox", out)

        code, out, _ = self.run_with(host, ["windows", "scan", "--json"])
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["platform"], "windows")
        self.assertEqual(payload["device"]["machine"], "TEST-PC")
        ids = {row["id"] for row in payload["apps"]}
        self.assertEqual(ids, {"Microsoft.BingNews", "Microsoft.GamingApp", "Dropbox.Dropbox"})

    def test_plan_profiles_and_options(self):
        appx = ["Microsoft.BingNews", "Microsoft.GamingApp", "Microsoft.WindowsStore"]
        host = FakeHost(appx=appx, win32=[Win32App("Dropbox")])

        payload = self.plan_json(host)
        self.assertEqual({row["id"] for row in payload["planned"]}, {"Microsoft.BingNews", "Dropbox.Dropbox"})
        skipped = {row["id"]: row["skip_reason"] for row in payload["skipped"]}
        self.assertIn("advanced", skipped["Microsoft.GamingApp"])
        self.assertEqual(skipped["Microsoft.WindowsStore"], "protected core app")

        payload = self.plan_json(host, ["--profile", "advanced"])
        self.assertEqual(
            {row["id"] for row in payload["planned"]},
            {"Microsoft.BingNews", "Microsoft.GamingApp", "Dropbox.Dropbox"},
        )

        payload = self.plan_json(host, ["--only", "microsoft.bingnews", "--exclude", "Dropbox.Dropbox"])
        self.assertEqual([row["id"] for row in payload["planned"]], ["Microsoft.BingNews"])

        code, _, err = self.run_with(host, ["windows", "plan", "--only", "Vendor.UnknownApp"])
        self.assertEqual(code, 1)
        self.assertIn("Unknown app id", err)

    def test_missing_winget_changes_recovery_before_confirmation(self):
        from debloat.engine import WindowsBackend
        host = FakeHost(appx=["Microsoft.BingNews"])
        host.winget_available = False
        self.assertEqual(self.plan_json(host, [])["planned"][0]["undo"], "manual")
        self.assertEqual(WindowsBackend(host).review(["Microsoft.BingNews"])[0].undo, "manual")
        for command in ("plan", "apply"):
            with patch("builtins.input", side_effect=EOFError):
                _, out, _ = self.run_with(host, ["windows", command])
            self.assertIn("manual reinstall from the Microsoft Store", out)
            self.assertIn("local data", out)
            self.assertNotIn("automatic restore available", out)

    def test_plan_shows_undo_and_data_warning(self):
        host = FakeHost(appx=["Microsoft.GetHelp", "Microsoft.MicrosoftStickyNotes"])
        payload = self.plan_json(host, ["--profile", "advanced"])
        rows = {row["id"]: row for row in payload["planned"]}
        self.assertEqual(rows["Microsoft.GetHelp"]["undo"], "manual")
        self.assertIn("Back up", rows["Microsoft.MicrosoftStickyNotes"]["data_warning"])
        _, plan_out, _ = self.run_with(host, ["windows", "plan", "--profile", "advanced"])
        with patch("builtins.input", side_effect=EOFError):
            _, apply_out, _ = self.run_with(host, ["windows", "apply", "--profile", "advanced"])
        for out in (plan_out, apply_out):
            self.assertIn("Undo: manual reinstall from the Microsoft Store", out)
            self.assertIn("Undo: automatic restore available", out)
            self.assertIn("Warning: Back up", out)

    def test_plan_suggestion_keeps_exclude(self):
        host = FakeHost(appx=["Microsoft.BingNews", "Microsoft.GetHelp"])
        code, out, err = self.run_with(host, ["windows", "plan", "--exclude", "Microsoft.GetHelp"])
        self.assertEqual(code, 0, err)
        self.assertIn("apply --exclude Microsoft.GetHelp", out)

    def test_apply_requires_confirmation(self):
        host = FakeHost(appx=["Microsoft.BingNews"])
        with patch("builtins.input", side_effect=EOFError):
            code, out, _ = self.run_with(host, ["windows", "apply"])
        self.assertEqual(code, 1)
        self.assertIn("Aborted", out)
        self.assertEqual(host.remove_calls, [])
        self.assertFalse((Path(self.tmp.name) / "state.json").exists())

    def test_apply_and_restore_roundtrip(self):
        host = FakeHost(
            appx=["Microsoft.BingNews", "Microsoft.GamingApp"],
            win32=[Win32App("Dropbox", "281.4")],
        )
        code, out, err = self.run_with(host, ["windows", "apply", "--yes"])
        self.assertEqual(code, 0, err)
        self.assertEqual(host.remove_calls, ["Microsoft.BingNews"])
        self.assertEqual(host.uninstall_calls, ["Dropbox.Dropbox"])
        self.assertIn("[removed] Microsoft.BingNews", out)
        self.assertIn("[removed] Dropbox.Dropbox", out)

        backups = list((Path(self.tmp.name) / "backups").glob("backup-windows-TEST-PC-*.json"))
        self.assertEqual(len(backups), 1)
        backup = json.loads(backups[0].read_text(encoding="utf-8"))
        self.assertEqual({row["id"] for row in backup["removed"]}, {"Microsoft.BingNews", "Dropbox.Dropbox"})

        state = json.loads((Path(self.tmp.name) / "state.json").read_text(encoding="utf-8"))
        bucket = state["devices"]["windows:TEST-PC"]
        self.assertEqual({row["id"] for row in bucket["removed"]}, {"Microsoft.BingNews", "Dropbox.Dropbox"})

        code, out, _ = self.run_with(host, ["windows", "restore", "--list"])
        self.assertEqual(code, 0)
        self.assertIn("Microsoft.BingNews", out)
        self.assertIn("Dropbox.Dropbox", out)

        code, out, err = self.run_with(host, ["windows", "restore", "--all"])
        self.assertEqual(code, 0, err)
        self.assertEqual(host.install_appx_calls, ["9WZDNCRFHVFW"])
        self.assertEqual(host.install_win32_calls, ["Dropbox.Dropbox"])
        self.assertIn("[restored] Microsoft.BingNews", out)
        self.assertIn("[restored] Dropbox.Dropbox", out)
        state = json.loads((Path(self.tmp.name) / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["devices"]["windows:TEST-PC"]["removed"], [])

        code, out, _ = self.run_with(host, ["windows", "restore", "--all"])
        self.assertEqual(code, 0)
        self.assertIn("Nothing to restore.", out)

    def test_apply_failure_is_recorded(self):
        host = FakeHost(appx=["Microsoft.BingNews"], remove_fail={"Microsoft.BingNews"})
        code, out, _ = self.run_with(host, ["windows", "apply", "--yes"])
        self.assertEqual(code, 1)
        self.assertIn("[failed]", out)
        state = json.loads((Path(self.tmp.name) / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["devices"]["windows:TEST-PC"]["removed"], [])
        backup_file = next((Path(self.tmp.name) / "backups").glob("backup-windows-TEST-PC-*.json"))
        backup = json.loads(backup_file.read_text(encoding="utf-8"))
        self.assertEqual(backup["failed"][0]["id"], "Microsoft.BingNews")

    def read_backup(self):
        path = next((Path(self.tmp.name) / "backups").glob("*.json"))
        return json.loads(path.read_text(encoding="utf-8"))

    def recorded(self):
        state = json.loads((Path(self.tmp.name) / "state.json").read_text(encoding="utf-8"))
        return [row["id"] for row in state["devices"]["windows:TEST-PC"]["removed"]]

    def news_and_dropbox(self, **kwargs):
        return FakeHost(appx=["Microsoft.BingNews"], win32=[Win32App("Dropbox")], **kwargs)

    def test_apply_continues_after_timeout(self):
        host = self.news_and_dropbox(uninstall_raise={"Microsoft.BingNews": WinHostError("Command timed out")})
        code, _, _ = self.run_with(host, ["windows", "apply", "--yes"])
        self.assertEqual(code, 1)
        backup = self.read_backup()
        self.assertEqual([row["id"] for row in backup["failed"]], ["Microsoft.BingNews"])
        self.assertEqual([row["id"] for row in backup["removed"]], ["Dropbox.Dropbox"])
        self.assertEqual(self.recorded(), ["Dropbox.Dropbox"])

    def test_timeout_but_app_gone_is_removed(self):
        class GoneHost(FakeHost):
            def uninstall_win32(self, winget_id):
                self.win32 = [Win32App("Something Else")]
                raise WinHostError("Command timed out")

        host = GoneHost(win32=[Win32App("Dropbox"), Win32App("Something Else")])
        code, out, err = self.run_with(host, ["windows", "apply", "--yes"])
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.recorded(), ["Dropbox.Dropbox"])

    def test_timeout_and_rescan_fails(self):
        host = FakeHost(
            win32=[Win32App("Dropbox")],
            uninstall_raise={"Dropbox.Dropbox": WinHostError("Command timed out")},
            rescan_fails=True,
        )
        code, _, _ = self.run_with(host, ["windows", "apply", "--yes"])
        self.assertEqual(code, 1)
        self.assertIn("status unknown", self.read_backup()["failed"][0]["error"])
        self.assertEqual(self.recorded(), [])

    def test_empty_rescan_is_not_proof_of_removal(self):
        class EmptyHost(FakeHost):
            def remove_appx(self, package):
                self.appx.clear()
                raise WinHostError("Command timed out")

        code, _, _ = self.run_with(EmptyHost(appx=["Microsoft.BingNews"]), ["windows", "apply", "--yes"])
        self.assertEqual(code, 1)
        self.assertIn("status unknown", self.read_backup()["failed"][0]["error"])

    def test_ctrl_c_records_status(self):
        host = self.news_and_dropbox(uninstall_raise={"Microsoft.BingNews": KeyboardInterrupt()})
        code, _, _ = self.run_with(host, ["windows", "apply", "--yes"])
        self.assertEqual(code, 130)
        backup = self.read_backup()
        self.assertEqual([row["id"] for row in backup["failed"]], ["Microsoft.BingNews"])
        self.assertEqual([row["id"] for row in backup["not_attempted"]], ["Dropbox.Dropbox"])

    def test_returned_failure_but_app_gone_is_removed(self):
        class GoneHost(FakeHost):
            def remove_appx(self, package):
                self.appx.pop(package)
                return False, "Not installed for this user."

        host = GoneHost(appx=["Microsoft.BingNews", "Vendor.Other"])
        code, out, err = self.run_with(host, ["windows", "apply", "--yes"])
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.recorded(), ["Microsoft.BingNews"])

    def test_ctrl_c_with_app_gone_records_removal(self):
        class GoneHost(FakeHost):
            def remove_appx(self, package):
                self.appx.pop(package)
                raise KeyboardInterrupt

        host = GoneHost(appx=["Microsoft.BingNews", "Vendor.Other"], win32=[Win32App("Dropbox")])
        code, _, _ = self.run_with(host, ["windows", "apply", "--yes"])
        self.assertEqual(code, 130)
        self.assertEqual(self.recorded(), ["Microsoft.BingNews"])
        self.assertEqual([row["id"] for row in self.read_backup()["not_attempted"]], ["Dropbox.Dropbox"])

    def test_ctrl_c_during_status_check_is_recorded(self):
        class InterruptedCheckHost(FakeHost):
            def installed_appx(self):
                if self.remove_calls:
                    raise KeyboardInterrupt
                return super().installed_appx()

        for error in (KeyboardInterrupt(), WinHostError("Command timed out")):
            with self.subTest(error=error), tempfile.TemporaryDirectory() as home:
                with patch.dict(os.environ, {"DEBLOAT_HOME": home}):
                    host = InterruptedCheckHost(
                        appx=["Microsoft.BingNews"],
                        win32=[Win32App("Dropbox")],
                        uninstall_raise={"Microsoft.BingNews": error},
                    )
                    code, _, _ = self.run_with(host, ["windows", "apply", "--yes"])
                    backup = json.loads(next((Path(home) / "backups").glob("*.json")).read_text(encoding="utf-8"))
                self.assertEqual(code, 130)
                self.assertIn("status unknown", backup["failed"][0]["error"])
                self.assertEqual([row["id"] for row in backup["not_attempted"]], ["Dropbox.Dropbox"])

    def test_backup_write_failure_keeps_state_record(self):
        from debloat import state as state_store
        real = state_store.save_backup

        def fail_update(backup, path=None):
            if path is not None:
                raise state_store.StateError("Could not write backup")
            return real(backup, path)

        with patch("debloat.state.save_backup", fail_update):
            code, _, _ = self.run_with(FakeHost(appx=["Microsoft.BingNews"]), ["windows", "apply", "--yes"])
        self.assertEqual(code, 1)
        self.assertEqual(self.recorded(), ["Microsoft.BingNews"])

    def test_ui_shields_tools_from_ctrl_c(self):
        """Windows sends Ctrl+C to every program in the console, unless it has its own group."""
        done = subprocess.CompletedProcess([], 0, "", "")
        for host, shielded in ((WindowsHost("ps", "winget"), False), (WindowsHost("ps", "winget", shield=True), True)):
            with patch("debloat.windows.system.subprocess.run", return_value=done) as run:
                host._run(["tool"])
            self.assertEqual(run.call_args.kwargs["creationflags"], NEW_GROUP if shielded else 0)
        self.assertEqual(Api(threading.Event())._make_host().creationflags, NEW_GROUP)

    def test_remove_appx_raises_on_timeout(self):
        class TimeoutHost(WindowsHost):
            def _run_ps_raw(self, script, timeout=None):
                raise WinHostError("Command timed out")

        with self.assertRaises(WinHostError):
            TimeoutHost("fake", "fake").remove_appx("Microsoft.BingNews")

    def test_restore_store_app_without_store_id_is_manual(self):
        host = FakeHost(appx=["Microsoft.GetHelp"])
        code, out, err = self.run_with(host, ["windows", "apply", "--yes"])
        self.assertEqual(code, 0, err)
        code, out, _ = self.run_with(host, ["windows", "restore", "--all"])
        self.assertEqual(code, 1)
        self.assertIn("[manual]   Microsoft.GetHelp", out)
        self.assertIn("apps.microsoft.com/search", out)
        self.assertEqual(host.install_appx_calls, [])
        state = json.loads((Path(self.tmp.name) / "state.json").read_text(encoding="utf-8"))
        self.assertEqual([row["id"] for row in state["devices"]["windows:TEST-PC"]["removed"]], ["Microsoft.GetHelp"])

    def test_restore_failure_falls_back_to_manual(self):
        host = FakeHost(appx=["Microsoft.BingNews"], install_fail={"9WZDNCRFHVFW"})
        code, _, err = self.run_with(host, ["windows", "apply", "--yes"])
        self.assertEqual(code, 0, err)
        code, out, _ = self.run_with(host, ["windows", "restore", "--all"])
        self.assertEqual(code, 1)
        self.assertIn("[manual]   Microsoft.BingNews", out)

    def test_restore_named_app_and_backup_file(self):
        host = FakeHost(appx=["Microsoft.BingNews"], win32=[Win32App("Dropbox")])
        code, _, err = self.run_with(host, ["windows", "apply", "--yes"])
        self.assertEqual(code, 0, err)
        backup_file = next((Path(self.tmp.name) / "backups").glob("*.json"))

        fresh = FakeHost()
        code, out, err = self.run_with(fresh, ["windows", "restore", "--backup", str(backup_file)])
        self.assertEqual(code, 0, err)
        self.assertEqual(fresh.install_appx_calls, ["9WZDNCRFHVFW"])
        self.assertEqual(fresh.install_win32_calls, ["Dropbox.Dropbox"])
        self.assertIn("[restored]", out)

        fresh2 = FakeHost()
        code, out, err = self.run_with(fresh2, ["windows", "restore", "microsoft.bingnews"])
        self.assertEqual(code, 0, err)
        self.assertEqual(fresh2.install_appx_calls, ["9WZDNCRFHVFW"])

        code, _, err = self.run_with(fresh2, ["windows", "restore", "Vendor.UnknownApp"])
        self.assertEqual(code, 1)
        self.assertIn("Unknown app id", err)

    def removed_news_and_dropbox(self):
        code, _, err = self.run_with(self.news_and_dropbox(), ["windows", "apply", "--yes"])
        self.assertEqual(code, 0, err)
        self.assertEqual(self.recorded(), ["Microsoft.BingNews", "Dropbox.Dropbox"])

    def test_restore_continues_after_timeout(self):
        self.removed_news_and_dropbox()
        host = FakeHost(install_raise={"9WZDNCRFHVFW": WinHostError("Command timed out")})
        code, _, _ = self.run_with(host, ["windows", "restore", "--all"])
        self.assertEqual(code, 1)
        self.assertEqual(self.recorded(), ["Microsoft.BingNews"])

    def test_restore_saves_after_each_app(self):
        self.removed_news_and_dropbox()
        host = FakeHost(install_raise={"Dropbox.Dropbox": KeyboardInterrupt()})
        code, _, _ = self.run_with(host, ["windows", "restore", "--all"])
        self.assertEqual(code, 130)
        self.assertEqual(self.recorded(), ["Dropbox.Dropbox"])

    def test_restore_prints_reason(self):
        self.removed_news_and_dropbox()
        host = FakeHost(install_fail={"9WZDNCRFHVFW", "Dropbox.Dropbox"})
        _, out, _ = self.run_with(host, ["windows", "restore", "--all"])
        self.assertIn("Reason: Store install failed", out)
        self.assertIn("Reason: winget install failed", out)

    def test_apply_refuses_while_another_run_is_active(self):
        fake = FakeHost(appx=["Microsoft.BingNews"])
        with RunLock():
            code, _, err = self.run_with(fake, ["windows", "apply", "--yes"])
        self.assertEqual(code, 1)
        self.assertIn("Another Debloat Kit removal or restore is running", err)
        self.assertEqual(fake.remove_calls, [])

    def test_restore_usage_errors(self):
        host = FakeHost()
        code, _, err = self.run_with(host, ["windows", "restore"])
        self.assertEqual(code, 1)
        self.assertIn("Nothing selected", err)


class WingetExitCodeTests(unittest.TestCase):
    """winget translates its messages, so only its exit code says what happened."""

    def answer(self, method, code, output="Eine Meldung von winget."):
        host = WindowsHost("ps", "winget")
        app = "9NBLGGH4NNS1" if method == "install_appx" else "Some.App"
        done = subprocess.CompletedProcess([], code, output, "")
        with patch("debloat.windows.system._exe_exists", return_value=True), \
                patch("debloat.windows.system.subprocess.run", return_value=done):
            return getattr(host, method)(app)

    def test_missing_app_is_explained_in_any_language(self):
        for code in (0x8A150014, 0x8A150014 - 2**32):  # Windows reports it unsigned; accept both forms
            with self.subTest(code=code):
                ok, message = self.answer("uninstall_win32", code)
                self.assertFalse(ok)
                self.assertIn("could not find this app installed", message)

    def test_already_installed_counts_as_restored_in_any_language(self):
        for method in ("install_win32", "install_appx"):
            for code in (0x8A15002B, 0x8A150061, 0x8A15010D):
                with self.subTest(method=method, code=hex(code)):
                    self.assertEqual(self.answer(method, code), (True, "Already installed"))

    def test_message_text_does_not_hide_a_failure(self):
        for method in ("install_win32", "install_appx"):
            with self.subTest(method=method):
                text = "A dependency is already installed. Installer failed."
                self.assertEqual(self.answer(method, 1, text), (False, text))


if __name__ == "__main__":
    unittest.main()

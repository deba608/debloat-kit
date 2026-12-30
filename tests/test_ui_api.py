import threading
import time
from unittest.mock import patch

from debloat import state as state_store
from debloat.engine import RunLock
from debloat.ui.api import Api
from debloat.windows.system import Win32App, WinHostError
from debloat.android.adb import Device
from tests.fakes import FakeHost, FakeAdb, SAFE_THREE
from tests.test_engine_run import EngineTestCase

NEWS, HELP, STORE, DROPBOX = "Microsoft.BingNews", "Microsoft.GetHelp", "Microsoft.WindowsStore", "Dropbox.Dropbox"
PC = {"platform": "windows", "device_id": "TEST-PC"}


class SlowHost(FakeHost):
    """Waits for ``gate`` before each removal finishes."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.gate = threading.Event()

    def remove_appx(self, package):
        self.gate.wait(5)
        return super().remove_appx(package)


class ApiTestCase(EngineTestCase):
    def setUp(self):
        super().setUp()
        self.use(FakeHost(appx=[NEWS, HELP, STORE], win32=[Win32App("Dropbox")]))

    def use(self, host):
        self.host = host
        self.quit = threading.Event()
        self.adb = FakeAdb(SAFE_THREE, system={"com.facebook.katana"})
        self.api = Api(self.quit, make_host=lambda: host, make_adb=lambda: self.adb)

    def ok(self, route, **body):
        status, reply = self.api.handle(route, body)
        self.assertEqual(status, 200, reply)
        return reply

    def fails(self, expected, route, **body):
        status, reply = self.api.handle(route, body)
        self.assertEqual(status, expected, reply)
        self.assertTrue(reply["error"])
        return reply

    def review(self, *ids):
        return self.ok("/api/review", **PC, ids=list(ids))["review_id"]

    def finish(self):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            job = self.ok("/api/job", after=0)["job"]
            if not job["running"]:
                return job
            time.sleep(0.01)
        self.fail("job did not finish")


class AdsTests(ApiTestCase):
    phone = {"platform": "android", "device_id": "SERIAL1"}

    def test_ads_routes_registered_and_preview_read_only(self):
        self.assertTrue({"/api/ads", "/api/ads/apply", "/api/ads/restore"} <= self.api.routes)
        reply = self.ok("/api/ads", **PC)
        self.assertEqual(len(reply["rows"]), 15)
        self.assertEqual(self.host.registry, {})

    def test_ads_windows_results_separate_from_refreshed_rows(self):
        reply = self.ok("/api/ads/apply", **PC)
        self.assertTrue(reply["ok"])
        self.assertTrue(reply["recorded"])
        self.assertTrue(all(row["status"] == "changed" for row in reply["results"]))
        self.assertTrue(all(row["status"] == "already_off" for row in reply["rows"]))
        reply = self.ok("/api/ads/restore", **PC)
        self.assertTrue(all(row["status"] == "restored" for row in reply["results"]))
        self.assertFalse(reply["recorded"])
        self.assertEqual(self.host.registry, {})

    def test_ads_windows_setting_turned_back_on_is_reapplied(self):
        from debloat.windows import ads as windows_ads
        first = windows_ads.load_settings()[0]
        self.ok("/api/ads/apply", **PC)
        del self.host.registry[first.key, first.name]
        reply = self.ok("/api/ads", **PC)
        self.assertEqual([row["id"] for row in reply["rows"] if row["status"] == "reverted"], [first.id])
        reply = self.ok("/api/ads/apply", **PC, ids=[first.id])
        self.assertEqual({row["id"]: row["status"] for row in reply["results"]}[first.id], "reapplied")
        self.assertEqual(reply["message"], "Turned off 1 setting.")
        self.assertEqual(self.host.registry[first.key, first.name], first.off)

    def test_ads_windows_selected_apply_and_undo_in_one_call(self):
        from debloat.windows import ads as windows_ads
        ids = [item.id for item in windows_ads.load_settings()]
        self.ok("/api/ads/apply", **PC, ids=ids[:3])
        reply = self.ok("/api/ads/apply", **PC, ids=[ids[3]], undo=[ids[0]])
        outcome = {row["id"]: row["status"] for row in reply["results"]}
        self.assertEqual(outcome[ids[0]], "restored")
        self.assertEqual(outcome[ids[3]], "changed")
        ours = [row["id"] for row in reply["rows"] if row["ours"]]
        self.assertEqual(ours, [ids[1], ids[2], ids[3]])
        self.assertIn("bogus", self.fails(400, "/api/ads/apply", **PC, ids=["bogus"])["error"])
        self.assertEqual(reply["message"], "Turned off 1 setting and turned 1 back on.")
        reply = self.ok("/api/ads/apply", **PC, ids=[], undo=[ids[1]])
        self.assertEqual(reply["message"], "Turned 1 setting back on.")
        reply = self.ok("/api/ads/apply", **PC, ids=ids[4:6])
        self.assertEqual(reply["message"], "Turned off 2 settings.")

    def test_ads_windows_partial_outcomes_and_busy(self):
        with patch.object(self.host, "set_dword", side_effect=WinHostError("denied")):
            reply = self.ok("/api/ads/apply", **PC)
        self.assertFalse(reply["ok"])
        self.assertTrue(reply["recorded"])
        self.assertTrue(all(row["status"] == "failed" for row in reply["results"]))
        with RunLock():
            self.fails(409, "/api/ads/apply", **PC)
        with self.api._operation_lock:
            self.fails(409, "/api/ads/apply", **PC)

    def test_ads_android_refusal_replace_and_restore(self):
        self.adb.settings = {"global/private_dns_mode": "hostname", "global/private_dns_specifier": "dns.example.org"}
        reply = self.fails(400, "/api/ads/apply", **self.phone)
        self.assertIn("dns.example.org", reply["error"])
        reply = self.ok("/api/ads/apply", **self.phone, replace=True)
        self.assertTrue(reply["recorded"])
        self.assertTrue(reply["ours"])
        reply = self.ok("/api/ads/restore", **self.phone)
        self.assertFalse(reply["recorded"])
        self.assertEqual(reply["server"], "dns.example.org")

    def test_ads_android_partial_failure_remains_recorded(self):
        from debloat.android.adb import AdbError
        with patch.object(self.adb, "put_setting", side_effect=AdbError("disconnected")):
            self.fails(502, "/api/ads/apply", **self.phone)
        reply = self.ok("/api/ads", **self.phone)
        self.assertTrue(reply["recorded"])
        self.assertFalse(reply["ours"])
        self.ok("/api/ads/restore", **self.phone)

    def test_ads_android_invalid_types_and_device(self):
        self.fails(400, "/api/ads/apply", **self.phone, replace="false")
        self.fails(400, "/api/ads/apply", **self.phone, server=12)
        self.fails(400, "/api/ads", platform="android", device_id="missing")
        self.assertEqual(self.adb.settings, {})


class PhoneTests(ApiTestCase):
    target = {"platform": "android", "device_id": "SERIAL1"}

    def test_folder(self):
        import os
        from debloat import settings
        home = state_store.home_dir()
        self.fails(400, "/api/adb-folder", folder=str(home))
        self.assertEqual(settings.load(), {})
        tool = home / ("adb.exe" if os.name == "nt" else "adb")
        tool.touch()
        tool.chmod(0o755)
        self.ok("/api/adb-folder", folder=str(home))
        self.assertEqual(settings.load()["adb_folder"], str(home))
        self.fails(400, "/api/adb-folder", folder=".")
        self.assertEqual(settings.load()["adb_folder"], str(home))

    def test_setup(self):
        def phones():
            return self.ok("/api/devices")["devices"][1:]
        self.adb.available = False
        self.assertIn("ADB", phones()[0]["problem"])
        self.assertEqual(phones()[0]["stage"], "adb-missing")
        self.assertIn(self.ok("/api/devices")["system"], ("windows", "mac", "linux"))
        self.adb.available = True
        for status, stage in (("unauthorized", "unauthorized"), ("offline", "offline"), ("no phone", "no-phone")):
            self.adb.device_list = [] if status == "no phone" else [Device("S", status)]
            phone, = phones()
            self.assertFalse(phone["ready"])
            self.assertEqual(phone["stage"], stage)
            self.assertIn(status, phone["problem"].lower())
            self.assertTrue(phone["fix"])
        self.adb.device_list = [Device("A", "device"), Device("B", "device")]
        self.assertEqual([d["device_id"] for d in phones()], ["A", "B"])
        self.assertTrue(all(d["ready"] and d["problem"] and d["fix"] for d in phones()))
        self.assertTrue(all(d["stage"] == "ready" for d in phones()))

    def test_wireless(self):
        self.fails(400, "/api/adb-wireless", pair_address="192.168.1.50:37123")
        self.fails(502, "/api/adb-wireless")  # nothing typed and nothing found
        self.fails(400, "/api/adb-wireless", address=5)
        self.ok("/api/adb-wireless", pair_address="192.168.1.50:37123", code="123456", address="192.168.1.50:37891")
        self.assertEqual(self.adb.paired, ("192.168.1.50:37123", "123456"))
        phone = self.ok("/api/devices")["devices"][-1]
        self.assertEqual(phone["device_id"], "192.168.1.50:37891")
        self.assertIn("Wi-Fi", phone["detail"])
        self.adb.mdns = {"pair": [], "connect": ["172.20.10.3:38329"]}
        self.assertEqual(self.ok("/api/devices")["wireless"]["connect"], ["172.20.10.3:38329"])
        self.ok("/api/adb-wireless")
        self.assertEqual(self.adb.device_list[-1].serial, "172.20.10.3:38329")
        self.adb.available = False
        self.fails(400, "/api/adb-wireless", address="192.168.1.50:37891")

    def test_review_bound_to_serial(self):
        apps = self.ok("/api/apps", **self.target)["apps"]
        self.assertEqual({a["id"] for a in apps if a["preselected"]}, self.adb.system)
        ids = ["com.facebook.katana"]
        review = self.ok("/api/review", **self.target, ids=ids)
        self.adb.device_list = [Device("B", "device")]
        self.fails(400, "/api/apply", review_id=review["review_id"])
        self.assertFalse(self.adb.uninstall_calls)

    def test_undo_changed_since_review(self):
        review = self.ok("/api/review", **self.target, ids=list(self.adb.system))
        self.adb.system.clear()
        self.fails(409, "/api/apply", review_id=review["review_id"])
        self.assertFalse(self.adb.uninstall_calls)

    def test_phone_restore(self):
        ids = ["com.facebook.katana"]
        review = self.ok("/api/review", **self.target, ids=ids)
        self.fails(409,"/api/apply",review_id=review["review_id"])
        with patch("debloat.android.guided.load_uad", return_value={}):
            page = self.ok("/api/android", **self.target)
            step = page["step"]
            page = self.ok("/api/android", step=step, reply="R1")
            self.fails(409,"/api/android",step=step,reply="delete data")
            self.assertFalse(self.adb.uninstall_calls)
            for answer in ("apply","restart","ok","no"):
                page = self.ok("/api/android",step=page["step"],reply=answer)
            self.assertEqual(page["kind"],"done")
        self.assertEqual(self.adb.uninstall_calls, ids)
        self.ok("/api/restore", **self.target, ids=ids)
        self.assertFalse(self.finish()["error"])
        self.assertEqual(self.adb.install_calls, ids)


class DeviceApiTests(ApiTestCase):
    def test_devices(self):
        device = self.ok("/api/devices")["devices"][0]
        self.assertEqual((device["platform"], device["device_id"], device["ready"]), ("windows", "TEST-PC", True))
        self.assertEqual((device["problem"], device["fix"]), ("", ""))

    def test_missing_tools(self):
        self.host.winget_available = False
        device = self.ok("/api/devices")["devices"][0]
        self.assertTrue(device["ready"])
        self.assertFalse(device["can_restore"])
        self.assertIn("App Installer", device["fix"])
        self.host.ps_available = False
        device = self.ok("/api/devices")["devices"][0]
        self.assertFalse(device["ready"])
        self.assertIn("PowerShell", device["problem"])
        self.host.is_windows = False
        self.assertFalse(self.ok("/api/devices")["devices"][0]["ready"])

    def test_apps(self):
        apps = {app["id"]: app for app in self.ok("/api/apps", **PC)["apps"]}
        self.assertEqual(set(apps), {NEWS, HELP, STORE, DROPBOX})
        self.assertEqual((apps[NEWS]["preselected"], apps[DROPBOX]["preselected"]), (True, False))
        self.assertFalse(apps[STORE]["selectable"])

    def test_tool_error_is_plain(self):
        self.host.installed_appx = lambda: (_ for _ in ()).throw(WinHostError("Command timed out"))
        self.assertEqual(self.fails(502, "/api/apps", **PC)["error"], "Command timed out")

    def test_unexpected_error_has_no_traceback(self):
        self.host.installed_appx = lambda: 1 / 0
        self.assertNotIn("Traceback", self.fails(500, "/api/apps", **PC)["error"])

    def test_bad_device(self):
        self.fails(400, "/api/apps")
        self.fails(400, "/api/apps", platform="windows", device_id="OTHER")
        self.fails(400, "/api/apps", platform="toaster", device_id="TEST-PC")

    def test_bad_selection(self):
        for ids in ([], [STORE], ["Vendor.Unknown"], "Microsoft.BingNews", [1], None, [[]]):
            with self.subTest(ids):
                self.fails(400, "/api/review", **PC, ids=ids)

    def test_quit(self):
        self.ok("/api/quit")
        self.assertTrue(self.quit.is_set())


class JobApiTests(ApiTestCase):
    def test_no_job(self):
        self.assertIsNone(self.ok("/api/job", after=0)["job"])

    def test_apply(self):
        self.host.remove_fail = {HELP}
        reply = self.ok("/api/apply", review_id=self.review(NEWS, HELP))
        job = self.finish()
        self.assertEqual((job["job_id"], job["kind"], job["total"], job["error"]), (reply["job_id"], "apply", 2, ""))
        done = {event["app_id"]: event["status"] for event in job["events"] if event["type"] == "app_done"}
        self.assertEqual(done, {NEWS: "removed", HELP: "failed"})
        self.assertEqual(self.recorded("windows:TEST-PC"), [NEWS])

    def test_apply_uses_review_once(self):
        review_id = self.review(NEWS)
        self.ok("/api/apply", review_id=review_id)
        self.finish()
        self.fails(409, "/api/apply", review_id=review_id)
        self.fails(409, "/api/apply", review_id=None)

    def test_newer_review_replaces_older(self):
        old = self.review(NEWS)
        self.review(HELP)
        self.fails(409, "/api/apply", review_id=old)

    def test_apply_rejects_stale_review(self):
        review_id = self.review(NEWS, HELP)
        self.host.appx.pop(NEWS)
        self.fails(409, "/api/apply", review_id=review_id)
        self.assertEqual(self.host.remove_calls, [])
        self.assertIsNone(self.ok("/api/job", after=0)["job"])

    def test_only_one_job(self):
        self.use(SlowHost(appx=[NEWS, HELP]))
        self.ok("/api/apply", review_id=self.review(NEWS))
        self.assertTrue(self.api.busy)
        self.fails(409, "/api/apply", review_id=self.review(HELP))
        self.fails(409, "/api/quit")
        self.assertFalse(self.quit.is_set())
        self.host.gate.set()
        self.finish()
        self.assertFalse(self.api.busy)
        self.assertEqual(self.host.remove_calls, [NEWS])

    def test_cli_run_blocks_job(self):
        review_id = self.review(NEWS)
        with RunLock():
            self.assertIn("Another Debloat Kit", self.fails(409, "/api/apply", review_id=review_id)["error"])

    def test_events_resume(self):
        self.ok("/api/apply", review_id=self.review(NEWS))
        events = self.finish()["events"]
        self.assertEqual(self.ok("/api/job", after=2)["job"]["events"], events[2:])
        self.assertEqual(self.ok("/api/job", after=99)["job"]["events"], [])
        for after in (-1, "1", None, True):
            self.fails(400, "/api/job", after=after)

    def test_stop_finishes_current_app(self):
        self.use(SlowHost(appx=[NEWS, HELP]))
        self.ok("/api/apply", review_id=self.review(NEWS, HELP))
        self.ok("/api/job/stop")
        self.assertTrue(self.ok("/api/job", after=0)["job"]["stopping"])
        self.host.gate.set()
        job = self.finish()
        self.assertEqual((job["stopped"], len(job["not_attempted"])), ("user", 1))
        self.assertEqual(len(self.host.remove_calls), 1)

    def test_job_crash_is_reported(self):
        self.host.remove_appx = lambda package: 1 / 0
        self.ok("/api/apply", review_id=self.review(NEWS))
        job = self.finish()
        self.assertTrue(job["error"])
        self.assertNotIn("Traceback", job["error"])

    def test_save_failure_reports_outcome_and_error(self):
        review_id = self.review(NEWS, HELP)
        with patch("debloat.state.save_state", side_effect=state_store.StateError("disk full")):
            self.ok("/api/apply", review_id=review_id)
            job = self.finish()
        self.assertEqual((job["error"], len(job["not_attempted"])), ("disk full", 1))
        self.assertEqual([e["status"] for e in job["events"] if e["type"] == "app_done"], ["removed"])


class RestoreApiTests(ApiTestCase):
    def remove(self, *ids):
        self.ok("/api/apply", review_id=self.review(*ids))
        self.finish()

    def test_restore_and_history(self):
        self.remove(NEWS, HELP)
        runs = self.ok("/api/history", **PC)["runs"]
        self.assertEqual({row["id"]: row["restorable"] for row in runs[0]["removed"]}, {NEWS: True, HELP: True})
        self.ok("/api/restore", **PC, ids=[NEWS, HELP])
        job = self.finish()
        done = {event["app_id"]: event for event in job["events"] if event["type"] == "app_done"}
        self.assertEqual((job["kind"], done[NEWS]["status"], done[HELP]["status"]), ("restore", "restored", "manual"))
        self.assertTrue(done[HELP]["link"].startswith("https://apps.microsoft.com/"))
        self.assertEqual(self.recorded("windows:TEST-PC"), [HELP])

    def history_row(self, app_id):
        rows = [row for run in self.ok("/api/history", **PC)["runs"] for row in run["removed"]]
        return next(row for row in rows if row["id"] == app_id)

    def test_removed_app_missing_from_state_can_be_restored(self):
        """The state file was locked or deleted, but the backup lists the app."""
        self.remove(NEWS)
        state_store.state_path().unlink()
        row = self.history_row(NEWS)
        self.assertEqual((row["installed"], row["restorable"]), (False, True))
        self.ok("/api/restore", **PC, ids=[NEWS])
        done = [event["status"] for event in self.finish()["events"] if event["type"] == "app_done"]
        self.assertEqual(done, ["restored"])

    def test_history_shows_apps_that_are_installed(self):
        self.remove(NEWS)
        self.host.appx.update(FakeHost(appx=[NEWS]).appx)  # reinstalled outside Debloat Kit
        row = self.history_row(NEWS)
        self.assertEqual((row["installed"], row["restorable"]), (True, False))

    def test_history_without_inventory_does_not_guess(self):
        self.remove(NEWS, HELP)
        self.host.appx.clear()  # an empty reading is not proof that apps are gone
        self.ok("/api/restore", **PC, ids=[NEWS])
        self.finish()
        self.assertIsNone(self.history_row(NEWS)["installed"])
        self.host.installed_appx = lambda: (_ for _ in ()).throw(WinHostError("Command timed out"))
        self.assertIsNone(self.history_row(NEWS)["installed"])

    def test_damaged_state_is_explained(self):
        self.remove(NEWS)
        self.assertEqual(self.ok("/api/history", **PC)["warning"], "")
        state_store.state_path().write_text("{broken", encoding="utf-8")
        reply = self.ok("/api/history", **PC)
        self.assertEqual(len(reply["runs"]), 1)
        self.assertTrue(reply["warning"])

    def test_restore_only_recorded_apps(self):
        self.remove(NEWS)
        for ids in ([], [HELP], [NEWS, "Vendor.Unknown"], "x", [None]):
            with self.subTest(ids):
                self.fails(400, "/api/restore", **PC, ids=ids)
        self.assertEqual(self.host.install_appx_calls, [])


class SelectionFileTests(ApiTestCase):
    def test_save_returns_a_selection_file(self):
        from debloat import selection
        reply = self.ok("/api/selection/save", **PC, apps=[NEWS], ads=["advertising-id"])
        self.assertTrue(reply["filename"].endswith(".json"))
        loaded = selection.parse(reply["text"], "windows")
        self.assertEqual((loaded.apps, loaded.ads), ((NEWS,), ("advertising-id",)))
        self.fails(400, "/api/selection/save", **PC, apps="nope")

    def test_load_apps_keeps_only_selectable_installed_apps(self):
        from debloat import selection
        text = selection.dump("windows", [NEWS.lower(), NEWS, "Microsoft.BingWeather"])
        reply = self.ok("/api/selection/load", **PC, part="apps", text=text)
        self.assertEqual(reply["ids"], [NEWS])
        self.assertEqual(reply["skipped"], ["Microsoft.BingWeather"])
        self.assertEqual(self.host.remove_calls, [])

    def test_refuses_entire_file_before_preselection(self):
        from debloat import selection
        for part, text in [
            ("apps", selection.dump("windows", [NEWS, STORE])),
            ("apps", selection.dump("windows", [NEWS], ["bogus"])),
            ("ads", selection.dump("windows", ["No.Such.App"], ["advertising-id"])),
            ("ads", selection.dump("windows", []) + " " * selection.MAX_BYTES),
        ]:
            self.fails(400, "/api/selection/load", **PC, part=part, text=text)
        self.assertFalse(self.host.remove_calls or self.host.registry)

    def test_load_refuses_unknown_ids_and_other_platforms(self):
        from debloat import selection
        error = self.fails(400, "/api/selection/load", **PC, part="apps",
                           text=selection.dump("windows", ["No.Such.App"]))["error"]
        self.assertIn("No.Such.App", error)
        error = self.fails(400, "/api/selection/load", **PC, part="ads",
                           text=selection.dump("windows", [], ["bogus"]))["error"]
        self.assertIn("bogus", error)
        self.fails(400, "/api/selection/load", **PC, part="apps", text=selection.dump("android", ["com.a.b"]))
        self.fails(400, "/api/selection/load", **PC, part="apps", text="{")
        self.fails(400, "/api/selection/load", **PC, part="other", text=selection.dump("windows", []))

    def test_load_ads_returns_known_settings(self):
        from debloat import selection
        reply = self.ok("/api/selection/load", **PC, part="ads",
                        text=selection.dump("windows", [], ["advertising-id"]))
        self.assertEqual(reply["ids"], ["advertising-id"])
        self.assertEqual(self.host.registry, {})

    PHONE = {"platform": "android", "device_id": "SERIAL1"}

    def open_phone(self):
        patcher = patch("debloat.android.guided.load_uad", return_value={})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(lambda: self.api._guide and self.api._guide[1].close())
        return self.ok("/api/android", **self.PHONE)

    def test_android_choices_round_trip(self):
        from debloat import selection
        page = self.open_phone()
        reply = self.ok("/api/selection/save", **self.PHONE, apps=["com.facebook.katana"])
        self.assertEqual(reply["filename"], "debloat-kit-android-apps.json")
        self.assertEqual(selection.parse(reply["text"], "android").apps, ("com.facebook.katana",))
        text = selection.dump("android", ["com.facebook.katana", "com.not.installed"])
        loaded = self.ok("/api/selection/load", **self.PHONE, part="apps", text=text)
        self.assertEqual(loaded, {"ids": ["com.facebook.katana"], "skipped": ["com.not.installed"]})
        self.assertEqual(self.adb.uninstall_calls, [])
        self.assertEqual(self.api._guide_page["step"], page["step"])  # the review stays answerable

    def test_android_load_skips_apps_the_review_only_limits(self):
        from debloat import selection
        self.open_phone()
        self.api._guide_page["rows"] = [
            {"package": "com.a.limit", "code": "C1", "group": "C", "action": "background"},
            {"package": "com.a.kept", "code": "K1", "group": "Keep", "action": "keep"},
            {"package": "com.a.off", "code": "V1", "group": "Advanced", "action": "disable"},
        ]
        text = selection.dump("android", ["com.a.limit", "com.a.kept", "com.a.off"])
        reply = self.ok("/api/selection/load", **self.PHONE, part="apps", text=text)
        self.assertEqual(reply, {"ids": ["com.a.off"], "skipped": ["com.a.limit", "com.a.kept"]})

    def test_android_load_refuses_wrong_files_and_needs_an_open_review(self):
        from debloat import selection
        good = selection.dump("android", ["com.facebook.katana"])
        self.fails(409, "/api/selection/load", **self.PHONE, part="apps", text=good)
        self.open_phone()
        self.fails(409, "/api/selection/load", platform="android", device_id="OTHER", part="apps", text=good)
        for text in (selection.dump("windows", [NEWS]), selection.dump("android", ["com.android.systemui"]), "{"):
            self.fails(400, "/api/selection/load", **self.PHONE, part="apps", text=text)
        self.fails(400, "/api/selection/load", **self.PHONE, part="ads", text=good)
        self.fails(400, "/api/selection/save", **self.PHONE, apps=[], ads=["advertising-id"])

    def test_phone_app_has_no_selection_files(self):
        api = Api(threading.Event(), make_host=lambda: self.host, make_adb=lambda: self.adb, phone=True)
        for route in ("/api/selection/save", "/api/selection/load"):
            self.assertEqual(api.handle(route, {"platform": "android", "device_id": "local"})[0], 400)


class ReloadTests(ApiTestCase):
    """Reloading the desktop page must not lose a round that still needs its restart and check."""

    phone = {"platform": "android", "device_id": "SERIAL1"}

    def setUp(self):
        super().setUp()
        patcher = patch("debloat.android.guided.load_uad", return_value={})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(lambda: self.api._guide and self.api._guide[1].close())
        self.adb.installed.add("com.glance.internet")
        self.adb.system.add("com.glance.internet")

    def answer(self, page, reply):
        return self.ok("/api/android", **self.phone, step=page["step"], reply=reply)

    def applied(self):
        page = self.ok("/api/android", **self.phone)
        page = self.answer(self.answer(page, "com.glance.internet"), "apply")
        self.assertEqual(page["kind"], "restart")
        return page

    def test_reload_returns_the_waiting_step(self):
        self.assertIsNone(self.ok("/api/devices")["page"])
        page = self.applied()
        reply = self.ok("/api/devices")
        self.assertEqual((reply["page"], reply["page_device"]), (page, "SERIAL1"))
        self.assertEqual(self.answer(reply["page"], "restart")["kind"], "health")

    def test_opening_the_phone_again_keeps_the_round(self):
        page = self.applied()
        self.assertEqual(self.ok("/api/android", **self.phone), page)
        review = self.answer(page, "more")
        self.assertEqual(self.ok("/api/android", **self.phone), review)
        confirm = self.answer(review, "com.facebook.katana")
        self.assertEqual(self.ok("/api/android", **self.phone), confirm)

    def test_a_review_without_changes_is_not_kept(self):
        page = self.ok("/api/android", **self.phone)
        self.assertIsNone(self.ok("/api/devices")["page"])
        self.assertNotEqual(self.ok("/api/android", **self.phone)["step"], page["step"])

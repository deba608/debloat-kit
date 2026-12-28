"""The phone page targets the local owner and survives WebView replacement."""

import http.client
import json
import os
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace
from urllib.parse import urlsplit
from unittest.mock import patch

from debloat.ui.api import Api
from tests.test_survey import Phone, PM

TARGET = {"platform": "android", "device_id": "local"}


class Bridge:
    def __init__(self):
        self.phone = Phone()
        self.phone.answers.update({
            "getprop ro.product.model": "Pixel 8",
            "am get-current-user": "0",
            "getprop ro.build.version.sdk": "35",
            "pm uninstall -k --user 0 com.glance.internet": "Success",
        })
        for command in (PM, PM + " -s"):
            self.phone.answers[command] += "\npackage:com.glance.internet"

    def ready(self):
        return True

    def exec(self, command, timeout_ms):
        result = self.phone.shell("local", command)
        return SimpleNamespace(exitCode=result.returncode, stdout=result.stdout, stderr=result.stderr)


class PhoneModeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, DEBLOAT_HOME=tmp.name)
        env.start()
        self.addCleanup(env.stop)
        self.bridge = Bridge()

    def api(self):
        from debloat.android.local import LocalAdb
        def no_host():
            self.fail("The phone page tried to inspect Windows")
        return Api(threading.Event(), make_host=no_host, make_adb=lambda: LocalAdb(self.bridge), phone=True)

    def test_devices_in_phone_mode_is_this_phone_only(self):
        status, data = self.api().handle("/api/devices", {})
        self.assertEqual(status, 200, data)
        self.assertTrue(data["phone"])
        self.assertEqual((data["system"], data["wireless"]), ("android", []))
        device, = data["devices"]
        self.assertEqual((device["device_id"], device["label"]), ("local", "This phone"))
        self.assertIn("Pixel 8", device["detail"])
        self.assertIn("Android 16", device["detail"])

    def test_unreadable_check_warning_fades_after_a_day(self):
        from debloat.android import pending
        bad = pending.pending_path().with_name("pending.bad.json")
        bad.parent.mkdir(parents=True, exist_ok=True)
        bad.write_text("{}", encoding="utf8")
        self.assertIn("could not be read", self.api().handle("/api/devices", {})[1]["warning"])
        old = time.time() - 2 * 86400
        os.utime(bad, (old, old))
        self.assertEqual(self.api().handle("/api/devices", {})[1]["warning"], "")

    def test_adb_setup_routes_refused_in_phone_mode(self):
        api = self.api()
        for route in ("adb-install", "adb-folder", "adb-wireless", "quit", "apply", "review"):
            status, data = api.handle("/api/" + route, {})
            self.assertEqual(status, 400, route)
            self.assertEqual(data["error"], "Not available on the phone app.")

    def test_foreign_targets_and_secondary_users_refused(self):
        api = self.api()
        for target in (dict(TARGET, device_id="other"), dict(TARGET, platform="windows")):
            self.assertEqual(api.handle("/api/history", target)[0], 400)
        self.bridge.phone.answers["am get-current-user"] = "10"
        self.assertEqual(api.handle("/api/history", TARGET)[0], 400)
        self.assertFalse(api.handle("/api/devices", {})[1]["devices"][0]["ready"])

    def test_pending_check_comes_first(self):
        api = self.api()
        def advance(reply=None, step=None):
            status, data = api.handle("/api/android", dict(TARGET, reply=reply, step=step))
            self.assertEqual(status, 200, data)
            return data
        with patch("debloat.android.guided.load_uad", return_value={}):
            page = advance()
            page = advance("com.glance.internet", page["step"])
            self.assertEqual(page["kind"], "confirm")
            page = advance("apply", page["step"])
            self.assertEqual(page["kind"], "restart")
            advance("stop", page["step"])
            api = self.api()
            self.assertTrue(api.handle("/api/devices", {})[1]["pending"])
            self.assertEqual(advance()["kind"], "health")

    def test_phone_errors_have_no_folder_path(self):
        self.bridge.phone.answers["dumpsys device_policy"] = ""
        status, data = self.api().handle("/api/android", TARGET)
        self.assertEqual(status, 502, data)
        self.assertIn("Stopped.", data["error"])
        self.assertNotIn(os.environ["DEBLOAT_HOME"], data["error"])

    def test_history_note_in_phone_mode(self):
        status, data = self.api().handle("/api/history", TARGET)
        self.assertEqual(status, 200, data)
        self.assertIn("Clearing Debloat Kit's storage", data["note"])

    def test_dns_and_history_changes_require_confirmation(self):
        api = self.api()
        for route in ("/api/restore", "/api/ads/apply", "/api/ads/restore"):
            status, data = api.handle(route, TARGET)
            self.assertEqual(status, 400)
            self.assertIn("Confirm", data["error"])

    def test_start_returns_loopback_url_and_refreshes_login(self):
        from debloat import phone
        from debloat.ui.server import make_server
        def track_server(*args):
            server = make_server(*args)
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            return server
        with patch.object(phone, "make_server", track_server), patch.object(phone, "_server", None):
            first = urlsplit(phone.start(self.bridge, os.environ["DEBLOAT_HOME"]))
            self.assertEqual(first.hostname, "127.0.0.1")
            origin = f"http://{first.netloc}"
            def call(route, body, token=""):
                conn = http.client.HTTPConnection(first.hostname, first.port, timeout=5)
                try:
                    conn.request("POST", route, json.dumps(body), {"Origin": origin, "X-Debloat-Token": token})
                    response = conn.getresponse()
                    return response.status, json.loads(response.read())
                finally:
                    conn.close()
            status, reply = call("/api/session", {"token": first.fragment})
            self.assertEqual(status, 200)
            old_token = reply["token"]
            self.assertEqual(call("/api/session", {"token": first.fragment})[0], 403)
            second = urlsplit(phone.start(self.bridge, os.environ["DEBLOAT_HOME"]))
            self.assertEqual(first.netloc, second.netloc)
            self.assertNotEqual(first.fragment, second.fragment)
            self.assertEqual(call("/api/devices", {}, old_token)[0], 403)
            _, reply = call("/api/session", {"token": second.fragment})
            status, data = call("/api/devices", {}, reply["token"])
            self.assertEqual(status, 200)
            self.assertTrue(data["phone"])

"""Offline installer tests using a synthetic Google repository and ZIP."""

import hashlib
import io
import os
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from debloat import settings
from debloat.android import setup
from debloat.ui.api import Api


class SetupTests(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.home = Path(home.name)
        env = patch.dict(os.environ, DEBLOAT_HOME=home.name, ADB="")
        env.start()
        self.addCleanup(env.stop)
        self.api = Api(threading.Event())
        self.file = "adb.exe" if os.name == "nt" else "adb"
        self.suffix = {"windows": "win", "macosx": "darwin", "linux": "linux"}[setup.host_os()]

    def install(self, **body):
        return self.api.handle("/api/adb-install", body)

    def fixture(self, extra="", corrupt=False, suffix=None):
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as archive:
            archive.writestr("platform-tools/" + self.file, b"fake")
            if extra:
                archive.writestr(extra, b"bad")
        data = out.getvalue()
        digest = hashlib.sha1(data).hexdigest()
        xml = f"""<repo><remotePackage path="platform-tools"><channelRef ref="channel-2"/></remotePackage>
        <remotePackage path="platform-tools"><channelRef ref="channel-0"/><archives>
        <archive><host-os>{setup.host_os()}</host-os><complete>
        <url>platform-tools_r37.0.3-{suffix or self.suffix}.zip</url><size>{len(data)}</size>
        <checksum type="sha1">{digest}</checksum></complete></archive>
        </archives></remotePackage></repo>""".encode()
        return patch.object(setup, "urlopen", side_effect=[io.BytesIO(xml), io.BytesIO(data if not corrupt else b"!" + data[1:])])

    def test_redirects_must_stay_on_google_https(self):
        from urllib.request import Request
        for path in ("repository2-3.xml", "platform-tools_r37.0.3-win.zip"):
            request = Request(setup.REPOSITORY + path)
            for url in ("http://dl.google.com/file", "https://dl.google.com.example.org/file"):
                with self.assertRaises(setup.DebloatError):
                    setup.GoogleRedirect().redirect_request(request, None, 302, "", {}, url)

    def test_needs_consent_and_respects_override(self):
        with patch.object(setup, "urlopen") as fetch:
            for value in (False, "true", 1):
                self.assertEqual(self.install(accepted=value)[0], 400)
            with patch.dict(os.environ, ADB="custom"):
                self.assertEqual(self.install(accepted=True)[0], 409)
            fetch.assert_not_called()

    def test_installs_and_saves_only_after_validation(self):
        with self.fixture() as fetch:
            self.assertEqual(self.install(accepted=True), (200, {}))
            self.assertEqual(fetch.call_args.args[0], f"https://dl.google.com/android/repository/platform-tools_r37.0.3-{self.suffix}.zip")
        tool = Path(settings.adb_path(settings.load()["adb_folder"]))
        self.assertEqual(tool.read_bytes(), b"fake")
        self.assertIn(self.home, tool.parents)

    def test_wrong_platform_is_rejected_before_downloading_zip(self):
        with self.fixture(suffix="linux" if self.suffix == "win" else "win") as fetch:
            self.assertEqual(self.install(accepted=True)[0], 502)
            self.assertEqual(fetch.call_count, 1)

    def test_install_cannot_interrupt_manual_setup_and_can_retry_after_failure(self):
        attempts = []
        def validate(folder):
            attempts.append(self.install(accepted=True)[0])
            return None

        with self.fixture() as fetch:
            with patch.object(settings, "adb_path", side_effect=validate):
                self.assertEqual(self.api.handle("/api/adb-folder", {"folder": "invalid"})[0], 400)
            self.assertEqual(attempts, [409])
            fetch.assert_not_called()
            self.assertEqual(self.install(accepted=True)[0], 200)

    def test_rejects_invalid_archives_and_preserves_settings(self):
        settings.save({"adb_folder": "original"})
        for args in ({"corrupt": True}, {"extra": "platform-tools/../../outside"}):
            with self.fixture(**args):
                self.assertEqual(self.install(accepted=True)[0], 502)
            self.assertEqual(settings.load()["adb_folder"], "original")
            self.assertEqual(list(self.home.iterdir()), [self.home / "settings.json"])

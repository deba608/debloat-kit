"""Windows records follow the PC by its machine ID, not its name."""

import os
import tempfile
import unittest
from unittest.mock import patch

from debloat import state
from debloat.engine import WindowsBackend
from debloat.windows import ads, system
from debloat.windows.records import record_id
from tests.fakes import FakeHost

GUID = "4f1c2e0a-7b6d-4c11-9e2f-0a1b2c3d4e5f"


class NamedHost(FakeHost):
    def __init__(self, name="OLD-NAME", guid=GUID, **kw):
        super().__init__(**kw)
        self.name, self.guid = name, guid

    def host_info(self):
        return dict(super().host_info(), machine=self.name, machine_id=self.guid)


class WindowsRecordTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        env = patch.dict(os.environ, DEBLOAT_HOME=self.temp.name)
        env.start()
        self.addCleanup(env.stop)

    def seed(self, device_id):
        store = state.load_state()
        state.ensure_bucket(store, "windows", device_id, {})["removed"].append({"kind": "appx", "id": "Microsoft.BingNews"})
        state.save_state(store)

    def test_uses_machine_id_and_falls_back_to_name(self):
        self.assertEqual(record_id({"machine": "PC", "machine_id": GUID}), GUID)
        self.assertEqual(record_id({"machine": "PC"}), "PC")
        self.assertEqual(record_id({}), "windows-pc")

    def test_records_survive_a_rename(self):
        self.seed("OLD-NAME")
        host = NamedHost()
        self.assertEqual(WindowsBackend(host).target.device_id, GUID)
        host.name = "NEW-NAME"
        bucket = state.get_bucket(state.load_state(), "windows", WindowsBackend(host).target.device_id)
        self.assertEqual(bucket["removed"][0]["id"], "Microsoft.BingNews")
        self.assertEqual(set(state.load_state()["devices"]), {f"windows:{GUID}"})

    def test_ad_settings_backup_follows_machine_id(self):
        host = NamedHost()
        ads.apply(host, ids=[ads.load_settings()[0].id])
        host.name = "NEW-NAME"
        self.assertTrue(ads.recorded(host))
        self.assertEqual(ads.restore(host)[0].status, "restored")

    def test_api_device_id_matches_backend(self):
        import threading
        from debloat.ui.api import Api
        api = Api(threading.Event(), make_host=lambda: NamedHost(), make_adb=lambda: type("NoAdb", (), {"available": False, "devices": lambda self: []})())
        status, reply = api.handle("/api/devices", {})
        pc = reply["devices"][0]
        self.assertEqual((pc["device_id"], pc["label"]), (GUID, "OLD-NAME"))
        status, reply = api.handle("/api/ads", {"platform": "windows", "device_id": GUID})
        self.assertEqual(status, 200, reply)

    def test_machine_guid_failure_is_empty(self):
        with patch.object(system, "winreg", None):
            self.assertEqual(system.machine_guid(), "")

    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_machine_guid_reads_registry(self):
        self.assertRegex(system.machine_guid(), r"^[0-9a-f-]{36}$")


if __name__ == "__main__":
    unittest.main()

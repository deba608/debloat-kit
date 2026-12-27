"""A phone keeps its saved records when it moves between USB and Wi-Fi."""

import os
import tempfile
import unittest
from subprocess import CompletedProcess
from unittest.mock import patch

from debloat import state
from debloat.android import commands
from debloat.android.adb import Adb, Device
from debloat.android.records import record_id
from debloat.engine import AndroidBackend
from debloat.engine.history import list_history
from tests.fakes import FakeAdb, run_cli

HW = "R58N123ABC"
WIFI = "192.168.1.5:37011"
MDNS = f"adb-{HW}-x1Yz._adb-tls-connect._tcp"
RECORD = {"package": "com.facebook.katana", "name": "Facebook", "removed_at": "2026-12-01T00:00:00Z"}


def phone(serial=WIFI, hardware=HW):
    return Device(serial, "device", "samsung", "SM-G991B", "14", hardware=hardware)


class RecordIdTests(unittest.TestCase):
    def test_prefers_hardware_serial(self):
        self.assertEqual(phone().record_id, HW)
        self.assertEqual(phone(hardware="").record_id, WIFI)
        self.assertEqual(phone(hardware="unknown").record_id, WIFI)

    def test_hydrate_reads_hardware_serial(self):
        adb = Adb(executable="adb")
        answers = {"ro.serialno": HW + "\n", "ro.product.model": "SM-G991B\n"}
        def shell(serial, *args, check=True):
            return CompletedProcess([], 0, answers.get(args[-1], ""), "")
        with patch.object(adb, "shell", side_effect=shell):
            self.assertEqual(adb.hydrate(Device(WIFI, "device")).hardware, HW)


class MovedRecordsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        env = patch.dict(os.environ, DEBLOAT_HOME=self.temp.name)
        env.start()
        self.addCleanup(env.stop)

    def seed(self, old_id, **extra):
        store = state.load_state()
        bucket = state.ensure_bucket(store, "android", old_id, {"model": "SM-G991B"})
        bucket["removed"].append(dict(RECORD))
        bucket.update(extra)
        state.save_state(store)

    def keys(self):
        return set(state.load_state()["devices"])

    def restore_list(self, device):
        adb = FakeAdb(devices=[device])
        with patch.object(commands, "get_adb", return_value=adb):
            return run_cli(["android", "restore", "--list"])

    def test_records_saved_over_wireless_mdns_follow_the_phone(self):
        self.seed(MDNS)
        code, out, err = self.restore_list(phone(serial=HW))  # now on USB
        self.assertEqual(code, 0, err)
        self.assertIn("com.facebook.katana", out)
        self.assertEqual(self.keys(), {f"android:{HW}"})

    def test_records_saved_under_old_connection_serial_follow_the_phone(self):
        self.seed(WIFI)
        code, out, err = self.restore_list(phone())
        self.assertIn("com.facebook.katana", out)
        self.assertEqual(self.keys(), {f"android:{HW}"})

    def test_merge_keeps_both_sets_of_removals(self):
        self.seed(HW)
        store = state.load_state()
        old = state.ensure_bucket(store, "android", WIFI, {})
        old["removed"].append(dict(RECORD, package="com.netflix.mediaclient"))
        state.save_state(store)
        self.assertEqual(record_id(phone()), HW)
        removed = {r["package"] for r in state.get_bucket(state.load_state(), "android", HW)["removed"]}
        self.assertEqual(removed, {"com.facebook.katana", "com.netflix.mediaclient"})

    def test_conflicting_dns_backups_are_not_merged(self):
        ads = {"server": "dns.adguard-dns.com", "previous": {"mode": "off", "server": None}}
        self.seed(HW, ads=dict(ads))
        self.seed(WIFI, ads=dict(ads, server="dns.other.net"))
        record_id(phone())
        self.assertEqual(self.keys(), {f"android:{HW}", f"android:{WIFI}"})

    def test_dns_backup_moves_when_only_old_bucket_has_one(self):
        ads = {"server": "dns.adguard-dns.com", "previous": {"mode": "off", "server": None}}
        self.seed(WIFI, ads=ads)
        record_id(phone())
        self.assertEqual(state.get_bucket(state.load_state(), "android", HW)["ads"], ads)

    def test_other_phones_are_untouched(self):
        self.seed("adb-OTHER999-q._adb-tls-connect._tcp")
        self.seed("10.0.0.9:5555")
        record_id(phone())
        self.assertNotIn(f"android:{HW}", self.keys())

    def test_backup_file_from_old_connection_is_accepted(self):
        backup = state.create_backup("android", WIFI, {}, "review", [RECORD])
        backup["removed"] = [dict(RECORD)]
        path = state.save_backup(backup)
        adb = FakeAdb(devices=[phone()])
        with patch.object(commands, "get_adb", return_value=adb):
            code, out, err = run_cli(["android", "restore", "--backup", str(path)])
        self.assertNotIn("different phone", err)
        self.assertEqual(adb.install_calls, ["com.facebook.katana"])

    def test_engine_target_and_history_use_hardware_serial(self):
        backup = state.create_backup("android", WIFI, {}, "review", [RECORD])
        backup["removed"] = [dict(RECORD)]
        state.save_backup(backup)
        target = AndroidBackend(FakeAdb(devices=[phone()]), phone()).target
        self.assertEqual(target.device_id, HW)
        self.assertEqual(len(list_history(target)), 1)


if __name__ == "__main__":
    unittest.main()

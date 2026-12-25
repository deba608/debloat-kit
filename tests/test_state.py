import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from debloat import state as state_store


class StateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {"DEBLOAT_HOME": self.tmp.name})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_empty_state(self):
        self.assertEqual(state_store.load_state(), {"version": 1, "devices": {}})

    def test_backup_roundtrip_and_filename(self):
        backup = state_store.create_backup(
            "android", "R58M123", {"serial": "R58M123"}, "safe", [{"package": "com.facebook.katana"}]
        )
        backup["removed"].append({"package": "com.facebook.katana", "removed_at": state_store.utc_now()})
        path = state_store.save_backup(backup)
        self.assertTrue(path.exists())
        self.assertIn("backup-android-R58M123-", path.name)
        loaded = state_store.load_backup(path)
        self.assertEqual(loaded["removed"][0]["package"], "com.facebook.katana")

    def test_missing_backup_raises_clean_error(self):
        with self.assertRaises(state_store.StateError):
            state_store.load_backup(Path(self.tmp.name) / "missing.json")

    def test_bucket_records_and_separates_platforms(self):
        state = state_store.load_state()
        android = state_store.ensure_bucket(state, "android", "SERIAL1", {"serial": "SERIAL1"})
        windows = state_store.ensure_bucket(state, "windows", "SERIAL1", {"machine": "SERIAL1"})
        state_store.record_removed(android, {"package": "com.facebook.katana", "name": "Facebook", "rating": "safe"})
        state_store.record_removed(windows, {"kind": "appx", "id": "Microsoft.BingNews", "name": "News", "rating": "safe"})
        state_store.save_state(state)

        loaded = state_store.load_state()
        self.assertIn("android:SERIAL1", loaded["devices"])
        self.assertIn("windows:SERIAL1", loaded["devices"])
        self.assertEqual(len(state_store.get_bucket(loaded, "android", "SERIAL1")["removed"]), 1)
        self.assertEqual(len(state_store.get_bucket(loaded, "windows", "SERIAL1")["removed"]), 1)

        android_bucket = state_store.get_bucket(loaded, "android", "SERIAL1")
        self.assertTrue(state_store.record_restored(android_bucket, {"package": "com.facebook.katana"}))
        self.assertEqual(android_bucket["removed"], [])
        self.assertFalse(state_store.record_restored(android_bucket, {"package": "com.facebook.katana"}))

    def test_record_removed_replaces_duplicates(self):
        bucket = {"removed": []}
        state_store.record_removed(bucket, {"kind": "appx", "id": "Microsoft.GetHelp", "name": "Get Help"})
        state_store.record_removed(bucket, {"kind": "appx", "id": "Microsoft.GetHelp", "name": "Get Help"})
        self.assertEqual(len(bucket["removed"]), 1)
        state_store.record_removed(bucket, {"package": "com.facebook.katana", "name": "Facebook"})
        state_store.record_removed(bucket, {"package": "com.facebook.katana", "name": "Facebook"})
        self.assertEqual(len(bucket["removed"]), 2)

    def test_state_file_is_valid_json(self):
        state = state_store.load_state()
        state_store.ensure_bucket(state, "windows", "PC1", {"machine": "PC1"})
        state_store.save_state(state)
        raw = json.loads((Path(self.tmp.name) / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(raw["devices"]["windows:PC1"]["device_id"], "PC1")


if __name__ == "__main__":
    unittest.main()

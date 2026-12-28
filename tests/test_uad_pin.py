import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from debloat.android import policy

GOOD = json.dumps({"com.example": {"description": "d", "removal": "Recommended", "neededBy": [], "dependencies": []}}).encode()


class UadPinTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)

    def fetch(self, body):
        return patch.object(policy, "urlopen", return_value=io.BytesIO(body))

    def test_url_is_pinned_to_a_commit(self):
        self.assertRegex(policy.URL, r"/[0-9a-f]{40}/resources/assets/uad_lists\.json$")
        self.assertRegex(policy.UAD_SHA256, r"^[0-9a-f]{64}$")

    def test_matching_download_is_used_and_cached(self):
        with patch.object(policy, "UAD_SHA256", hashlib.sha256(GOOD).hexdigest()), self.fetch(GOOD):
            self.assertIn("com.example", policy.load_uad(self.folder))
        self.assertEqual((self.folder / "uad_lists.json").read_bytes(), GOOD)

    def test_changed_download_is_refused(self):
        with self.fetch(GOOD):
            self.assertEqual(policy.load_uad(self.folder), {})
        self.assertFalse((self.folder / "uad_lists.json").exists())

    def test_stale_cache_is_ignored(self):
        (self.folder / "uad_lists.json").write_bytes(GOOD)
        with patch.object(policy, "urlopen", side_effect=OSError("offline")):
            self.assertEqual(policy.load_uad(self.folder), {})


class PinUpdaterTests(unittest.TestCase):
    def test_rewrite_moves_both_values(self):
        from tools.update_uad_pin import POLICY, rewrite
        source = POLICY.read_text(encoding="utf-8")
        new = rewrite(source, "a" * 40, "b" * 64, "2027-01-02")
        self.assertIn('UAD_COMMIT = "' + "a" * 40 + '"  # 2027-01-02', new)
        self.assertIn('UAD_SHA256 = "' + "b" * 64 + '"', new)
        self.assertEqual(len(new.splitlines()), len(source.splitlines()))
        crlf = rewrite(source.replace("\n", "\r\n"), "a" * 40, "b" * 64, "2027-01-02")
        self.assertEqual(crlf, new.replace("\n", "\r\n"))

    def test_rewrite_refuses_bad_values(self):
        from tools.update_uad_pin import POLICY, rewrite
        with self.assertRaises(ValueError):
            rewrite(POLICY.read_text(encoding="utf-8"), "short", "b" * 64, "2027-01-02")
        with self.assertRaises(ValueError):
            rewrite("no pin here", "a" * 40, "b" * 64, "2027-01-02")

    def test_check_list_matches_load_uad_rules(self):
        from tools.update_uad_pin import check_list
        self.assertEqual(check_list(GOOD), 1)
        with self.assertRaises(ValueError):
            check_list(json.dumps({"x": {"description": "d"}}).encode())

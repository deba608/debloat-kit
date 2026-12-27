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

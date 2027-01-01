import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from debloat.android import policy
from tools import bundle_uad

GOOD = json.dumps({"com.example.ad": {"description": "Ad service", "removal": "Recommended",
                                      "neededBy": [], "dependencies": []}}).encode()


def response(raw):
    reply = io.BytesIO(raw)
    reply.__enter__ = lambda: reply
    reply.__exit__ = lambda *args: None
    return reply


class UadBundleTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        pin = patch.object(policy, "UAD_SHA256", hashlib.sha256(GOOD).hexdigest())
        pin.start()
        self.addCleanup(pin.stop)

    def test_offline_build_uses_only_pinned_input(self):
        source = self.folder / "local.json"
        with patch("tools.bundle_uad.urlopen", side_effect=AssertionError("network")):
            source.write_bytes(GOOD)
            self.assertEqual(bundle_uad.main([str(self.folder / "out"), str(source)]), 0)
            self.assertEqual((self.folder / "out/uad_lists.json").read_bytes(), GOOD)
            source.write_bytes(GOOD + b" ")
            self.assertEqual(bundle_uad.main([str(self.folder / "bad"), str(source)]), 1)
            self.assertFalse((self.folder / "bad").exists())

    def test_bundle_writes_pinned_list(self):
        with patch("tools.bundle_uad.urlopen", return_value=response(GOOD)):
            self.assertEqual(bundle_uad.main([str(self.folder / "out")]), 0)
        self.assertEqual((self.folder / "out" / "uad_lists.json").read_bytes(), GOOD)
        notice = (self.folder / "out" / "UAD-NOTICE.txt").read_text(encoding="utf-8")
        self.assertIn(policy.UAD_COMMIT, notice)
        self.assertIn("GPL-3.0", notice)

    def test_offline_rejects_mismatched_bundle(self):
        with patch.object(policy, "_bundled", return_value=GOOD + b" "), \
                patch.object(policy, "urlopen", side_effect=AssertionError("network")):
            self.assertEqual(policy.load_uad(self.folder, offline=True), {})

    def test_bundle_refuses_unpinned_list(self):
        with patch("tools.bundle_uad.urlopen", return_value=response(GOOD + b" ")):
            self.assertEqual(bundle_uad.main([str(self.folder / "out")]), 1)
        self.assertFalse((self.folder / "out" / "uad_lists.json").exists())

    def test_bundled_list_is_used_without_network(self):
        with patch.object(policy, "_bundled", return_value=GOOD), \
                patch.object(policy, "urlopen", side_effect=AssertionError("network")):
            self.assertIn("com.example.ad", policy.load_uad(self.folder))

    def test_offline_never_downloads(self):
        with patch.object(policy, "_bundled", return_value=b""), \
                patch.object(policy, "urlopen", side_effect=AssertionError("network")):
            self.assertEqual(policy.load_uad(self.folder, offline=True), {})

    def test_desktop_still_downloads_when_nothing_bundled(self):
        with patch.object(policy, "_bundled", return_value=b""), \
                patch.object(policy, "urlopen", return_value=response(GOOD)):
            self.assertIn("com.example.ad", policy.load_uad(self.folder))


if __name__ == "__main__":
    unittest.main()

import shutil
import tempfile
import unittest
from pathlib import Path

from tools.release import bump_version, prepare, FILES


class ReleaseTests(unittest.TestCase):
    def test_android_asset_reaches_publish_and_verification(self):
        root = Path(__file__).resolve().parents[1]
        workflow = (root / ".github/workflows/release.yml").read_text(encoding="utf-8")
        for job in ("preview", "publish"):
            self.assertRegex(workflow, rf"  {job}:\s+needs: \[[^\]]*android")
        publish = (root / "tools/publish.sh").read_text(encoding="utf-8")
        self.assertIn('apk="DebloatKit-$TAG-android.apk"', publish)
        self.assertIn('check_digest "$apk"', publish)
        self.assertIn('[$apk.sha256]', publish)
        self.assertIn('--pattern "$apk" --pattern "$apk.sha256"', publish)
        self.assertIn('"dist/$apk" "dist/$apk.sha256"', publish)

    def test_bumps_reset_lower_components(self):
        for part, expected in [("major", "2.0.0"), ("minor", "1.10.0"), ("patch", "1.9.11")]:
            self.assertEqual(bump_version("1.9.10", part), expected)
        for bad in ("1.0", "v1.2.3", "1.2.3-rc1", "1.02.3"):
            with self.assertRaises(ValueError):
                bump_version(bad, "patch")
        with self.assertRaises(ValueError):
            bump_version("1.2.3", "other")

    def test_prepare_updates_current_metadata_and_preserves_history(self):
        from debloat import __version__
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in FILES:
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(Path(__file__).resolve().parents[1] / name, root / name)
            log = root / "CHANGELOG.md"
            previous = log.read_text(encoding="utf-8")
            old_entry = previous.split("## [" + __version__ + "]", 1)[1].split("[Unreleased]:")[0]
            with self.assertRaises(ValueError):
                prepare(root, "patch", "2026-12-26", "v0.0.0")
            self.assertEqual(previous, log.read_text(encoding="utf-8"))
            new = prepare(root, "minor", "2026-12-26", "v" + __version__)
            for name in FILES:
                self.assertIn(new, (root / name).read_text(encoding="utf-8"))
            for name in ("README.md", "docs/packaging.md"):
                text = (root / name).read_text(encoding="utf-8")
                self.assertIn(f"DebloatKit-v{new}.exe", text)
                self.assertNotIn(f"DebloatKit-v{__version__}.exe", text)
                self.assertNotIn("DebloatKit.exe", text)
            updated = log.read_text(encoding="utf-8")
            self.assertIn(old_entry, updated)
            self.assertIn(f"## [Unreleased]\n\n## [{new}] - 2026-12-26", updated)
            self.assertIn(f"compare/v{__version__}...v{new}", updated)
            self.assertIn(f"compare/v{new}...HEAD", updated)

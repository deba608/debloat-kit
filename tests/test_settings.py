import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from debloat import settings
from debloat.android.adb import find_adb


class SettingsTests(unittest.TestCase):
    def test_lookup_and_recovery(self):
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, DEBLOAT_HOME=home, ADB=""), \
                patch("shutil.which", return_value="from-path"):
            path = Path(home, "settings.json")
            for bad in (b"{", b"[]", b"\xff", b'{"adb_folder":1}'):
                path.write_bytes(bad)
                self.assertEqual(find_adb(), "from-path")
            tool = Path(home, "adb.exe" if os.name == "nt" else "adb")
            tool.touch()
            tool.chmod(0o755)
            settings.save({"adb_folder": home})
            self.assertEqual(find_adb(), str(tool))
            with patch.dict(os.environ, ADB="override"):
                self.assertEqual(find_adb(), "override")
            tool.unlink()
            self.assertEqual(find_adb(), "from-path")

import json
import os
import tempfile
import unittest
from pathlib import Path

from tools import channel_manifests as manifests

SHA = "c8a785ade1618e342af31b42162fb266206bb86b7a679a9667cb835505efd458"


class ChannelManifestTests(unittest.TestCase):
    def test_winget_files_point_at_the_release_exe(self):
        files = manifests.winget("v2.1.4", SHA, "2026-12-28")
        folder = "manifests/d/deba608/DebloatKit/2.1.4/"
        self.assertEqual(sorted(files), [folder + "deba608.DebloatKit.installer.yaml",
                                         folder + "deba608.DebloatKit.locale.en-US.yaml",
                                         folder + "deba608.DebloatKit.yaml"])
        installer = files[folder + "deba608.DebloatKit.installer.yaml"]
        self.assertIn('InstallerUrl: "https://github.com/deba608/debloat-kit/releases/download/v2.1.4/DebloatKit-v2.1.4.exe"',
                      installer)
        self.assertIn(f'InstallerSha256: "{SHA.upper()}"', installer)
        self.assertIn('InstallerType: "portable"', installer)
        # winget reads the schema header, so its manifest type must keep its case.
        self.assertIn("winget-manifest.defaultLocale.1.28.0.schema.json", files[folder + "deba608.DebloatKit.locale.en-US.yaml"])
        self.assertIn('Moniker: "debloatkit"', files[folder + "deba608.DebloatKit.locale.en-US.yaml"])
        for text in files.values():
            self.assertIn('PackageVersion: "2.1.4"', text)

    def test_scoop_manifest_updates_itself_from_releases(self):
        data = json.loads(manifests.scoop("v2.1.4", SHA.upper()))
        self.assertEqual(data["version"], "2.1.4")
        self.assertEqual(data["architecture"]["64bit"]["hash"], SHA)
        self.assertTrue(data["architecture"]["64bit"]["url"].endswith("DebloatKit-v2.1.4.exe#/debloatkit.exe"))
        hash_rule = data["autoupdate"]["architecture"]["64bit"]["hash"]
        self.assertTrue(hash_rule["url"].endswith("DebloatKit-v$version.exe.sha256"))
        self.assertEqual(data["checkver"], {"github": "https://github.com/deba608/debloat-kit"})

    def test_bad_input_is_refused(self):
        for tag, sha in (("2.1.4", SHA), ("v2.1", SHA), ("v2.1.4", SHA[:-1]), ("v2.1.4", "z" * 64)):
            with self.subTest(tag=tag, sha=sha), self.assertRaises(ValueError):
                manifests.check(tag, sha)
        self.assertEqual(manifests.main(["v2.1.4", "--sha256", SHA, "--date", "yesterday", "--out", "unused"]), 2)

    def test_reads_hash_from_dist_and_writes_lf_files(self):
        with tempfile.TemporaryDirectory() as folder:
            cwd = os.getcwd()
            os.chdir(folder)
            try:
                self.assertEqual(manifests.main(["v2.1.4"]), 2)  # no hash file yet
                Path("dist").mkdir()
                Path("dist/DebloatKit-v2.1.4.exe.sha256").write_text(f"{SHA}  DebloatKit-v2.1.4.exe\n")
                self.assertEqual(manifests.main(["v2.1.4", "--date", "2026-12-28"]), 0)
                written = sorted(p.relative_to("dist/manifests").as_posix() for p in Path("dist/manifests").rglob("*") if p.is_file())
            finally:
                os.chdir(cwd)
            self.assertEqual(len(written), 4)
            self.assertIn("scoop/debloat-kit.json", written)


if __name__ == "__main__":
    unittest.main()

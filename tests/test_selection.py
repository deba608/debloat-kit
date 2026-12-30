import json
import os
import tempfile
import unittest
from pathlib import Path

from debloat import selection
from debloat.selection import SelectionError


def text(**fields):
    base = {"format": "debloat-kit-selection", "version": 1, "platform": "windows", "apps": [], "ads": []}
    base.update(fields)
    return json.dumps(base)


class SelectionTests(unittest.TestCase):
    def test_round_trip_keeps_order_and_drops_duplicates(self):
        raw = selection.dump("windows", ["B.App", "A.App", "B.App"], ["advertising-id"])
        loaded = selection.parse(raw, "windows")
        self.assertEqual(loaded.apps, ("B.App", "A.App"))
        self.assertEqual(loaded.ads, ("advertising-id",))
        self.assertEqual(json.loads(raw)["format"], "debloat-kit-selection")

    def test_android_round_trip_has_no_ads(self):
        raw = selection.dump("android", ["com.facebook.katana"])
        self.assertNotIn("ads", json.loads(raw))
        self.assertEqual(selection.parse(raw, "android").apps, ("com.facebook.katana",))

    def test_byte_order_mark_is_accepted(self):
        """Some Windows editors and PowerShell 5 save UTF-8 with a byte order mark."""
        raw = selection.dump("windows", ["Microsoft.BingNews"])
        self.assertEqual(selection.parse("\ufeff" + raw, "windows").apps, ("Microsoft.BingNews",))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "choices.json"
            path.write_bytes(b"\xef\xbb\xbf" + raw.encode("utf-8"))
            self.assertEqual(selection.read(path, "windows").apps, ("Microsoft.BingNews",))

    def test_file_has_no_device_details(self):
        self.assertEqual(set(json.loads(selection.dump("windows", ["A.App"], []))),
                         {"format", "version", "platform", "apps", "ads"})

    def test_refuses_bad_files(self):
        cases = {
            "not json": "{",
            "not an object": "[]",
            "wrong format": text(format="something-else"),
            "newer version": text(version=2),
            "boolean version": text(version=True),
            "float version": text(version=1.0),
            "null apps": text(apps=None),
            "null ads": text(ads=None),
            "duplicate key": text()[:-1] + ', "apps":["A.App"]}',
            "nested input": "[" * 1500 + "]" * 1500,
            "other platform": text(platform="android"),
            "apps not a list": text(apps="A.App"),
            "non-string id": text(apps=[1]),
            "blank id": text(apps=["  "]),
            "ads on android": json.dumps({"format": "debloat-kit-selection", "version": 1,
                                          "platform": "android", "apps": [], "ads": ["x"]}),
            "bad android package": json.dumps({"format": "debloat-kit-selection", "version": 1,
                                               "platform": "android", "apps": ["not a package"]}),
            "too many": text(apps=[f"App.{n}" for n in range(selection.MAX_IDS + 1)]),
        }
        for name, raw in cases.items():
            with self.subTest(name), self.assertRaises(SelectionError):
                selection.parse(raw, "windows" if "android" not in name else "android")

    def test_missing_lists_mean_empty(self):
        loaded = selection.parse(json.dumps({"format": "debloat-kit-selection", "version": 1,
                                             "platform": "windows"}), "windows")
        self.assertEqual((loaded.apps, loaded.ads), ((), ()))

    def test_byte_limit_includes_utf8_and_whitespace(self):
        raw = text().replace("[]", '["é"]', 1)
        raw += " " * (selection.MAX_BYTES - len(raw.encode()))
        self.assertEqual(selection.parse(raw, "windows").apps, ("é",))
        with self.assertRaises(SelectionError):
            selection.parse(raw + " ", "windows")

    def test_read_and_write_files(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "choices.json"
            selection.write(path, "windows", ["A.App"], [])
            self.assertEqual(selection.read(path, "windows").apps, ("A.App",))
            with self.assertRaises(SelectionError):
                selection.read(Path(folder) / "missing.json", "windows")
            path.write_bytes(b"\xff\xfe")
            with self.assertRaises(SelectionError):
                selection.read(path, "windows")
            self.assertEqual(os.listdir(folder), ["choices.json"])


class SelectionCliTests(unittest.TestCase):
    NEWS, WEATHER = "Microsoft.BingNews", "Microsoft.BingWeather"

    def setUp(self):
        from unittest.mock import patch
        from tests.fakes import FakeHost
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.folder = Path(home.name)
        env = patch.dict(os.environ, DEBLOAT_HOME=home.name)
        env.start()
        self.addCleanup(env.stop)
        self.host = FakeHost(appx=[self.NEWS, self.WEATHER, "Microsoft.WindowsStore"])
        host = patch("debloat.windows.commands.get_host", return_value=self.host)
        host.start()
        self.addCleanup(host.stop)

    def save(self, platform, apps=(), ads=None):
        path = self.folder / f"{platform}-{len(list(self.folder.iterdir()))}.json"
        path.write_text(selection.dump(platform, list(apps), ads), encoding="utf-8")
        return str(path)

    def planned(self, *argv):
        from tests.fakes import run_cli
        code, out, err = run_cli(["windows", "plan", "--json", *argv])
        self.assertEqual(code, 0, err)
        return [row["id"] for row in json.loads(out)["planned"]]

    def test_plan_save_writes_planned_apps(self):
        from tests.fakes import run_cli
        path = self.folder / "mine.json"
        code, out, err = run_cli(["windows", "plan", "--save", str(path)])
        self.assertEqual(code, 0, err)
        self.assertIn(str(path), out)
        self.assertEqual(selection.read(path, "windows").apps, (self.NEWS, self.WEATHER))

    def test_from_file_limits_plan_and_is_repeated_in_hint(self):
        from tests.fakes import run_cli
        path = self.save("windows", [self.WEATHER])
        self.assertEqual(self.planned("--from-file", path), [self.WEATHER])
        code, out, err = run_cli(["windows", "plan", "--from-file", path])
        self.assertIn("--from-file", out)
        self.assertIn(path, out)

    def test_empty_or_uninstalled_file_selects_nothing(self):
        self.assertEqual(self.planned("--from-file", self.save("windows", [])), [])
        self.assertEqual(self.planned("--from-file", self.save("windows", ["Microsoft.GetHelp"])), [])

    def test_unknown_or_wrong_platform_file_is_refused(self):
        from tests.fakes import run_cli
        code, _, err = run_cli(["windows", "plan", "--from-file", self.save("windows", ["No.Such.App"])])
        self.assertEqual(code, 1)
        self.assertIn("No.Such.App", err)
        code, _, err = run_cli(["windows", "plan", "--from-file", self.save("android", ["com.x.y"])])
        self.assertEqual(code, 1)
        self.assertIn("android", err)

    def test_both_lists_must_be_valid_before_any_change(self):
        from tests.fakes import run_cli
        for args, apps, ads in [
            (["windows"], [self.NEWS], ["bogus"]),
            (["windows"], [self.NEWS, "Microsoft.WindowsStore"], []),
            (["windows", "ads"], ["No.Such.App"], ["advertising-id"]),
        ]:
            path = self.save("windows", apps, ads)
            code, _, err = run_cli([*args, "apply", "--from-file", path, "--yes"])
            self.assertEqual(code, 1, err)
            self.assertFalse(self.host.remove_calls or self.host.registry)

    def test_only_adds_to_file_and_exclusion_wins(self):
        path = self.save("windows", [self.NEWS])
        self.assertEqual(self.planned("--from-file", path, "--only", self.WEATHER, "--exclude", self.NEWS),
                         [self.WEATHER])

    def test_profile_still_limits_file_apps(self):
        from tests.fakes import FakeHost
        from unittest.mock import patch
        host = FakeHost(appx=["Microsoft.YourPhone"])
        with patch("debloat.windows.commands.get_host", return_value=host):
            path = self.save("windows", ["Microsoft.YourPhone"])
            self.assertEqual(self.planned("--from-file", path), [])
            self.assertEqual(self.planned("--from-file", path, "--profile", "advanced"), ["Microsoft.YourPhone"])

    def test_apply_from_file_removes_only_listed(self):
        from tests.fakes import run_cli
        code, _, err = run_cli(["windows", "apply", "--yes", "--from-file", self.save("windows", [self.NEWS])])
        self.assertEqual(code, 0, err)
        self.assertEqual(self.host.remove_calls, [self.NEWS])

    def test_ads_preview_matches_file_and_explicit_ids(self):
        from tests.fakes import run_cli
        for ids in ([], ["advertising-id"]):
            path = self.save("windows", [], ids)
            code, output, err = run_cli(["windows", "ads", "plan", "--from-file", path,
                                         "--only", "start-suggestions", "--json"])
            self.assertEqual(code, 0, err)
            self.assertEqual({row["id"] for row in json.loads(output)["rows"]}, {*ids, "start-suggestions"})
        self.assertFalse(self.host.registry)

    def test_android_refuses_mixed_protected_and_unknown_installed_choices(self):
        from unittest.mock import patch
        from tests.fakes import FakeAdb, run_cli
        phone = FakeAdb(installed={"com.facebook.katana", "com.android.settings", "com.unknown.example"})
        with patch("debloat.android.commands.get_adb", return_value=phone), \
                patch("debloat.android.guided.load_uad", return_value={}):
            for forbidden in ("com.android.settings", "com.unknown.example"):
                path = self.save("android", ["com.facebook.katana", forbidden])
                code, _, err = run_cli(["android", "plan", "--from-file", path])
                self.assertEqual(code, 1)
                self.assertIn(forbidden, err)
        self.assertFalse(phone.uninstall_calls)

    def test_ads_save_and_apply_from_file(self):
        from debloat.windows import ads
        from tests.fakes import run_cli
        ids = [item.id for item in ads.load_settings()]
        code, _, err = run_cli(["windows", "ads", "apply", "--yes", "--from-file", self.save("windows", [], ids[:2])])
        self.assertEqual(code, 0, err)
        self.assertEqual(len(self.host.registry), 2)
        path = self.folder / "ads.json"
        code, out, err = run_cli(["windows", "ads", "plan", "--save", str(path)])
        self.assertEqual(code, 0, err)
        self.assertEqual(selection.read(path, "windows").ads, tuple(ids[:2]))
        code, _, err = run_cli(["windows", "ads", "apply", "--yes", "--from-file", self.save("windows", [], [])])
        self.assertEqual(len(self.host.registry), 2)
        code, _, err = run_cli(["windows", "ads", "apply", "--yes", "--from-file", self.save("windows", [], ["bogus"])])
        self.assertEqual(code, 1)
        self.assertIn("bogus", err)

    def test_android_from_file_skips_packages_not_on_phone_and_saves(self):
        from unittest.mock import patch
        from tests.fakes import FakeAdb, run_cli
        phone = FakeAdb(installed={"com.facebook.katana", "com.netflix.mediaclient"})
        with patch("debloat.android.commands.get_adb", return_value=phone), \
                patch("debloat.android.guided.load_uad", return_value={}):
            def offered(path):
                code, out, err = run_cli(["android", "plan", "--json", "--from-file", path])
                self.assertEqual(code, 0, err)
                data = json.loads(out)
                return {row["package"] for row in data["planned"] + data["skipped"]
                        if row["group"] != "Keep"}

            path = self.save("android", ["com.facebook.katana", "com.not.installed"])
            self.assertEqual(offered(path), {"com.facebook.katana"})
            self.assertEqual(offered(self.save("android", ["com.not.installed"])), set())
            saved = self.folder / "phone.json"
            code, out, err = run_cli(["android", "plan", "--save", str(saved)])
            self.assertEqual(code, 0, err)
            self.assertIn("com.facebook.katana", selection.read(saved, "android").apps)
        self.assertEqual(phone.uninstall_calls, [])

    def test_android_file_skips_what_this_phone_keeps_instead_of_refusing(self):
        # A package one phone offers can be kept on another (a default role holder, say).
        from unittest.mock import patch
        from tests.fakes import FakeAdb, run_cli
        kept = "com.google.android.apps.photos"
        phone = FakeAdb(installed={"com.facebook.katana", kept})
        path = self.save("android", ["com.facebook.katana", kept, "com.not.installed"])
        with patch("debloat.android.commands.get_adb", return_value=phone), \
                patch("debloat.android.guided.load_uad", return_value={}):
            code, out, err = run_cli(["android", "plan", "--profile", "advanced", "--from-file", path])
            self.assertEqual(code, 0, err)
            self.assertIn("Not on this phone, skipped from the file: com.not.installed", out)
            self.assertIn(f"Kept on this phone, skipped from the file: {kept} (", out)
            code, out, err = run_cli(["android", "plan", "--json", "--profile", "advanced", "--from-file", path])
            data = json.loads(out)
            self.assertEqual(data["file_skipped"]["missing"], ["com.not.installed"])
            self.assertEqual([item.split(" ")[0] for item in data["file_skipped"]["kept"]], [kept])
            offered = {row["package"] for row in data["planned"] + data["skipped"] if row["group"] != "Keep"}
            self.assertEqual(offered, {"com.facebook.katana"})
            code, out, err = run_cli(["android", "plan", "--json"])
            self.assertNotIn("file_skipped", json.loads(out))
        self.assertEqual(phone.uninstall_calls, [])


if __name__ == "__main__":
    unittest.main()

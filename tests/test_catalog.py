import unittest
from collections import Counter
from pathlib import Path

from debloat.android.catalog import load_catalog as load_android, by_package
from debloat.android.planner import is_protected as android_protected
from debloat.catalog import PROFILES, RATINGS
from debloat.windows.catalog import STORE_ID_RE, load_catalog as load_windows
from debloat.windows.planner import is_protected as windows_protected


class AndroidCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.entries = load_android()

    def test_catalog_is_not_empty_and_has_unique_packages(self):
        packages = [entry.package for entry in self.entries]
        self.assertGreater(len(packages), 30)
        self.assertEqual(len(packages), len(set(packages)))

    def test_entries_have_valid_ratings_and_reasons(self):
        for entry in self.entries:
            self.assertIn(entry.rating, RATINGS, entry.package)
            self.assertTrue(entry.reason.strip(), entry.package)
            self.assertTrue(entry.oems, entry.package)

    def test_profiles_cover_expected_ratings(self):
        self.assertEqual(PROFILES["safe"], ("safe",))
        self.assertEqual(PROFILES["advanced"], ("safe", "advanced"))

    def test_removable_entries_are_never_protected(self):
        for entry in self.entries:
            if entry.rating in ("safe", "advanced"):
                self.assertFalse(android_protected(entry.package), f"{entry.package} is removable but protected")

    def test_by_package_lookup(self):
        lookup = by_package(self.entries)
        self.assertIn("com.facebook.katana", lookup)
        self.assertEqual(lookup["com.facebook.katana"].rating, "safe")


class WindowsCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.entries = load_windows()

    def test_catalog_is_not_empty_and_has_unique_ids(self):
        ids = [entry.id.lower() for entry in self.entries]
        self.assertGreater(len(ids), 30)
        self.assertEqual(len(ids), len(set(ids)))

    def test_entries_have_valid_ratings_kinds_and_reasons(self):
        for entry in self.entries:
            self.assertIn(entry.rating, RATINGS, entry.id)
            self.assertIn(entry.kind, ("appx", "win32"), entry.id)
            self.assertTrue(entry.reason.strip(), entry.id)
            if entry.kind == "win32":
                self.assertTrue(entry.match, entry.id)
            if entry.store_id:
                self.assertRegex(entry.store_id, STORE_ID_RE, entry.id)

    def test_removable_entries_are_never_protected(self):
        for entry in self.entries:
            if entry.rating in ("safe", "advanced"):
                self.assertFalse(windows_protected(entry.id), f"{entry.id} is removable but protected")

    def test_verified_classic_entries(self):
        lookup = {entry.id: entry for entry in self.entries}
        expected = {
            "Dropbox.Dropbox": "safe",
            "Spotify.Spotify": "safe",
            "ExpressVPN.ExpressVPN": "safe",
            "Mailbird.Mailbird": "safe",
            "Webroot.SecureAnywhere": "safe",
            "Corel.WinZip": "safe",
            "Microsoft.OneDrive": "advanced",
            "Opera.Opera": "advanced",
        }
        for app_id, rating in expected.items():
            self.assertIn(app_id, lookup)
            self.assertEqual(lookup[app_id].kind, "win32")
            self.assertEqual(lookup[app_id].rating, rating)

    def test_store_ids_for_restore(self):
        lookup = {entry.id: entry for entry in self.entries}
        expected = {
            "Microsoft.BingNews": "9WZDNCRFHVFW",
            "Microsoft.BingWeather": "9WZDNCRFJ3Q2",
            "Microsoft.BingFinance": "9WZDNCRFHV4V",
            "Microsoft.WindowsFeedbackHub": "9NBLGGH4R32N",
            "Microsoft.GamingApp": "9MV0B5HZVK9Z",
            "Microsoft.ZuneMusic": "9WZDNCRFJ3PT",
            "Microsoft.ZuneVideo": "9WZDNCRFJ3P2",
            "Microsoft.WindowsAlarms": "9WZDNCRFJ3PR",
            "Microsoft.WindowsSoundRecorder": "9WZDNCRFHWKN",
            "Microsoft.WindowsCamera": "9WZDNCRFJBBG",
            "Microsoft.MicrosoftStickyNotes": "9NBLGGH4QGHW",
            "Clipchamp.Clipchamp": "9P1J8S7CCWWT",
            "Microsoft.OutlookForWindows": "9NRX63209R7B",
            "Microsoft.PowerAutomateDesktop": "9NFTCH6J7FHV",
            "SpotifyAB.SpotifyMusic": "9NCBCSZSJRSB",
            "4DF9E0F8.Netflix": "9WZDNCRFJ3TJ",
            "AmazonVideo.PrimeVideo": "9P6RC76MSMMJ",
            "7EE7776C.LinkedInforWindows": "9WZDNCRFJ4Q7",
            "Facebook.Facebook": "9WZDNCRFJ2WL",
        }
        for app_id, store_id in expected.items():
            self.assertIn(app_id, lookup)
            self.assertEqual(lookup[app_id].kind, "appx")
            self.assertEqual(lookup[app_id].store_id, store_id)


class ReadmeTests(unittest.TestCase):
    def test_readme_counts_match_catalogs(self):
        readme = (Path(__file__).parent.parent / "README.md").read_text(encoding="utf-8")
        android, windows = load_android(), load_windows()
        ratings = Counter(entry.rating for entry in android)
        self.assertIn(
            f"{len(android)} packages: {ratings['safe']} `safe`, {ratings['advanced']} `advanced`, "
            f"{ratings['unsafe']} `unsafe`, {ratings['never']} `never`",
            readme,
        )
        ratings = Counter(entry.rating for entry in windows)
        kinds = Counter(entry.kind for entry in windows)
        self.assertIn(
            f"{len(windows)} apps: {kinds['appx']} Store packages and {kinds['win32']} classic programs; "
            f"{ratings['safe']} `safe`, {ratings['advanced']} `advanced`, {ratings['never']} `never`",
            readme,
        )


    def test_website_counts_match_catalogs(self):
        home = (Path(__file__).parent.parent / "website" / "overrides" / "home.html").read_text(encoding="utf-8")
        self.assertIn(f"{len(load_android())} Android packages and {len(load_windows())} Windows apps", home)


if __name__ == "__main__":
    unittest.main()

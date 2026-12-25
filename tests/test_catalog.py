import unittest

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


if __name__ == "__main__":
    unittest.main()

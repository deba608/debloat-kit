import unittest

from debloat.engine import AndroidBackend, SelectionError, WindowsBackend
from debloat.windows.system import Win32App, WinHostError
from tests.fakes import FakeAdb, FakeHost

NEWS, XBOX, STORE, DROPBOX = "Microsoft.BingNews", "Microsoft.GamingApp", "Microsoft.WindowsStore", "Dropbox.Dropbox"
KATANA, PHOTOS, GMS = "com.facebook.katana", "com.google.android.apps.photos", "com.google.android.gms"


def windows(**kwargs):
    host = FakeHost(appx=[NEWS, XBOX, STORE], win32=[Win32App("Dropbox", "2.0")], **kwargs)
    return host, WindowsBackend(host)


def android(installed=(KATANA, PHOTOS, GMS), **kwargs):
    adb = FakeAdb(installed=installed, **kwargs)
    return adb, AndroidBackend(adb, adb.device_list[0])


class WindowsBackendTests(unittest.TestCase):
    def test_preselected_rules(self):
        items = {item.id: item for item in windows()[1].items()}
        self.assertEqual((items[NEWS].selectable, items[NEWS].preselected), (True, True))
        self.assertEqual((items[DROPBOX].selectable, items[DROPBOX].preselected), (True, False))
        self.assertEqual((items[XBOX].selectable, items[XBOX].preselected), (True, False))
        self.assertEqual((items[STORE].selectable, items[STORE].preselected), (False, False))
        self.assertEqual(items[STORE].locked_reason, "protected core app")
        self.assertEqual(items[NEWS].locked_reason, "")
        self.assertEqual((items[NEWS].version, items[DROPBOX].version), ("1.0.0.0", "2.0"))
        self.assertEqual((items[NEWS].undo, items[NEWS].kind), ("automatic", "appx"))

    def test_target(self):
        target = windows()[1].target
        self.assertEqual((target.platform, target.device_id), ("windows", "TEST-PC"))

    def test_review_rejects_empty_selection(self):
        with self.assertRaises(SelectionError):
            windows()[1].review([])

    def test_review_rejects_locked_unknown_and_missing(self):
        for bad in (STORE, "Vendor.Unknown", "Microsoft.GetHelp"):
            with self.subTest(bad), self.assertRaises(SelectionError) as caught:
                windows()[1].review([NEWS, bad])
            self.assertEqual(caught.exception.ids, [bad])

    def test_review_returns_exact_selection(self):
        backend = windows()[1]
        catalog_order = [item.id for item in backend.items() if item.id in (NEWS, DROPBOX)]
        for ids in ([NEWS, DROPBOX], [DROPBOX, NEWS, NEWS]):
            self.assertEqual([item.id for item in backend.review(ids)], catalog_order)

    def test_review_reads_inventory_again(self):
        host, backend = windows()
        backend.items()
        host.appx.pop(NEWS)
        with self.assertRaises(SelectionError):
            backend.review([NEWS])

    def test_is_present(self):
        host, backend = windows()
        news, dropbox = backend.review([NEWS])[0], backend.review([DROPBOX])[0]
        self.assertIs(backend.is_present(news), True)
        self.assertIs(backend.is_present(dropbox), True)
        host.appx.pop(NEWS)
        self.assertIs(backend.is_present(news), False)

    def test_empty_inventory_is_unknown(self):
        host, backend = windows()
        news = backend.review([NEWS])[0]
        host.appx.clear()
        self.assertIsNone(backend.is_present(news))
        host.installed_appx = lambda: (_ for _ in ()).throw(WinHostError("timed out"))
        self.assertIsNone(backend.is_present(news))


class AndroidBackendTests(unittest.TestCase):
    def test_android_preselected_rules(self):
        items = {item.id: item for item in android()[1].items()}
        self.assertEqual((items[KATANA].selectable, items[KATANA].preselected), (True, True))
        self.assertEqual((items[PHOTOS].selectable, items[PHOTOS].preselected), (True, False))
        self.assertFalse(items[GMS].selectable)

        item = android(system=())[1].items()[0]
        self.assertEqual((item.id, item.selectable, item.preselected, item.undo), (KATANA, True, False, "uncertain"))

    def test_android_review(self):
        backend = android(system=())[1]
        self.assertEqual([item.id for item in backend.review([KATANA])], [KATANA])
        for ids in ([], [GMS], ["com.example.unknown"], ["com.netflix.mediaclient"]):
            with self.subTest(ids), self.assertRaises(SelectionError) as caught:
                backend.review(ids)
            self.assertEqual(caught.exception.ids, ids)

    def test_presence_and_connection(self):
        adb, backend = android()
        item = backend.review([KATANA])[0]
        self.assertIs(backend.is_present(item), True)
        self.assertTrue(backend.connected())
        adb.installed.discard(KATANA)
        self.assertIs(backend.is_present(item), False)
        adb.device_list = []
        self.assertIsNone(backend.is_present(item))
        self.assertFalse(backend.connected())


if __name__ == "__main__":
    unittest.main()

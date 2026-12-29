import json
import os
import tempfile
import unittest
from dataclasses import replace
from unittest.mock import patch

from debloat.windows import ads
from tests.fakes import FakeHost


class BuildTests(unittest.TestCase):
    def test_build_from_os_version(self):
        self.assertEqual(ads.windows_build({"os_version": "10.0.26100"}), 26100)
        self.assertEqual(ads.windows_build({"os_version": "10.0.19045.5131"}), 19045)
        for value in ("10.0", "", None, "10.0.x", "banana"):
            self.assertIsNone(ads.windows_build({"os_version": value}), value)
        self.assertIsNone(ads.windows_build({}))

    def test_catalog_checks_build_ranges(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "settings.json")
            base = json.loads(open(ads.Path(ads.__file__).parents[1] / "data" / "windows_ad_settings.json",
                                   encoding="utf-8").read())[0]
            for bad in ({"min_build": 22000, "max_build": 19045}, {"min_build": "22000"},
                        {"min_build": True}, {"max_build": 0}):
                with self.subTest(bad), open(path, "w", encoding="utf-8") as file:
                    json.dump([{**base, **bad}], file)
                with self.subTest(bad), self.assertRaises(ValueError):
                    ads.load_settings(path)
            with open(path, "w", encoding="utf-8") as file:
                json.dump([{**base, "min_build": 22000, "max_build": 22000}], file)
            self.assertEqual(ads.load_settings(path)[0].min_build, 22000)


class LimitedSettingTests(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        env = patch.dict(os.environ, DEBLOAT_HOME=home.name)
        env.start()
        self.addCleanup(env.stop)
        real = ads.load_settings()
        self.limited = replace(real[0], min_build=22000)
        self.capped = replace(real[1], max_build=19045)
        self.free = real[2]
        loader = patch.object(ads, "load_settings", return_value=[self.limited, self.capped, self.free])
        loader.start()
        self.addCleanup(loader.stop)

    def statuses(self, host):
        return {row.setting.id: row.status for row in ads.plan(host)}

    def ref(self, item):
        return item.key, item.name

    def test_plan_marks_settings_outside_the_range(self):
        old = FakeHost(os_version="10.0.19045")
        self.assertEqual(self.statuses(old), {self.limited.id: "not_on_this_windows", self.capped.id: "will_change",
                                              self.free.id: "will_change"})
        new = FakeHost(os_version="10.0.22000")
        self.assertEqual(self.statuses(new)[self.limited.id], "will_change")  # inclusive lower bound
        self.assertEqual(self.statuses(new)[self.capped.id], "not_on_this_windows")
        self.assertEqual(self.statuses(FakeHost(os_version="10.0.19045"))[self.capped.id], "will_change")

    def test_unknown_build_skips_only_limited_settings(self):
        rows = self.statuses(FakeHost(os_version="10.0"))
        self.assertEqual(rows[self.limited.id], "build_unknown")
        self.assertEqual(rows[self.capped.id], "build_unknown")
        self.assertEqual(rows[self.free.id], "will_change")

    def test_apply_never_writes_settings_outside_the_range(self):
        host = FakeHost(os_version="10.0.19045")
        rows = {row.setting.id: row for row in ads.apply(host)}
        self.assertEqual(rows[self.limited.id].status, "not_on_this_windows")
        self.assertNotIn(self.ref(self.limited), host.registry)
        self.assertEqual(rows[self.free.id].status, "changed")
        host = FakeHost(os_version="10.0")
        ads.apply(host, ids=[self.limited.id])
        self.assertNotIn(self.ref(self.limited), host.registry)

    def test_restore_still_works_after_an_upgrade(self):
        host = FakeHost(os_version="10.0.19045")
        ads.apply(host, ids=[self.capped.id])
        self.assertEqual(host.registry[self.ref(self.capped)], self.capped.off)
        host.os_version = "10.0.22631"
        row = {row.setting.id: row for row in ads.plan(host)}[self.capped.id]
        self.assertEqual((row.status, row.ours), ("not_on_this_windows", True))
        self.assertEqual(ads.apply(host, ids=[self.capped.id])[1].status, "not_on_this_windows")
        restored = ads.restore(host)
        self.assertEqual([row.status for row in restored], ["restored"])
        self.assertNotIn(self.ref(self.capped), host.registry)


if __name__ == "__main__":
    unittest.main()

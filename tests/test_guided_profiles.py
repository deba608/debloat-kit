"""Selection boundaries in the shared Android review."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from debloat.android.guided import choose, prepare
from tests.fakes import FakeAdb


class GuidedProfileTests(unittest.TestCase):
    def review(self, packages, profile="safe", only=(), round_no=1, data=None):
        phone = FakeAdb(installed=packages)
        args = SimpleNamespace(profile=profile, only=only, exclude=[], category=[])
        with tempfile.TemporaryDirectory() as folder, patch(
            "debloat.android.guided.load_uad", return_value=data or {}
        ):
            info, _, rows = prepare(phone, phone.devices()[0], Path(folder), args, round_no)
        return info, rows

    def test_safe_cannot_select_advanced_by_package_or_group(self):
        package = "com.amazon.appmanager"
        info, rows = self.review({package}, only=[package])
        self.assertEqual(choose("all advanced", rows, info)[0], [])
        with self.assertRaises(ValueError):
            choose(package, rows, info)
        info, rows = self.review({package}, profile="advanced")
        self.assertEqual([r["package"] for r in choose(package, rows, info)[0]], [package])

    def test_remote_advanced_rating_cannot_be_bypassed_by_go(self):
        package = "com.glance.internet"
        info, rows = self.review({package}, data={package: {"removal": "Advanced"}})
        self.assertEqual(choose("go", rows, info)[0], [])

    def test_next_round_does_not_expand_only_after_removal(self):
        info, rows = self.review({"com.facebook.katana"}, only=["com.netflix.mediaclient"], round_no=2)
        self.assertEqual(choose("all recommended", rows, info)[0], [])

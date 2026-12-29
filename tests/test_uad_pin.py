import hashlib
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from debloat.android import policy
from tools import update_uad_pin as updater

GOOD = json.dumps({"com.example": {"description": "d", "removal": "Recommended", "neededBy": [], "dependencies": []}}).encode()


class UadPinTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)

    def fetch(self, body):
        return patch.object(policy, "urlopen", return_value=io.BytesIO(body))

    def test_url_is_pinned_to_a_commit(self):
        self.assertRegex(policy.URL, r"/[0-9a-f]{40}/resources/assets/uad_lists\.json$")
        self.assertRegex(policy.UAD_SHA256, r"^[0-9a-f]{64}$")

    def test_matching_download_is_used_and_cached(self):
        with patch.object(policy, "UAD_SHA256", hashlib.sha256(GOOD).hexdigest()), self.fetch(GOOD):
            self.assertIn("com.example", policy.load_uad(self.folder))
        self.assertEqual((self.folder / "uad_lists.json").read_bytes(), GOOD)

    def test_changed_download_is_refused(self):
        with self.fetch(GOOD):
            self.assertEqual(policy.load_uad(self.folder), {})
        self.assertFalse((self.folder / "uad_lists.json").exists())

    def test_stale_cache_is_ignored(self):
        (self.folder / "uad_lists.json").write_bytes(GOOD)
        with patch.object(policy, "urlopen", side_effect=OSError("offline")):
            self.assertEqual(policy.load_uad(self.folder), {})


class PinUpdaterTests(unittest.TestCase):
    def test_rating_relaxation_and_dependency_removal(self):
        old = {"com.facebook.katana": dict(json.loads(GOOD)["com.example"], removal="Unsafe", dependencies=["x"])}
        new = {"com.facebook.katana": json.loads(GOOD)["com.example"]}
        change, = updater.changes(old, new)
        self.assertTrue(change["relaxed"])
        self.assertEqual(change["local_rating"], "safe")
        self.assertEqual(change["dependencies"]["removed"], ["x"])

    def test_issue_reuses_candidate_and_ignores_unchanged(self):
        from tools.uad_issue import publish
        _, report = self.check(GOOD)
        with patch("tools.uad_issue.gh", side_effect=["", "", "37\n", ""]) as gh:
            publish(report)
            publish(report)
            publish(dict(report, status="unchanged"))
        self.assertEqual(gh.call_count, 4)
        self.assertEqual(gh.call_args_list[1].args[:2], ("issue", "create"))
        self.assertEqual(gh.call_args_list[3].args[:3], ("issue", "edit", "37"))
        self.assertIn(report["commit"], gh.call_args_list[0].args[-1])

    def test_local_keep_wins_even_if_upstream_recommends_removal(self):
        name = "com.vivo.upslide"
        data = {name: json.loads(GOOD)["com.example"]}
        change, = updater.changes({}, data)
        self.assertTrue(change["conflict"])
        rows = policy.classify(dict(sdk=35, installed={name}), data)
        self.assertEqual([r["action"] for r in rows], ["keep"])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "policy.py"
        self.original = updater.rewrite(updater.POLICY.read_text(encoding="utf-8"), "a" * 40,
                                        hashlib.sha256(GOOD).hexdigest(), "2026-01-01").encode()
        self.path.write_bytes(self.original)

    def check(self, candidate, sha="b" * 40, old=GOOD, args=("--check", "--json")):
        output = io.StringIO()
        with patch.object(updater, "POLICY", self.path), redirect_stdout(output), \
                patch.object(updater, "latest_commit", return_value=(sha, "2026-01-02T00:00:00Z")), \
                patch.object(updater, "_get", side_effect=[old, candidate]):
            code = updater.main(list(args))
        if "--check" in args or code:
            self.assertEqual(self.path.read_bytes(), self.original)
        return code, json.loads(output.getvalue())

    def test_dependency_only_change(self):
        data = json.loads(GOOD)
        data["com.example"]["neededBy"] = ["com.other"]
        code, report = self.check(json.dumps(data).encode())
        self.assertEqual((code, report["status"]), (0, "changed"))
        self.assertEqual(report["changes"][0]["neededBy"]["added"], ["com.other"])
        self.assertEqual(report["old_count"], report["new_count"])

    def test_unchanged_and_errors_are_distinct(self):
        self.assertEqual(self.check(GOOD, "a" * 40)[1]["status"], "unchanged")
        for old, candidate in [(GOOD, OSError("offline")), (GOOD, b'{"bad":null}'), (GOOD + b" ", GOOD)]:
            code, result = self.check(candidate, old=old)
            self.assertEqual((code, result["status"]), (1, "error"))

    def test_review_is_bound_to_candidate(self):
        data = json.loads(GOOD)
        candidate = json.dumps({"com.android.settings": data["com.example"]}).encode()
        _, report = self.check(candidate)
        rows = {row["package"]: row for row in report["changes"]}
        self.assertEqual(rows["com.example"]["change"], "removed")
        self.assertTrue(rows["com.android.settings"]["protected"])
        self.assertEqual(rows["com.android.settings"]["local_rating"], "never")
        self.assertEqual(self.check(candidate, args=("--reviewed", "c" * 40, "--json"))[0], 1)
        self.assertEqual(self.check(candidate, args=("--reviewed", "b" * 40, "--json"))[0], 0)
        self.assertIn(hashlib.sha256(candidate).hexdigest(), self.path.read_text())

    def test_rewrite_moves_both_values(self):
        from tools.update_uad_pin import POLICY, rewrite
        source = POLICY.read_text(encoding="utf-8")
        new = rewrite(source, "a" * 40, "b" * 64, "2027-01-02")
        self.assertIn('UAD_COMMIT = "' + "a" * 40 + '"  # 2027-01-02', new)
        self.assertIn('UAD_SHA256 = "' + "b" * 64 + '"', new)
        self.assertEqual(len(new.splitlines()), len(source.splitlines()))
        crlf = rewrite(source.replace("\n", "\r\n"), "a" * 40, "b" * 64, "2027-01-02")
        self.assertEqual(crlf, new.replace("\n", "\r\n"))

    def test_rewrite_refuses_bad_values(self):
        from tools.update_uad_pin import POLICY, rewrite
        with self.assertRaises(ValueError):
            rewrite(POLICY.read_text(encoding="utf-8"), "short", "b" * 64, "2027-01-02")
        with self.assertRaises(ValueError):
            rewrite("no pin here", "a" * 40, "b" * 64, "2027-01-02")

    def test_check_list_matches_load_uad_rules(self):
        from tools.update_uad_pin import check_list
        self.assertEqual(check_list(GOOD), 1)
        with self.assertRaises(ValueError):
            check_list(json.dumps({"x": {"description": "d"}}).encode())

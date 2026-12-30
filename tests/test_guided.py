import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from debloat.android.guided import choose, numbered, review_text, workflow
from debloat.android.policy import classify
from debloat.android.adb import Device
from tests.test_survey import Phone, PM


class GuidedTests(unittest.TestCase):
    def test_downloaded_app_requires_manual_reinstall_before_approval(self):
        from tests.fakes import FakeAdb

        with tempfile.TemporaryDirectory() as folder, patch("debloat.android.guided.load_uad", return_value={}), \
                patch.dict("os.environ", {"DEBLOAT_HOME": folder}):
            phone = FakeAdb(installed={"com.glance.internet"}, system=set())
            run = workflow(phone, phone.device_list[0], Path(folder))
            next(run)
            preview = run.send("com.glance.internet")
            self.assertIn("Download again", preview["items"][0]["recovery"])
            self.assertIn("Download again", preview["text"])
            self.assertEqual(phone.uninstall_calls, [])
            run.close()

    def test_group_boundaries(self):
        info = dict(sdk=35, installed={"com.glance.internet", "com.google.android.gm", "com.facebook.katana"})
        rows = numbered(classify(info, {}))
        selected, *_ = choose("go + all Recommended", rows, info)
        self.assertEqual({r["package"] for r in selected}, info["installed"] - {"com.google.android.gm"})
        self.assertEqual(choose("go, except A1", rows, info)[0], [])
        with self.assertRaises(ValueError):
            choose("go + all Personal", rows, info)
        with self.assertRaises(ValueError):
            choose("go + R99", rows, info)

    def test_each_round_requires_approval_and_defaults_to_keep(self):
        for answer, keep in [("apply", "-k "), ("delete data", "")]:
            with (
                tempfile.TemporaryDirectory() as folder,
                patch("debloat.android.guided.load_uad", return_value={}),
                patch.dict("os.environ", {"DEBLOAT_HOME": folder}),
            ):
                adb = Phone()
                adb.version = lambda: "test"
                adb.devices = lambda: [Device("SECRET", "device")]
                adb.executable = "adb"
                for cmd in (PM, PM + " -s"):
                    adb.answers[cmd] += "\npackage:com.glance.internet"
                cmd = f"pm uninstall {keep}--user 0 com.glance.internet"
                adb.answers[cmd] = "Success"
                run = workflow(adb, Device("SECRET", "device"), Path(folder))
                self.assertIn("A1", next(run)["text"])
                preview = run.send("go")
                self.assertIn("data", preview["text"])
                self.assertIn("user 0", preview["text"])
                self.assertIn("install-existing", preview["items"][0]["recovery"])
                self.assertFalse(any("uninstall" in c for c in adb.calls))
                self.assertEqual(run.send(answer)["kind"], "restart")
                self.assertIn(cmd, adb.calls)
                run.close()

    def test_timeout_then_undo_restores_app_and_clears_history(self):
        import json
        from tests.fakes import FakeAdb
        from debloat.android.adb import AdbError

        class Delayed(FakeAdb):
            def uninstall_user(self, serial, package):
                super().uninstall_user(serial, package)
                raise AdbError("ADB command timed out")

            def shell(self, serial, cmd, check=False):
                if cmd.startswith("cmd package install-existing"):
                    from subprocess import CompletedProcess

                    _, answer = self.install_existing(serial, cmd.split()[-1])
                    return CompletedProcess([], 0, answer, "")
                return super().shell(serial, cmd, check)

        with (
            tempfile.TemporaryDirectory() as folder,
            patch("debloat.android.guided.load_uad", return_value={}),
            patch.dict("os.environ", {"DEBLOAT_HOME": folder}),
        ):
            phone = Delayed(installed={"com.glance.internet", "com.sample.extra"})
            run = workflow(phone, phone.device_list[0], Path(folder))
            next(run)
            run.send("go")
            run.send("apply")
            run.send("restart")
            phone.rebooted = False
            with self.assertRaises(StopIteration):
                run.send("undo")
            self.assertEqual(phone.install_calls, ["com.glance.internet"])
            store = json.loads((Path(folder) / "state.json").read_text())
            self.assertFalse(store["devices"]["android:SERIAL1"]["removed"])

    def test_deletion_never_carries_over_to_next_round(self):
        from tests.fakes import FakeAdb

        class TwoRounds(FakeAdb):
            def shell(self, serial, cmd, check=False):
                if cmd.startswith("pm uninstall "):
                    calls.append(cmd)
                return super().shell(serial, cmd, check)

        calls = []
        with (
            tempfile.TemporaryDirectory() as folder,
            patch("debloat.android.guided.load_uad", return_value={}),
            patch.dict("os.environ", {"DEBLOAT_HOME": folder}),
        ):
            phone = TwoRounds(installed={"com.glance.internet", "com.facebook.appmanager"})
            run = workflow(phone, phone.device_list[0], Path(folder))
            next(run)
            for name, mode in [("com.glance.internet", "delete data"), ("com.facebook.appmanager", "apply")]:
                phone.rebooted = False
                self.assertEqual(run.send(name)["kind"], "confirm")
                self.assertEqual(run.send(mode)["kind"], "restart")
                self.assertEqual(run.send("restart")["kind"], "health")
                self.assertEqual(run.send("ok")["kind"], "report")
                if mode == "delete data":
                    self.assertEqual(run.send("yes")["kind"], "review")
            self.assertEqual(
                calls,
                [
                    "pm uninstall --user 0 com.glance.internet",
                    "pm uninstall -k --user 0 com.facebook.appmanager",
                ],
            )
            run.close()

    def test_more_rounds_share_one_restart_check_and_undo(self):
        from tests.fakes import FakeAdb

        reboots = []

        class Batch(FakeAdb):
            def run(self, *args, **kwargs):
                if args[-1] == "reboot":
                    reboots.append(args)
                return super().run(*args, **kwargs)

            def shell(self, serial, cmd, check=False):
                from subprocess import CompletedProcess
                if cmd.startswith("cmd package install-existing"):
                    package = cmd.split()[-1]
                    self.installed.add(package)
                    return CompletedProcess([], 0, f"Package {package} installed for user: 0", "")
                return super().shell(serial, cmd, check)

        with (
            tempfile.TemporaryDirectory() as folder,
            patch("debloat.android.guided.load_uad", return_value={}),
            patch.dict("os.environ", {"DEBLOAT_HOME": folder}),
        ):
            phone = Batch(installed={"com.glance.internet", "com.facebook.appmanager"})
            run = workflow(phone, phone.device_list[0], Path(folder))
            next(run)
            phone.rebooted = False
            self.assertEqual(run.send("com.glance.internet")["kind"], "confirm")
            page = run.send("apply")
            self.assertEqual((page["kind"], page["waiting"]), ("restart", 0))
            self.assertIn("more", page["choices"])
            review = run.send("more")
            self.assertEqual(review["kind"], "review")
            self.assertNotIn("com.glance.internet", {r["package"] for r in review["rows"]})
            self.assertEqual(run.send("com.facebook.appmanager")["kind"], "confirm")
            page = run.send("apply")
            self.assertEqual((page["kind"], page["waiting"]), ("restart", 1))
            self.assertEqual(reboots, [])
            health = run.send("restart")
            self.assertEqual((health["kind"], len(reboots)), ("health", 1))
            # One undo covers both rounds.
            phone.rebooted = False
            with self.assertRaisesRegex(StopIteration, "Check the phone again"):
                run.send("undo")
            self.assertTrue({"com.glance.internet", "com.facebook.appmanager"} <= phone.installed)

    def test_stopping_after_more_says_rounds_are_unchecked(self):
        from tests.fakes import FakeAdb

        with (
            tempfile.TemporaryDirectory() as folder,
            patch("debloat.android.guided.load_uad", return_value={}),
            patch.dict("os.environ", {"DEBLOAT_HOME": folder}),
        ):
            phone = FakeAdb(installed={"com.glance.internet", "com.facebook.appmanager"})
            run = workflow(phone, phone.device_list[0], Path(folder))
            next(run)
            run.send("com.glance.internet")
            run.send("apply")
            run.send("more")
            with self.assertRaises(StopIteration) as end:
                run.send("cancel")
            self.assertIn("1 earlier round stayed applied without a restart", str(end.exception.value))

    def test_review_names_pop_up_holders_kept_on_purpose(self):
        def row(code, package, name):
            return dict(
                code=code, package=package, name=name, group="A3" if code[0] == "A" else "Keep",
                subgroup="Pop-ups", downloaded=False, disabled=False, source="UAD-ng",
                action="restrict", reason="", check=False,
            )

        rows = [row("A1", "com.weather", "Weather"), row("K1", "com.android.incallui", "In-call screen")]
        info = dict(summary="", protected=set(), busy=set(), sdk=21,
                    overlays={"com.weather", "com.android.incallui", "com.miui.powerkeeper"})
        text = review_text(info, {}, rows, Path("session"))
        self.assertIn("Pop-ups kept on purpose · In-call screen, com.miui.powerkeeper", text)
        info["overlays"] = {"com.weather"}
        self.assertNotIn("kept on purpose", review_text(info, {}, rows, Path("session")))


class GroupSelectionTests(unittest.TestCase):
    def test_removing_an_app_drops_its_background_limit(self):
        from debloat.android.guided import choose

        rows = [
            dict(code="P1", group="Personal", package="com.music", name="Music", action="uninstall", subgroup=""),
            dict(code="C1", group="C", package="com.music", name="Music", action="background", subgroup=""),
            dict(code="C2", group="C", package="com.news", name="News", action="background", subgroup=""),
        ]
        info = dict(installed={"com.music", "com.news"}, sdk=33)
        chosen, *_ = choose("P1 + C1 + C2", rows, info)
        self.assertEqual([r["code"] for r in chosen], ["P1", "C2"])


class UndoAcrossRoundsTests(unittest.TestCase):
    """The same app changed in two rounds that share one restart must return to its first state."""

    def limiter(self):
        from subprocess import CompletedProcess
        from tests.fakes import FakeAdb

        class Limits(FakeAdb):
            modes = {"RUN_IN_BACKGROUND": "allow", "RUN_ANY_IN_BACKGROUND": "allow"}
            bucket = "10"

            def shell(self, serial, cmd, check=False):
                words = cmd.split()
                if cmd.startswith("cmd appops get com.sample.music") and words[4] in self.modes:
                    return CompletedProcess([], 0, f"{words[4]}: {self.modes[words[4]]}", "")
                if cmd.startswith("cmd appops set com.sample.music"):
                    self.modes = {**self.modes, words[4]: words[5]}
                    return CompletedProcess([], 0, "", "")
                if cmd.startswith("am get-standby-bucket"):
                    return CompletedProcess([], 0, self.bucket, "")
                if cmd.startswith("am set-standby-bucket"):
                    self.bucket = {"active": "10", "restricted": "45"}[words[3]]
                    return CompletedProcess([], 0, "", "")
                return super().shell(serial, cmd, check)

        return Limits(installed={"com.sample.music", "com.glance.internet"}, system={"com.glance.internet"})

    def limit_twice(self, run):
        next(run)
        for last in (False, True):
            self.assertEqual(run.send("C1")["kind"], "confirm")
            self.assertEqual(run.send("apply")["kind"], "restart")
            if not last:
                self.assertEqual(run.send("more")["kind"], "review")

    def assert_original(self, phone):
        self.assertEqual(phone.modes, {"RUN_IN_BACKGROUND": "allow", "RUN_ANY_IN_BACKGROUND": "allow"})
        self.assertEqual(phone.bucket, "10")

    def test_desktop_undo_restores_the_first_state(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            patch("debloat.android.guided.load_uad", return_value={}),
            patch.dict("os.environ", {"DEBLOAT_HOME": folder}),
        ):
            phone = self.limiter()
            run = workflow(phone, phone.device_list[0], Path(folder))
            self.limit_twice(run)
            self.assertEqual(run.send("restart")["kind"], "health")
            phone.rebooted = False
            with self.assertRaises(StopIteration):
                run.send("undo")
            self.assert_original(phone)

    def test_phone_undo_after_restart_restores_the_first_state(self):
        from debloat.android import guided, pending
        from debloat.android.local import LocalAdb
        from tests.ui_demo import DemoBridge

        with (
            tempfile.TemporaryDirectory() as home,
            patch("debloat.android.guided.load_uad", return_value={}),
            patch.dict("os.environ", {"DEBLOAT_HOME": home}),
        ):
            phone = self.limiter()
            adb = LocalAdb(DemoBridge(phone))
            device = Device("local", "device", "samsung", "SM-G991B", "14")
            folder = Path(home) / "session"
            folder.mkdir()
            run = workflow(adb, device, folder)
            self.limit_twice(run)
            run.close()
            run = guided.resume(adb, device, pending.load())
            self.assertEqual(next(run)["kind"], "health")
            with self.assertRaises(StopIteration):
                run.send("undo")
            self.assert_original(phone)

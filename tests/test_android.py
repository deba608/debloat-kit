import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from debloat.android.adb import Adb, AdbError, Device, is_wireless, parse_devices, parse_mdns, parse_package_list, wireless_address
from debloat.android.catalog import AndroidPackage
from debloat.android.planner import build_plan, is_protected, undo_status
from debloat.engine import RunLock
from tests.fakes import SAFE_THREE, FakeAdb, run_cli


def make_entry(package, rating="safe", oems=("any",)):
    return AndroidPackage(
        package=package,
        name=package.split(".")[-1].title(),
        vendor="Test",
        category="test",
        rating=rating,
        oems=tuple(oems),
        reason="Test entry.",
    )


class RecordingShellAdb(Adb):
    def __init__(self, results):
        super().__init__(executable="fake-adb")
        self.results = list(results)
        self.calls = []

    def shell(self, serial, *args, check=True):
        self.calls.append(args)
        return self.results.pop(0)


def proc(stdout="", returncode=0, stderr=""):
    return SimpleNamespace(stdout=stdout, stderr=stderr, returncode=returncode)


class AdbParsingTests(unittest.TestCase):
    def test_phone_app_and_shizuku_are_protected(self):
        packages = {"io.github.deba608.debloatkit", "moe.shizuku.privileged.api"}
        self.assertTrue(all(is_protected(package) for package in packages))
        plan = build_plan([make_entry(p) for p in packages], packages, only=packages)
        self.assertEqual([row.planned for row in plan], [False, False])

    def test_parse_devices(self):
        output = (
            "* daemon not running; starting now at tcp:5037\n"
            "List of devices attached\n"
            "R58M123\tdevice\n"
            "192.168.1.7:5555\tunauthorized\n"
            "emulator-5554\toffline\n\n"
        )
        devices = parse_devices(output)
        self.assertEqual([(d.serial, d.state) for d in devices], [
            ("R58M123", "device"),
            ("192.168.1.7:5555", "unauthorized"),
            ("emulator-5554", "offline"),
        ])

    def test_long_devices_does_not_treat_model_as_serial(self):
        output = "adb-USB (2)._tcp    device product:demo model:Test device:test transport_id:5\n"
        self.assertEqual(parse_devices(output), [Device("adb-USB (2)._tcp", "device")])

    def test_parse_devices_with_spaces_in_serial(self):
        output = "List of devices attached\nadb-R5 (2)._adb-tls-connect._tcp\tdevice\n"
        self.assertEqual(
            [(d.serial, d.state) for d in parse_devices(output)],
            [("adb-R5 (2)._adb-tls-connect._tcp", "device")],
        )

    def test_wireless_address(self):
        for good in ("192.168.1.50:37891", "pixel.local:5555", "[fe80::1%wlan0]:40000"):
            self.assertEqual(wireless_address(" " + good + " "), good)
        for bad in ("", "192.168.1.50", "192.168.1.50:0", "1.2.3.4:70000", "-s:5", "a b:5", "1.2.3.4:5;rm"):
            with self.assertRaises(AdbError):
                wireless_address(bad)
        self.assertTrue(is_wireless("192.168.1.7:5555"))
        self.assertTrue(is_wireless("adb-R5 (2)._adb-tls-connect._tcp"))
        self.assertFalse(is_wireless("R58M123"))

    def test_parse_mdns(self):
        output = (
            "List of discovered mdns services\n"
            "adb-0L03211R11001D26-HEnrO3\t_adb-tls-connect._tcp\t172.20.10.3:38329\n"
            "adb-0L03211R11001D26-HEnrO3\t_adb-tls-connect._tcp.\t172.20.10.3:38329\n"
            "studio-x5Ttb\t_adb-tls-pairing._tcp\t172.20.10.3:41011\n"
            "garbage line\n"
        )
        self.assertEqual(parse_mdns(output), {"pair": ["172.20.10.3:41011"], "connect": ["172.20.10.3:38329"]})

    def test_one_phone_connected_twice_is_listed_once(self):
        name = "adb-0L03211R11001D26-HEnrO3._adb-tls-connect._tcp"
        listing = proc(f"List of devices attached\n172.20.10.3:41417\tdevice\n{name}\tdevice\n10.0.0.9:5555\tdevice\n")
        adb = RecordingShellAdb([proc("0L03211R11001D26"), proc("OTHER123")])
        adb.run = lambda *args, **kwargs: listing
        self.assertEqual([d.serial for d in adb.devices()], [name, "10.0.0.9:5555"])
        self.assertEqual(adb.calls, [("getprop", "ro.serialno")] * 2)
        # Without an mDNS-named connection, nothing is asked.
        adb = RecordingShellAdb([])
        adb.run = lambda *args, **kwargs: proc("List of devices attached\n172.20.10.3:41417\tdevice\n")
        self.assertEqual([d.serial for d in adb.devices()], ["172.20.10.3:41417"])

    def test_pair_and_connect_read_adb_text(self):
        adb = Adb(executable="fake-adb")
        calls = []
        def run(*args, **kwargs):
            calls.append(args)
            return answers.pop(0)
        adb.run = run
        answers = [proc("Successfully paired to 192.168.1.50:37123 [guid=adb-X]")]
        adb.pair("192.168.1.50:37123", "123456")
        self.assertEqual(calls[-1], ("pair", "192.168.1.50:37123", "123456"))
        with self.assertRaisesRegex(AdbError, "6-digit"):
            adb.pair("192.168.1.50:37123", "12ab")
        answers = [proc("Failed: Wrong password or connection was dropped.", returncode=1)]
        with self.assertRaisesRegex(AdbError, "Wrong password"):
            adb.pair("192.168.1.50:37123", "123456")
        answers = [proc("connected to 192.168.1.50:37891"), proc("already connected to 192.168.1.50:37891")]
        adb.connect("192.168.1.50:37891")
        adb.connect("192.168.1.50:37891")
        self.assertEqual(calls[-1], ("connect", "192.168.1.50:37891"))
        def slow(*args, **kwargs):
            raise subprocess.TimeoutExpired(args, 20)
        with patch("subprocess.run", side_effect=slow), patch.object(Adb, "available", True), \
                self.assertRaisesRegex(AdbError, "no answer from the phone.*same Wi-Fi"):
            Adb(executable="fake-adb").connect("192.168.1.50:37891")
        # adb connect exits 0 when it fails.
        answers = [proc("failed to connect to '192.168.1.50:37891': Connection refused")]
        with self.assertRaisesRegex(AdbError, "Connection refused"):
            adb.connect("192.168.1.50:37891")

    def test_parse_package_list(self):
        output = "package:com.facebook.katana\npackage:com.google.android.gms\nnoise\npackage:\n"
        self.assertEqual(parse_package_list(output), {"com.facebook.katana", "com.google.android.gms"})

    def test_device_helpers(self):
        device = Device("R58M123", "device", "Samsung", "SM-G991B", "14")
        self.assertEqual(device.oem, "samsung")
        self.assertEqual(device.label, "Samsung SM-G991B (Android 14)")
        self.assertNotIn("serial", device.to_dict())

    def test_uninstall_does_not_retry_with_unapproved_command(self):
        adb = RecordingShellAdb([
            proc("Failure [DELETE_FAILED_INTERNAL_ERROR]"),
            proc("Success"),
        ])
        ok, message = adb.uninstall_user("SERIAL", "com.facebook.katana")
        self.assertFalse(ok)
        self.assertIn("Failure", message)
        self.assertEqual(adb.calls[0], ("pm", "uninstall", "-k", "--user", "0", "com.facebook.katana"))
        self.assertEqual(len(adb.calls), 1)

    def test_system_packages_queries_user_0(self):
        adb = RecordingShellAdb([proc("package:com.facebook.katana")])
        self.assertEqual(adb.system_packages("SERIAL"), {"com.facebook.katana"})
        self.assertEqual(adb.calls[0], ("pm", "list", "packages", "-s", "--user", "0"))

    def test_uninstall_success_first_try(self):
        adb = RecordingShellAdb([proc("Success")])
        ok, message = adb.uninstall_user("SERIAL", "com.facebook.katana")
        self.assertTrue(ok)
        self.assertEqual(len(adb.calls), 1)

    def test_uninstall_failure_message(self):
        adb = RecordingShellAdb([
            proc("Failure [DELETE_FAILED_INTERNAL_ERROR]"),
            proc("Failure [DELETE_FAILED_INTERNAL_ERROR]"),
        ])
        ok, message = adb.uninstall_user("SERIAL", "com.facebook.katana")
        self.assertFalse(ok)
        self.assertIn("Failure", message)

    def test_install_existing_success(self):
        adb = RecordingShellAdb([proc("Package com.facebook.katana installed for user: 0")])
        ok, _ = adb.install_existing("SERIAL", "com.facebook.katana")
        self.assertTrue(ok)
        self.assertEqual(adb.calls[0], ("cmd", "package", "install-existing", "--user", "0", "com.facebook.katana"))

    def test_install_existing_detects_failure(self):
        adb = RecordingShellAdb([
            proc("Failure [not installed for 0]"),
            proc("Failure [not installed for 0]"),
        ])
        ok, message = adb.install_existing("SERIAL", "com.example.gone")
        self.assertFalse(ok)
        self.assertIn("not installed", message)
        self.assertEqual(len(adb.calls), 1)


class AndroidPlannerTests(unittest.TestCase):
    def test_protected_packages(self):
        for package in (
            "com.android.systemui",
            "com.android.settings",
            "com.google.android.gms",
            "com.android.vending",
            "com.google.android.webview",
            "com.android.providers.telephony",
            "com.android.wifi.resources",
            "com.qualcomm.qti.services",
            "android",
        ):
            self.assertTrue(is_protected(package), package)
        for package in ("com.facebook.katana", "com.google.android.youtube", "com.samsung.android.app.spage"):
            self.assertFalse(is_protected(package), package)

    def test_safe_profile_only_selects_safe_installed_apps(self):
        entries = [
            make_entry("com.test.safe", "safe"),
            make_entry("com.test.advanced", "advanced"),
            make_entry("com.test.never", "never"),
            make_entry("com.test.samsung", "safe", ("samsung",)),
        ]
        installed = {"com.test.safe", "com.test.advanced", "com.test.never", "com.test.samsung", "com.test.unknown"}
        plan = build_plan(entries, installed, profile="safe", oem="samsung")
        planned = [c.entry.package for c in plan if c.planned]
        self.assertEqual(planned, ["com.test.safe", "com.test.samsung"])
        reasons = {c.entry.package: c.skip_reason for c in plan if not c.planned}
        self.assertIn("advanced", reasons["com.test.advanced"])
        self.assertIn("never", reasons["com.test.never"])

    def test_advanced_profile_includes_advanced(self):
        entries = [make_entry("com.test.safe"), make_entry("com.test.advanced", "advanced")]
        installed = {"com.test.safe", "com.test.advanced"}
        plan = build_plan(entries, installed, profile="advanced")
        self.assertEqual([c.entry.package for c in plan if c.planned], ["com.test.safe", "com.test.advanced"])

    def test_skip_non_matching_oem(self):
        entries = [make_entry("com.test.samsung", "safe", ("samsung",)), make_entry("com.test.any", "safe")]
        plan = build_plan(entries, {"com.test.samsung", "com.test.any"}, profile="safe", oem="xiaomi")
        self.assertEqual([c.entry.package for c in plan if c.planned], ["com.test.any"])

    def test_only_and_exclude(self):
        entries = [make_entry("com.test.a"), make_entry("com.test.b"), make_entry("com.test.c")]
        installed = {"com.test.a", "com.test.b", "com.test.c"}
        plan = build_plan(entries, installed, only={"com.test.a", "com.test.b"}, exclude={"com.test.b"})
        self.assertEqual([c.entry.package for c in plan if c.planned], ["com.test.a"])
        reasons = {c.entry.package: c.skip_reason for c in plan if not c.planned}
        self.assertEqual(reasons["com.test.b"], "excluded")
        self.assertEqual(reasons["com.test.c"], "not selected")

    def test_protected_guard_beats_safe_rating_and_only(self):
        entries = [make_entry("com.google.android.gms", "safe")]
        plan = build_plan(entries, {"com.google.android.gms"}, only={"com.google.android.gms"})
        self.assertFalse(plan[0].planned)
        self.assertEqual(plan[0].skip_reason, "protected core package")


    def test_user_installed_app_needs_explicit_selection(self):
        entries = [make_entry("com.test.a")]
        plan = build_plan(entries, {"com.test.a"}, system=set())
        self.assertFalse(plan[0].planned)
        self.assertEqual(plan[0].skip_reason, "not preinstalled - select it with --only")
        plan = build_plan(entries, {"com.test.a"}, system=set(), only={"com.test.a"})
        self.assertTrue(plan[0].planned)

    def test_only_does_not_upgrade_rating_of_user_installed_app(self):
        plan = build_plan([make_entry("com.test.a", "advanced")], {"com.test.a"}, system=set(), only={"com.test.a"})
        self.assertFalse(plan[0].planned)
        self.assertIn("advanced rating", plan[0].skip_reason)

    def test_undo_status(self):
        self.assertEqual(undo_status("com.test.a", set()), "uncertain")
        self.assertEqual(undo_status("com.test.a", {"com.test.a"}), "automatic")


class AndroidCliTests(unittest.TestCase):
    def setUp(self):
        local = patch("debloat.android.guided.load_uad", return_value={})
        local.start()
        self.addCleanup(local.stop)
        self.tmp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {"DEBLOAT_HOME": self.tmp.name})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.addCleanup(self.tmp.cleanup)

    def run_with(self, fake, argv, **kwargs):
        with patch("debloat.android.commands.get_adb", return_value=fake):
            return run_cli(argv, **kwargs) if kwargs else run_cli(argv)

    def approved(self, fake, flags=(), selection=None):
        # Exercise fresh selection, data retention, optional refusal, reboot and verification.
        selection = selection or " + ".join(sorted(fake.installed & SAFE_THREE))
        def confirm(prompt):
            return {"Your selection": "none" if fake.uninstall_calls else selection, "apply / delete data / cancel": "apply",
                    "restart / more / stop":"restart", "ok / undo / stop":"ok","ok / undo tier / undo / stop":"ok","yes / no":"no"}.get(prompt.split(" >")[0],"no")
        with patch("builtins.input", side_effect=confirm):
            return self.run_with(fake, ["android","apply",*flags])

    def test_yes_cannot_skip_review(self):
        fake = FakeAdb(installed=SAFE_THREE)
        code, _, err = self.run_with(fake, ["android","apply","--yes"])
        self.assertEqual(code,1)
        self.assertIn("fresh approval",err)
        self.assertFalse(fake.uninstall_calls)

    def plan_json(self, fake, extra=()):
        code, out, err = self.run_with(fake, ["android", "plan", "--json", *extra])
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def test_doctor_ok_and_unauthorized(self):
        fake = FakeAdb()
        code, out, _ = self.run_with(fake, ["android", "doctor"])
        self.assertEqual(code, 0)
        self.assertIn("[ OK ]", out)
        self.assertIn("Samsung SM-G991B (Android 14)", out)

        fake = FakeAdb(devices=[Device("SERIAL1", "unauthorized")])
        code, out, _ = self.run_with(fake, ["android", "doctor"])
        self.assertEqual(code, 1)
        self.assertIn("unauthorized", out)

    def test_pair_and_connect_find_the_phone(self):
        fake = FakeAdb()
        code, _, err = self.run_with(fake, ["android", "connect"])
        self.assertEqual(code, 1)
        self.assertIn("No phone found", err)
        fake.mdns = {"pair": ["172.20.10.3:41011"], "connect": ["172.20.10.3:38329"]}
        code, out, err = self.run_with(fake, ["android", "pair", "123456"])
        self.assertEqual(code, 0, err)
        self.assertEqual(fake.paired, ("172.20.10.3:41011", "123456"))
        self.assertIn("connected to 172.20.10.3:38329", out)
        # Another phone advertising a connect port must not be picked after pairing.
        fake.device_list = []
        fake.mdns = {"pair": ["172.20.10.4:38649"], "connect": ["172.20.10.3:38329"]}
        clock = iter(range(0, 100, 5))
        with patch("debloat.android.commands.time.monotonic", lambda: next(clock)), \
                patch("debloat.android.commands.time.sleep"):
            code, out, err = self.run_with(fake, ["android", "pair", "151321"])
        self.assertEqual(code, 0, err)
        self.assertEqual(fake.device_list, [])
        self.assertIn("debloat android connect 172.20.10.4:PORT", out)
        fake.mdns = {"pair": [], "connect": ["10.0.0.2:5555", "10.0.0.3:5555"]}
        code, _, err = self.run_with(fake, ["android", "connect"])
        self.assertEqual(code, 1)
        self.assertIn("Several phones", err)

    def test_pair_without_a_code_or_input_explains_what_to_do(self):
        fake = FakeAdb()
        with patch("builtins.input", side_effect=EOFError):
            code, _, err = self.run_with(fake, ["android", "pair", "192.168.1.50:37123"])
        self.assertEqual(code, 1)
        self.assertIn("pairing code", err)
        self.assertFalse(hasattr(fake, "paired"))

    def test_pair_and_connect_commands(self):
        fake = FakeAdb()
        clock = iter(range(0, 1000, 20))
        for target, value in (("monotonic", lambda: next(clock)), ("sleep", lambda seconds: None)):
            patcher = patch(f"debloat.android.commands.time.{target}", value)
            patcher.start()
            self.addCleanup(patcher.stop)
        code, out, _ = self.run_with(fake, ["android", "pair", "192.168.1.50:37123", "123456"])
        self.assertEqual((code, fake.paired), (0, ("192.168.1.50:37123", "123456")))
        self.assertIn("connect", out)
        with patch("builtins.input", return_value="654321"):
            code, _, _ = self.run_with(fake, ["android", "pair", "192.168.1.50:37123"])
        self.assertEqual(fake.paired[1], "654321")
        code, out, _ = self.run_with(fake, ["android", "connect", "192.168.1.50:37891"])
        self.assertEqual(code, 0)
        self.assertIn("connected to 192.168.1.50:37891", out)

    def test_scan_default_and_all(self):
        fake = FakeAdb(installed={"com.facebook.katana", "com.google.android.gms", "com.example.unknown"})
        code, out, _ = self.run_with(fake, ["android", "scan"])
        self.assertEqual(code, 0)
        self.assertIn("com.facebook.katana", out)
        self.assertIn("com.google.android.gms", out)
        self.assertNotIn("com.example.unknown", out)

        code, out, _ = self.run_with(fake, ["android", "scan", "--all"])
        self.assertEqual(code, 0)
        self.assertIn("com.example.unknown", out)
        self.assertIn("unknown", out)

        code, out, _ = self.run_with(fake, ["android", "scan", "--json"])
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["platform"], "android")
        self.assertTrue(all("com.example" not in row["package"] for row in payload["packages"]))

    def test_minimal_only_selects_preinstalled_ads_even_with_only(self):
        msa, analytics = "com.miui.msa.global", "com.miui.analytics"
        social = "com.facebook.katana"
        fake = FakeAdb(installed={msa, analytics, social}, devices=[Device("X", "device", "Xiaomi")])
        flags = ["--profile", "minimal"]
        plan = self.plan_json(fake, flags)
        self.assertEqual({row["package"] for row in plan["planned"]}, {msa})
        self.assertEqual(self.plan_json(fake, flags + ["--category", "social"])["planned"], [])
        fake.system.remove(analytics)
        flags += ["--only", msa, "--only", analytics, "--only", social]
        self.assertEqual([row["package"] for row in self.plan_json(fake, flags)["planned"]], [msa])
        code, _, err = self.approved(fake, flags, "go")
        self.assertEqual(code, 0, err)
        self.assertEqual(fake.uninstall_calls, [msa])

    def test_minimal_rechecks_preinstalled_status_after_confirmation(self):
        msa = "com.miui.msa.global"
        fake = FakeAdb(installed={msa}, devices=[Device("X", "device", "Xiaomi")])

        def confirm(prompt):
            fake.system.clear()
            return "go" if "Your selection" in prompt else "apply"

        with patch("builtins.input", side_effect=confirm):
            code, _, _ = self.run_with(fake, ["android", "apply", "--profile", "minimal"])
        self.assertNotEqual(code, 0)
        self.assertFalse(fake.uninstall_calls)

    def test_category_union_preserves_exclusions_ratings_and_apply_hint(self):
        fake = FakeAdb(installed={"com.facebook.katana", "com.netflix.mediaclient",
                                  "com.instagram.android", "com.google.android.apps.photos", "com.google.android.gm"})
        flags = ["--category", "social", "--category", "media", "--exclude", "com.instagram.android"]
        expected = {"com.facebook.katana"}
        plan = self.plan_json(fake, flags)
        self.assertEqual({row["package"] for row in plan["skipped"] if row["group"]=="Recommended"}, expected)
        code, out, err = self.run_with(fake, ["android", "plan", *flags])
        self.assertEqual(code, 0, err)
        self.assertIn("debloat android apply " + " ".join(flags), out)
        code, _, err = self.approved(fake, flags, "R1")
        self.assertEqual(code, 0, err)
        self.assertCountEqual(fake.uninstall_calls, expected)

    def test_unknown_category_rejects_entire_apply_before_device_access(self):
        fake = FakeAdb(installed={"com.facebook.katana"})
        with patch.object(fake, "devices") as devices:
            code, _, err = self.run_with(fake, ["android", "apply", "--category", "social",
                                                "--category", "typo"])
        self.assertEqual(code, 1)
        self.assertIn("typo", err)
        devices.assert_not_called()
        self.assertFalse(fake.uninstall_calls)

    def test_plan_profiles(self):
        installed = {"com.facebook.katana", "com.google.android.apps.photos", "com.google.android.gms"}
        fake = FakeAdb(installed=installed)

        payload = self.plan_json(fake)
        self.assertEqual(payload["planned"], [])
        self.assertEqual(payload["profile"], "safe")
        for profile in ("safe","advanced"):
            rows = self.plan_json(fake, ["--profile",profile])["skipped"]
            groups = {row["package"]:row["group"] for row in rows}
            self.assertEqual(groups["com.google.android.apps.photos"],"Keep")  # Unknown gallery role
            self.assertEqual(groups["com.google.android.gms"],"Keep")
            self.assertEqual(groups["com.facebook.katana"],"Recommended")

    def test_plan_skips_user_installed_apps_unless_selected(self):
        fake = FakeAdb(installed={"com.facebook.katana"}, system=set())
        self.assertEqual(self.plan_json(fake)["planned"], [])
        selected = ["--only", "com.facebook.katana"]
        self.assertTrue(self.plan_json(fake, selected)["skipped"][0]["downloaded"])
        _, plan_out, _ = self.run_with(fake, ["android", "plan", *selected])
        with patch("builtins.input", side_effect=EOFError):
            _, apply_out, _ = self.run_with(fake, ["android", "apply", *selected])
        self.assertIn("Undo cannot restore", plan_out)
        self.assertIn("Undo cannot restore", apply_out)

    def test_plan_suggestion_keeps_exclude(self):
        fake = FakeAdb(installed={"com.facebook.katana", "com.facebook.appmanager"})
        code, out, err = self.run_with(fake, ["android", "plan", "--exclude", "com.facebook.appmanager"])
        self.assertEqual(code, 0, err)
        self.assertIn("apply --exclude com.facebook.appmanager", out)

    def test_plan_only_exclude_and_unknown(self):
        fake = FakeAdb(installed={"com.facebook.katana", "com.google.android.apps.photos"})
        payload = self.plan_json(fake, ["--profile", "advanced", "--only", "com.google.android.apps.photos"])
        self.assertEqual(payload["planned"], [])
        self.assertIn("com.google.android.apps.photos", [r["package"] for r in payload["skipped"] if r["group"]=="Keep"])

        payload = self.plan_json(fake, ["--exclude", "com.facebook.katana"])
        self.assertEqual(payload["planned"], [])

        code, out, err = self.run_with(fake, ["android", "plan", "--only", "com.example.nope"])
        self.assertEqual(code, 1)
        self.assertIn("Unknown package", err)
        self.assertIn("com.example.nope", err)

    def test_plan_with_multiple_devices_requires_selection(self):
        fake = FakeAdb(
            installed={"com.facebook.katana"},
            devices=[Device("A", "device", "samsung", "S1", "14"), Device("B", "device", "google", "Pixel", "15")],
        )
        code, _, err = self.run_with(fake, ["android", "plan"])
        self.assertEqual(code, 1)
        self.assertIn("Multiple devices", err)

        code, out, err = self.run_with(fake, ["android", "plan", "--device", "A", "--json"])
        self.assertEqual(code, 0, err)
        self.assertNotIn("serial",json.loads(out)["device"])

    def test_apply_requires_confirmation(self):
        fake = FakeAdb(installed={"com.facebook.katana"})
        with patch("builtins.input", side_effect=EOFError):
            code, out, _ = self.run_with(fake, ["android", "apply"])
        self.assertEqual(code, 1)
        self.assertIn("Aborted", out)
        self.assertEqual(fake.uninstall_calls, [])
        self.assertFalse((Path(self.tmp.name) / "state.json").exists())

    def test_apply_and_restore_roundtrip(self):
        fake = FakeAdb(installed={"com.facebook.katana", "com.google.android.apps.photos"})
        code, out, err = self.approved(fake)
        self.assertEqual(code, 0, err)
        self.assertEqual(fake.uninstall_calls, ["com.facebook.katana"])
        self.assertIn("com.facebook.katana", out)

        backups = list((Path(self.tmp.name) / "backups").glob("backup-android-SERIAL1-*.json"))
        self.assertEqual(len(backups), 1)
        backup = json.loads(backups[0].read_text(encoding="utf-8"))
        self.assertEqual(backup["removed"][0]["package"], "com.facebook.katana")
        self.assertEqual(backup["device_id"], "SERIAL1")

        state = json.loads((Path(self.tmp.name) / "state.json").read_text(encoding="utf-8"))
        bucket = state["devices"]["android:SERIAL1"]
        self.assertEqual([row["package"] for row in bucket["removed"]], ["com.facebook.katana"])

        code, out, _ = self.run_with(fake, ["android", "restore", "--list"])
        self.assertEqual(code, 0)
        self.assertIn("com.facebook.katana", out)

        code, out, err = self.run_with(fake, ["android", "restore", "--all"])
        self.assertEqual(code, 0, err)
        self.assertIn("[restored] com.facebook.katana", out)
        self.assertIn("com.facebook.katana", fake.installed)
        state = json.loads((Path(self.tmp.name) / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["devices"]["android:SERIAL1"]["removed"], [])

        code, out, _ = self.run_with(fake, ["android", "restore", "--all"])
        self.assertEqual(code, 0)
        self.assertIn("Nothing to restore.", out)

    def test_apply_records_failure(self):
        fake = FakeAdb(installed={"com.facebook.katana"}, uninstall_fail={"com.facebook.katana"})
        code, out, _ = self.approved(fake)
        self.assertEqual(code, 1)
        self.assertIn("failed", out)
        state = json.loads((Path(self.tmp.name) / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["devices"]["android:SERIAL1"]["removed"], [])
        backups = list((Path(self.tmp.name) / "backups").glob("backup-android-SERIAL1-*.json"))
        backup = json.loads(backups[0].read_text(encoding="utf-8"))
        self.assertEqual(backup["failed"][0]["package"], "com.facebook.katana")

    def read_backup(self):
        path = next((Path(self.tmp.name) / "backups").glob("*.json"))
        return json.loads(path.read_text(encoding="utf-8"))

    def recorded(self):
        state = json.loads((Path(self.tmp.name) / "state.json").read_text(encoding="utf-8"))
        return [row["package"] for row in state["devices"]["android:SERIAL1"]["removed"]]

    def planned_order(self, fake):
        return ["com.facebook.appmanager", "com.facebook.katana", "com.netflix.mediaclient"]

    def test_apply_continues_after_timeout(self):
        fake = FakeAdb(installed=SAFE_THREE)
        first, *rest = self.planned_order(fake)
        fake.uninstall_raise = {first: AdbError("ADB command timed out")}
        code, _, _ = self.approved(fake)
        self.assertEqual(code, 1)
        backup = self.read_backup()
        self.assertEqual([row["package"] for row in backup["failed"]], [first])
        self.assertEqual([row["package"] for row in backup["removed"]], rest)
        self.assertEqual(backup["not_attempted"], [])
        self.assertEqual(self.recorded(), rest)

    def test_timeout_but_app_gone_is_removed(self):
        class GoneAdb(FakeAdb):
            def uninstall_user(self, serial, package):
                self.installed.discard(package)
                raise AdbError("ADB command timed out")

        fake = GoneAdb(installed={"com.facebook.katana", "com.example.other"})
        code, out, err = self.approved(fake)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.recorded(), ["com.facebook.katana"])

    def test_timeout_and_rescan_fails(self):
        fake = FakeAdb(
            installed={"com.facebook.katana"},
            uninstall_raise={"com.facebook.katana": AdbError("ADB command timed out")},
            rescan_fails=True,
        )
        code, _, _ = self.approved(fake)
        self.assertEqual(code, 1)
        self.assertIn("status unknown", self.read_backup()["failed"][0]["error"])
        self.assertEqual(self.recorded(), [])

    def test_empty_rescan_is_not_proof_of_removal(self):
        class EmptyAdb(FakeAdb):
            def uninstall_user(self, serial, package):
                self.installed.clear()
                raise AdbError("ADB command timed out")

        code, _, _ = self.approved(EmptyAdb(installed={"com.facebook.katana"}))
        self.assertEqual(code, 1)
        self.assertIn("status unknown", self.read_backup()["failed"][0]["error"])

    def test_disconnect_stops_apply(self):
        fake = FakeAdb(installed=SAFE_THREE)
        first, *rest = self.planned_order(fake)
        fake.disconnect_on = first
        code, out, _ = self.approved(fake)
        self.assertEqual(code, 1)
        self.assertEqual(fake.uninstall_calls, [first])
        backup = self.read_backup()
        self.assertEqual([row["package"] for row in backup["failed"]], [first])
        self.assertEqual([row["package"] for row in backup["not_attempted"]], rest)
        self.assertEqual(len(backup["not_attempted"]), 2)
        self.assertIn("status unknown", backup["failed"][0]["error"])

    def test_returned_failure_but_app_gone_is_removed(self):
        class GoneAdb(FakeAdb):
            def uninstall_user(self, serial, package):
                self.installed.discard(package)
                return False, "Failure [not installed for 0]"

        fake = GoneAdb(installed={"com.facebook.katana", "com.example.other"})
        code, out, err = self.approved(fake)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.recorded(), ["com.facebook.katana"])

    def test_ctrl_c_with_app_gone_records_removal(self):
        class GoneAdb(FakeAdb):
            def uninstall_user(self, serial, package):
                self.installed.discard(package)
                raise KeyboardInterrupt

        code, _, _ = self.approved(GoneAdb(installed=SAFE_THREE))
        self.assertEqual(code, 130)
        self.assertEqual(len(self.recorded()), 1)
        self.assertEqual(len(self.read_backup()["not_attempted"]), 2)

    def test_ctrl_c_during_status_check_is_recorded(self):
        class InterruptedCheckAdb(FakeAdb):
            def installed_packages(self, serial):
                if self.uninstall_calls:
                    raise KeyboardInterrupt
                return super().installed_packages(serial)

        for error in (KeyboardInterrupt(), AdbError("ADB command timed out")):
            with self.subTest(error=error), tempfile.TemporaryDirectory() as home:
                with patch.dict(os.environ, {"DEBLOAT_HOME": home}):
                    fake = InterruptedCheckAdb(
                        installed=SAFE_THREE, uninstall_raise={package: error for package in SAFE_THREE}
                    )
                    code, _, _ = self.approved(fake)
                    backup = json.loads(next((Path(home) / "backups").glob("*.json")).read_text(encoding="utf-8"))
                self.assertEqual(code, 130)
                self.assertIn("status unknown", backup["failed"][0]["error"])
                self.assertEqual(len(backup["not_attempted"]), 2)

    def test_ctrl_c_during_connection_check_is_recorded(self):
        class InterruptedCheckAdb(FakeAdb):
            def devices(self):
                if self.uninstall_calls:
                    raise KeyboardInterrupt
                return super().devices()

        fake = InterruptedCheckAdb(installed=SAFE_THREE, uninstall_fail=SAFE_THREE)
        code, _, _ = self.approved(fake)
        self.assertEqual(code, 130)
        self.assertEqual(len(self.read_backup()["failed"]), 1)
        self.assertEqual(len(self.read_backup()["not_attempted"]), 2)

    def test_cannot_record_start_stops_before_uninstall(self):
        from debloat import state as state_store
        real = state_store.save_backup

        def fail_start(backup, path=None):
            if path is not None:
                raise state_store.StateError("Could not record start")
            return real(backup, path)

        fake = FakeAdb(installed={"com.facebook.katana"})
        with patch("debloat.state.save_backup", fail_start):
            code, _, _ = self.approved(fake)
        self.assertEqual(code, 1)
        self.assertFalse(fake.uninstall_calls)
        self.assertEqual(self.recorded(), [])
        self.assertEqual([r["package"] for r in self.read_backup()["not_attempted"]], ["com.facebook.katana"])

    def test_backup_write_failure_keeps_state_record(self):
        from debloat import state as state_store
        real = state_store.save_backup

        def fail_update(backup, path=None):
            if backup["removed"]:
                raise state_store.StateError("Could not write backup")
            return real(backup, path)

        with patch("debloat.state.save_backup", fail_update):
            code, _, _ = self.approved(FakeAdb(installed={"com.facebook.katana"}))
        self.assertEqual(code, 1)
        self.assertEqual(self.recorded(), ["com.facebook.katana"])

    def test_wireless_serial_with_spaces_reaches_plan(self):
        serial = "adb-R5 (2)._adb-tls-connect._tcp"
        fake = FakeAdb(installed={"com.facebook.katana"}, devices=parse_devices(f"{serial}\tdevice\n"))
        code, out, err = self.run_with(fake, ["android", "plan", "--device", serial])
        self.assertEqual(code, 0, err)
        self.assertNotIn(serial, out)

    def test_ctrl_c_records_status(self):
        fake = FakeAdb(installed=SAFE_THREE)
        first, *rest = self.planned_order(fake)
        fake.uninstall_raise = {first: KeyboardInterrupt()}
        code, _, _ = self.approved(fake)
        self.assertEqual(code, 130)
        backup = self.read_backup()
        self.assertEqual([row["package"] for row in backup["failed"]], [first])
        self.assertEqual([row["package"] for row in backup["not_attempted"]], rest)

    def test_restore_rejects_wrong_phone_and_incomplete_backup_before_install(self):
        path = Path(self.tmp.name) / "restore.json"
        row = {"package": "com.facebook.katana"}
        for device_id, rows in (("OTHER", [row]), ("SERIAL1", [row, None])):
            fake = FakeAdb()
            path.write_text(json.dumps({"platform": "android", "device_id": device_id, "removed": rows}))
            code, _, err = self.run_with(fake, ["android", "restore", "--backup", str(path)])
            self.assertEqual(code, 1)
            self.assertIn("backup", err.lower())
            self.assertFalse(fake.installed)

    def test_restore_named_package_and_backup_file(self):
        fake = FakeAdb(installed={"com.facebook.katana"})
        code, out, err = self.approved(fake)
        self.assertEqual(code, 0, err)
        backup_path = next((Path(self.tmp.name) / "backups").glob("*.json"))

        fake2 = FakeAdb(installed=set())
        code, out, err = self.run_with(fake2, ["android", "restore", "--backup", str(backup_path)])
        self.assertEqual(code, 0, err)
        self.assertIn("[restored] com.facebook.katana", out)
        self.assertIn("com.facebook.katana", fake2.installed)

        fake3 = FakeAdb(installed=set(), install_fail={"com.facebook.katana"})
        code, out, _ = self.run_with(fake3, ["android", "restore", "com.facebook.katana"])
        self.assertEqual(code, 1)
        self.assertIn("failed", out)

    def removed_three(self):
        """Remove three packages, then return their recorded order."""
        code, _, err = self.approved(FakeAdb(installed=SAFE_THREE))
        self.assertEqual(code, 0, err)
        return self.recorded()

    def test_restore_continues_after_timeout(self):
        first, second, third = self.removed_three()
        fake = FakeAdb(install_raise={first: AdbError("ADB command timed out")})
        code, _, _ = self.run_with(fake, ["android", "restore", "--all"])
        self.assertEqual(code, 1)
        self.assertEqual(fake.installed, {second, third})
        self.assertEqual(self.recorded(), [first])

    def test_restore_saves_after_each_app(self):
        first, second, third = self.removed_three()
        fake = FakeAdb(install_raise={second: KeyboardInterrupt()})
        code, _, _ = self.run_with(fake, ["android", "restore", "--all"])
        self.assertEqual(code, 130)
        self.assertEqual(self.recorded(), [second, third])

    def test_restore_stops_on_disconnect(self):
        order = self.removed_three()
        fake = FakeAdb(disconnect_on=order[0])
        code, out, _ = self.run_with(fake, ["android", "restore", "--all"])
        self.assertEqual(code, 1)
        self.assertEqual(fake.install_calls, order[:1])
        self.assertEqual(self.recorded(), order)
        self.assertIn("Phone disconnected", out)

    def test_apply_refuses_while_another_run_is_active(self):
        fake = FakeAdb(installed={"com.facebook.katana"})
        with RunLock():
            code, _, err = self.approved(fake)
        self.assertEqual(code, 1)
        self.assertIn("Another Debloat Kit removal or restore is running", err)
        self.assertEqual(fake.uninstall_calls, [])

    def test_restore_usage_errors(self):
        fake = FakeAdb(installed=set())
        code, _, err = self.run_with(fake, ["android", "restore"])
        self.assertEqual(code, 1)
        self.assertIn("Nothing selected", err)


if __name__ == "__main__":
    unittest.main()

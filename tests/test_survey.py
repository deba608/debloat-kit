"""End-to-end read-only surveys against simulated Android shell transcripts."""

import tempfile
import unittest
from pathlib import Path
from subprocess import CompletedProcess

from debloat.android.adb import AdbError, Device
from debloat.android.survey import report, revalidate, survey

PM = "pm list packages --user 0"
TOP = "top -b -n 1 -m 10"


class Phone:
    def __init__(self):
        self.calls = []
        self.answers = {
            "getprop ro.product.brand": "vivo",
            "getprop ro.build.version.release": "16",
            "getprop ro.vivo.os.name": "OriginOS",
            "pm list users": "Users:\n UserInfo{0:PrivateOwner:13} running",
            "dumpsys device_policy": "Current Device Policy Manager state:\n com.admin/.Admin:",
            PM: "package:com.game\npackage:com.admin\npackage:com.music\npackage:com.photos",
            PM + " -s": "package:com.admin\npackage:com.game\npackage:com.photos",
            PM + " -3": "package:com.music",
            PM + " -f -u": (
                "package:/system/custom/app/foo/base.apk=com.game\n"
                "package:/data/app/base.apk=com.admin\npackage:/data/app/base.apk=com.music\n"
                "package:/system/app/base.apk=com.photos"
            ),
            "cmd role get-role-holders android.app.role.BROWSER": "com.music",
            "cmd appops query-op SYSTEM_ALERT_WINDOW allow": "com.game",
            "cmd package resolve-activity --brief -a android.intent.action.MAIN -c "
            "android.intent.category.LAUNCHER com.game": "com.game/.Main",
            TOP: "PID USER %CPU ARGS\n1 u0_a31 75.5 com.game:svc\n2 u0_a23 82 system_server",
            "dumpsys thermalservice": "Thermal Status: 2",
            "am get-standby-bucket com.game": "30",
            "cat /proc/uptime": "1500.1 200",
            "dumpsys meminfo": (
                "Total RSS by process:\n 10000K: com.game (pid 2)\n"
                "Total PSS by process:\n 2,048K: com.game (pid 2)\n"
                " 1024 kB: com.game:worker (pid 3)\n 4096K: com.game2 (pid 7)\n"
                "Total PSS by OOM adjustment:\n 2048K: com.game (pid 2)\n"
                "Used RAM: 2,048,000K"
            ),
            "dumpsys diskstats": (
                'Package Names: ["com.game"]\nApp Sizes: [1048576]\n'
                "App Data Sizes: [2097152]\nCache Sizes: [1048576]"
            ),
            "df /data": "/dev/dm-1 8192 5120 3072 65% /data",
            "cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_cur_freq": "533000\n1800000\n2400000",
        }

    def shell(self, serial, command, check=False):
        self.calls.append(command)
        if command.startswith("sleep ") and command != "sleep 10":
            self.answers["cat /proc/uptime"] = "180.1 200"
        return CompletedProcess(command, 0, self.answers.get(command, ""), "")


class SurveyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.phone = Phone()
        self.args = self.phone, Device("PrivateSerial", "device"), self.folder

    def test_managed_unsupported_or_unverified_device_stops(self):
        for policy in (
            "Profile Owner (User 10):",
            "Device Owner:\n admin=com.test/.A",
            "Permission Denial",
            "",
        ):
            self.phone.answers["dumpsys device_policy"] = policy
            with self.assertRaises(AdbError):
                survey(*self.args)
        self.phone.answers["getprop ro.build.version.sdk"] = "19"
        with self.assertRaisesRegex(AdbError, "Settings"):
            survey(*self.args)
        self.assertFalse(list(self.folder.iterdir()))

    def test_policy_lists_of_ordinary_apps_are_not_protected(self):
        from debloat.android.survey import policy_text, protect
        policy = (
            "Current Device Policy Manager state:\n"
            "    PersonalAppsSuspensionHelper\n"
            "      critical packages: 1 app\n"
            "        0: com.admin\n"
            "      SMS package: com.sms\n"
            "      Packages subject to suspension: 2 apps\n"
            "        0: com.game\n"
            "        1: com.music\n"
            "      Settings package: com.settings\n"
            "    vendor_disallowed_apps_managed_user: 1 app\n"
            "      0: com.notes\n"
        )
        text = policy_text(policy)
        self.assertIn("com.admin", text)
        self.assertIn("com.sms", text)
        self.assertIn("com.settings", text)
        self.assertNotIn("com.game", text)
        self.assertNotIn("com.notes", text)

        # 'cmd role' without get-role-holders: read 'dumpsys role', and skip the huge preferred-activities dump.
        installed = {"com.admin", "com.sms", "com.game", "com.music", "com.notes", "com.web", "com.settings"}
        answers = {
            "dumpsys role": (
                "roles=[\n  {\n    name=android.app.role.BROWSER\n    holders=com.web\n  }\n"
                "  {\n    name=android.app.role.SMS\n    holders=com.sms\n  }\n"
                "  {\n    name=android.app.role.CALL_SCREENING\n  }\n]"
            ),
            "dumpsys package preferred-activities": "\n".join(sorted(installed)),
        }
        asked = []
        def read(command, required=False):
            asked.append(command)
            return answers.get(command, "")
        info = protect(read, 33, installed, policy)
        self.assertTrue({"com.admin", "com.sms", "com.web", "com.settings"} <= info["protected"])
        self.assertFalse({"com.game", "com.music", "com.notes"} & info["protected"])
        self.assertNotIn("browser", info["unresolved_roles"])
        self.assertNotIn("dumpsys package preferred-activities", asked)
        self.assertEqual(asked.count("dumpsys role"), 1)

    def test_protection_path_classification_and_role_changes(self):
        info = survey(*self.args)
        self.assertEqual(info["sdk"], 36)
        self.assertIn("OriginOS", info["summary"])
        self.assertEqual(info["downloaded"], {"com.music", "com.game"})
        self.assertTrue({"com.photos", "com.admin", "com.music"} <= info["protected"])
        self.assertEqual(info["overlays"] & info["launchable"], {"com.game"})
        self.assertEqual(info["buckets"]["com.game"], 30)
        self.assertEqual(info["busy"], {"com.game"})
        self.assertIn("sleep 10", self.phone.calls)
        revalidate(*self.args[:2], info)
        self.phone.answers["settings get secure default_input_method"] = "com.game/.Keyboard"
        with self.assertRaises(AdbError):
            revalidate(*self.args[:2], info)

    def test_old_android_sdk_fallback_and_no_unavailable_commands(self):
        self.phone.answers.update(
            {
                "getprop ro.build.version.release": "5.1.1",
                "dumpsys activity activities": "Stack #0:\nTask u0 com.game/.Home",
                "appops get com.music SYSTEM_ALERT_WINDOW": "SYSTEM_ALERT_WINDOW: allow",
            }
        )
        info = survey(*self.args)
        self.assertEqual(info["sdk"], 22)
        self.assertFalse(info["restore"])
        self.assertIn("com.game", info["protected"])
        self.assertIn("com.music", info["overlays"])
        self.assertFalse(any(c.startswith("cmd ") for c in self.phone.calls))

    def test_reenabled_stop(self):
        info = survey(*self.args)
        (self.folder / "removal_log.csv").write_text(
            "time,package,group,action,result\nnow,com.game,A,disable,Success\n"
        )
        with self.assertRaisesRegex(AdbError, "com.game"):
            report(*self.args, info)
        self.assertEqual(info["reenabled"], {"com.game"})

    def test_attribution_privacy_and_round_baselines(self):
        info = survey(*self.args)
        (self.folder / "removal_log.csv").write_text(
            "time,package,group,action,result\nnow,com.game,A,uninstall,Success\n"
        )
        self.phone.answers.update(
            {
                PM: "package:com.admin\npackage:com.new\npackage:com.music",
                PM + " -s": "package:com.admin\npackage:com.new",
                "cat /proc/uptime": "170.5 0",
                "df /data": "/dev/dm-3 8192 4096 4096 50% /data/user/0",
            }
        )
        result = report(*self.args, info)
        self.assertEqual((self.folder / "report.md").read_text(encoding="utf-8"), result)
        self.assertIn("| RAM used by the removed apps (PSS) | 3 MB | 0 MB | -3 MB |", result)
        self.assertIn("| Storage used on /data | 5 MB | 4 MB | -1 MB |", result)
        self.assertIn("4 MB", result.split("diskstats")[1])
        self.assertIn("com.photos", result)
        self.assertIn("com.new", result)
        for file in self.folder.iterdir():
            self.assertNotIn("Private", file.read_text(encoding="utf-8"))
        info = survey(*self.args, round_no=2)
        result = report(*self.args, info, round_no=2)
        self.assertIn("com.game", (self.folder / "packages_before.txt").read_text())
        self.assertNotIn("com.game", (self.folder / "packages_before_round2.txt").read_text())
        self.assertEqual(result.count("| Measure | Before | After | Change |"), 2)

    def test_cpu_clock_snapshot_and_android_go(self):
        self.phone.answers["getprop ro.config.low_ram"] = "true"
        info = survey(*self.args)
        self.assertTrue(info["go"])
        self.assertIn("Android Go", info["summary"])
        self.assertNotIn("low_ram", info["skin"])
        self.assertIn("2400000", (self.folder / "cpufreq_before.txt").read_text(encoding="utf8"))
        self.phone.answers["cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_cur_freq"] = ""
        (self.folder / "removal_log.csv").write_text("time,package,group,action,result\n")
        text = report(*self.args, info)
        self.assertIn("| Fastest CPU core clock | 2,400 MHz | not measured |", text)

    def test_regular_phone_is_not_go(self):
        info = survey(*self.args)
        self.assertFalse(info["go"])
        self.assertNotIn("Android Go", info["summary"])

    def test_app_update_after_review_is_allowed_but_removal_is_not(self):
        paths = PM + " -f -u"
        self.phone.answers[paths] = self.phone.answers[paths].replace(
            "/data/app/base.apk=com.music", "/product/data-app/base.apk=com.music")
        info = survey(*self.args)
        self.assertIn("com.music", info["preloaded"])
        self.phone.answers[paths] = self.phone.answers[paths].replace(
            "/product/data-app/base.apk=com.music", "/data/app/new/base.apk=com.music")
        revalidate(self.phone, self.args[1], info)
        self.phone.answers[PM] = self.phone.answers[PM].replace("\npackage:com.photos", "")
        with self.assertRaisesRegex(AdbError, "changed since review"):
            revalidate(self.phone, self.args[1], info)

import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from debloat.android.adb import AdbError, Device
from debloat.android.local import LocalAdb


class LocalAdbTests(unittest.TestCase):
    def setUp(self):
        self.bridge = Mock()
        self.bridge.ready.return_value = True
        self.bridge.exec.return_value = SimpleNamespace(exitCode=0, stdout="package:sample", stderr="")
        self.adb = LocalAdb(self.bridge)

    def test_shell_forwards_command_string(self):
        result = self.adb.shell("local", "pm", "list", "packages")
        self.bridge.exec.assert_called_once_with("pm list packages", 30000)
        self.assertEqual((result.returncode, result.stdout), (0, "package:sample"))

    def test_only_known_forms_are_accepted(self):
        for argv in (("-s", "local", "reboot"), ("wait-for-device",), ("-s", "other", "shell", "id")):
            with self.subTest(argv=argv), self.assertRaises(AdbError):
                self.adb.run(*argv)
        self.bridge.exec.assert_not_called()

    def test_service_timeout_is_a_timeout_not_a_stop(self):
        self.bridge.exec.side_effect = RuntimeError("java.lang.IllegalStateException: Shell command timed out.")
        with self.assertRaisesRegex(AdbError, "timed out"):
            self.adb.shell("local", "pm", "uninstall", "--user", "0", "com.example")

    def test_reboot_that_ends_the_service_counts_as_restarting(self):
        self.bridge.exec.side_effect = RuntimeError("android.os.DeadObjectException")
        self.adb.reboot()

    def test_devices_is_this_phone(self):
        self.assertEqual(self.adb.devices(), [Device("local", "device")])
        self.assertEqual(self.adb.run("devices").stdout, "List of devices attached\nlocal\tdevice\n")

    def test_version_for_guided_prepare(self):
        self.assertIn("phone bridge", self.adb.version())

    def test_bridge_failure_becomes_adb_error(self):
        self.bridge.exec.side_effect = RuntimeError("binder died")
        with self.assertRaisesRegex(AdbError, "(?i)Shizuku stopped.*start it again"):
            self.adb.shell("local", "id", check=False)
        self.bridge.ready.return_value = False
        self.assertFalse(self.adb.available)

    def test_timeout_passed_in_ms(self):
        self.adb.run("-s", "local", "shell", "id", timeout=5)
        self.bridge.exec.assert_called_once_with("id", 5000)
        self.bridge.exec.side_effect = TimeoutError()
        with self.assertRaisesRegex(AdbError, "timed out"):
            self.adb.shell("local", "id")

    def test_reboot_reports_refusal(self):
        self.bridge.exec.return_value = SimpleNamespace(exitCode=1, stdout="", stderr="denied")
        with self.assertRaisesRegex(AdbError, "denied"):
            self.adb.reboot()
        self.bridge.exec.assert_called_once_with("svc power reboot", 30000)
        self.assertEqual(self.adb.shell("local", "id", check=False).returncode, 1)

    def test_wireless_calls_refused(self):
        for operation, args in [(self.adb.pair, ("address", "code")), (self.adb.connect, ("address",)),
                                (self.adb.discover, ())]:
            with self.assertRaisesRegex(AdbError, "Not available on the phone app"):
                operation(*args)

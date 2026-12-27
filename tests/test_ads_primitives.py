import json
import shlex
import unittest
from subprocess import CompletedProcess
from unittest.mock import patch

from debloat.android.adb import Adb, AdbError
from debloat.windows.system import WindowsHost, WinHostError


KEY = r"Software\Microsoft\Windows\CurrentVersion\AdvertisingInfo"


class AndroidSettingsTests(unittest.TestCase):
    def test_setting_roundtrip_preserves_absence_empty_and_shell_characters(self):
        adb = Adb("adb")
        state = {}

        def shell(serial, *args, **kwargs):
            tokens = shlex.split(" ".join(args))
            self.assertEqual(tokens[:1], ["settings"])
            operation, namespace = tokens[1:3]
            if operation == "list":
                output = "\n".join(f"{k}={v}" for (ns, k), v in state.items() if ns == namespace)
            elif operation == "put":
                self.assertEqual(len(tokens), 5)
                state[namespace, tokens[3]] = tokens[4]
                output = ""
            else:
                state.pop((namespace, tokens[3]), None)
                output = "Deleted 1 rows"
            return CompletedProcess([], 0, output, "")

        with patch.object(adb, "shell", side_effect=shell):
            self.assertIsNone(adb.get_setting("phone", "global", "private_dns_specifier"))
            for value in ["", "null", "a'; touch /tmp/pwn; $(echo bad)", " a=b "]:
                adb.put_setting("phone", "global", "private_dns_specifier", value)
                self.assertEqual(adb.get_setting("phone", "global", "private_dns_specifier"), value)
            adb.delete_setting("phone", "global", "private_dns_specifier")
            adb.delete_setting("phone", "global", "private_dns_specifier")
            self.assertIsNone(adb.get_setting("phone", "global", "private_dns_specifier"))

    def test_invalid_identifiers_and_write_errors_fail(self):
        adb = Adb("adb")
        with patch.object(adb, "shell", side_effect=AdbError("denied")):
            for namespace, key in [("global; reboot", "dns"), ("global", "dns; reboot"), ("global", "")]:
                with self.assertRaisesRegex(AdbError, "Invalid"):
                    adb.put_setting("phone", namespace, key, "value")
            with self.assertRaisesRegex(AdbError, "denied"):
                adb.put_setting("phone", "global", "dns", "value")

    def test_sdk_parses_version_and_unknown(self):
        adb = Adb("adb")
        for output, expected in [("34\n", 34), ("unknown", 0), ("", 0)]:
            with patch.object(adb, "shell", return_value=CompletedProcess([], 0, output, "")):
                self.assertEqual(adb.sdk("phone"), expected)


class RegistryTests(unittest.TestCase):
    def test_batch_read_requires_complete_typed_results(self):
        host = WindowsHost()
        refs = [(KEY, "Enabled"), (KEY, "Missing")]
        output = json.dumps([dict(key=k, name=n, value=v) for (k, n), v in zip(refs, [0, None])])
        with patch.object(host, "run_ps", return_value=output) as run:
            self.assertEqual(host.read_dwords(refs), dict(zip(refs, [0, None])))
            self.assertEqual(run.call_count, 1)
            self.assertIn("GetValueKind", run.call_args.args[0])
        for output in ["", "garbage", "null", "{}", "[]", "[{}]", json.dumps([dict(key=KEY, name="Enabled", value="0"), dict(key=KEY, name="Missing", value=None)])]:
            with self.subTest(output=output), patch.object(host, "run_ps", return_value=output):
                with self.assertRaises(WinHostError):
                    host.read_dwords(refs)

    def test_refuses_paths_outside_scope(self):
        host = WindowsHost()
        for key in ["HKLM:\\Software", KEY + r"\..\Other", KEY + "*", "\\" + KEY, "Software\\Other", KEY + "::evil"]:
            with self.subTest(key=key), self.assertRaises(WinHostError):
                host.set_dword(key, "Enabled", 0)

    def test_writes_use_literal_names_and_explicit_dword_and_propagate_failure(self):
        host = WindowsHost()
        with patch.object(host, "run_ps", return_value="") as run:
            host.set_dword(KEY, "It'SEnabled", 1)
            script = run.call_args.args[0]
            self.assertIn("'It''SEnabled'", script)
            self.assertIn("RegistryValueKind]::DWord", script)
            self.assertIn("CreateSubKey", script)
            host.delete_value(KEY, "Enabled")
            self.assertIn("$false", run.call_args.args[0])
        with patch.object(host, "run_ps", side_effect=WinHostError("access denied")):
            for operation in [lambda: host.read_dwords([(KEY, "Enabled")]), lambda: host.set_dword(KEY, "Enabled", 0), lambda: host.delete_value(KEY, "Enabled")]:
                with self.assertRaisesRegex(WinHostError, "access denied"):
                    operation()

    def test_rejects_non_dword_input(self):
        host = WindowsHost()
        for value in ["0", True, -1, 2**32]:
            with self.assertRaises(WinHostError):
                host.set_dword(KEY, "Enabled", value)


class FakePrimitiveTests(unittest.TestCase):
    def test_fakes_support_stateful_roundtrip(self):
        from tests.fakes import FakeAdb, FakeHost
        adb = FakeAdb(settings={"global/mode": ""}, sdk=28)
        self.assertEqual(adb.sdk("phone"), 28)
        self.assertEqual(adb.get_setting("phone", "global", "mode"), "")
        adb.put_setting("phone", "global", "mode", "it's private")
        self.assertEqual(adb.get_setting("phone", "global", "mode"), "it's private")
        adb.delete_setting("phone", "global", "mode")
        self.assertIsNone(adb.get_setting("phone", "global", "mode"))
        host = FakeHost(registry={(KEY, "Enabled"): 1})
        self.assertEqual(host.read_dwords([(KEY, "Enabled")]), {(KEY, "Enabled"): 1})
        host.set_dword(KEY, "Enabled", 0)
        self.assertEqual(host.read_dwords([(KEY, "Enabled")]), {(KEY, "Enabled"): 0})
        host.delete_value(KEY, "Enabled")
        host.delete_value(KEY, "Enabled")
        self.assertEqual(host.read_dwords([(KEY, "Enabled")]), {(KEY, "Enabled"): None})


if __name__ == "__main__":
    unittest.main()

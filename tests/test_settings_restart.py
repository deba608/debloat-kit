"""Kill a writer after a real journal save and a simulated settings write."""

import json
import os
import subprocess
import sys
from unittest.mock import patch

from debloat import state
from debloat.android import ads as dns
from debloat.windows import ads as windows
from tests.fakes import FakeAdb, FakeHost
from tests.test_engine_run import ROOT, EngineTestCase

ORIGINAL = {"global/private_dns_mode": "off", "global/private_dns_specifier": "old.example"}


def writer(platform, operation, stop_after):
    if platform == "android":
        host = FakeAdb()
        host.settings = ORIGINAL.copy()
        args = (host, host.devices()[0])
        apply, restore, method = dns.apply, dns.restore, "put_setting"
    else:
        item = windows.load_settings()[0]
        host = FakeHost(registry={(item.key, item.name): 1})
        args = (host, [item.id])
        apply, restore, method = windows.apply, windows.restore, "set_dword"
    if operation == "restore":
        apply(*args)
    write = getattr(host, method)

    def interrupted(*values):
        nonlocal stop_after
        write(*values)
        stop_after -= 1
        if not stop_after:
            snapshot = host.settings if platform == "android" else host.registry[item.key, item.name]
            (state.home_dir() / "snapshot").write_text(json.dumps(snapshot), encoding="utf-8")
            os._exit(42)

    with patch.object(host, method, interrupted):
        (apply if operation == "apply" else restore)(*args)


class SettingsRestartTests(EngineTestCase):
    def crash(self, platform, operation, step):
        result = subprocess.run(
            [sys.executable, "-m", "tests.test_settings_restart", str(self.home), platform, operation, str(step)],
            cwd=ROOT, check=False, timeout=20,
        )
        self.assertEqual(result.returncode, 42)
        return json.loads((self.home / "snapshot").read_text(encoding="utf-8"))

    def test_each_dns_write(self):
        for operation in ("apply", "restore"):
            for step in (1, 2):
                with self.subTest(operation=operation, step=step):
                    adb = FakeAdb()
                    adb.settings = self.crash("android", operation, step)
                    device = adb.devices()[0]
                    self.assertTrue(dns.status(adb, device).recorded)
                    with patch.object(adb, "put_setting", wraps=adb.put_setting) as write:
                        dns.restore(adb, device)
                        dns.restore(adb, device)
                        self.assertEqual(write.call_count, step if operation == "apply" else 2 - step)
                    self.assertEqual(adb.settings, ORIGINAL)
                    self.assertFalse(dns.status(adb, device).recorded)

    def test_windows_write_and_restore(self):
        item = windows.load_settings()[0]
        ref = item.key, item.name
        for operation in ("apply", "restore"):
            with self.subTest(operation=operation):
                host = FakeHost(registry={ref: self.crash("windows", operation, 1)})
                self.assertTrue(windows.recorded(host))
                with patch.object(host, "set_dword", wraps=host.set_dword) as write:
                    windows.restore(host)
                    windows.restore(host)
                    self.assertEqual(write.call_count, int(operation == "apply"))
                self.assertEqual(host.registry, {ref: 1})
                self.assertFalse(windows.recorded(host))


if __name__ == "__main__" and len(sys.argv) == 5 and os.environ.get("DEBLOAT_HOME") == sys.argv[1]:
    writer(sys.argv[2], sys.argv[3], int(sys.argv[4]))

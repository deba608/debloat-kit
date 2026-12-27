import json
import os
import tempfile
import unittest
from unittest.mock import patch

from debloat import state
from debloat.engine.lock import BusyError, RunLock
from debloat.windows import ads, commands
from debloat.windows.system import WinHostError
from tests.fakes import FakeHost, run_cli


class WindowsAdsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        env = patch.dict(os.environ, DEBLOAT_HOME=self.temp.name)
        env.start()
        self.addCleanup(env.stop)
        self.host = FakeHost()
        self.items = ads.load_settings()
        self.first = self.items[0]
        self.ref = (self.first.key, self.first.name)

    def record(self):
        return (state.get_bucket(state.load_state(), 'windows', 'TEST-PC') or {}).get('ads')

    def test_catalog_and_plan(self):
        self.assertEqual(len(self.items), 15)
        self.assertEqual(len({item.id for item in self.items}), 15)
        self.assertTrue(all(item.key.startswith('Software\\Microsoft\\Windows\\CurrentVersion\\') for item in self.items))
        self.host.registry[self.ref] = 0
        rows = ads.plan(self.host)
        self.assertEqual(rows[0].status, 'already_off')
        self.assertTrue(all(row.status == 'will_change' for row in rows[1:]))
        self.assertIsNone(self.record())

    def test_catalog_rejects_invalid_key_and_duplicate(self):
        from dataclasses import asdict
        from pathlib import Path
        path = Path(self.temp.name) / 'catalog.json'
        for items in ([dict(asdict(self.first), key='SYSTEM\\X')], [asdict(self.first)] * 2):
            path.write_text(json.dumps(items))
            with self.assertRaises(ValueError):
                ads.load_settings(path)

    def test_apply_restore_preserves_present_and_absent(self):
        self.host.registry[self.ref] = 1
        rows = ads.apply(self.host)
        self.assertTrue(all(row.status == 'changed' for row in rows))
        self.assertEqual(len(self.host.registry), 15)
        first = self.record()
        self.assertEqual(first['previous'][0]['data'], 1)
        self.assertTrue(all(item['off'] == 0 for item in first['previous']))
        self.assertTrue(all(row.status == 'already_off' for row in ads.apply(self.host)))
        self.assertEqual(self.record(), first)
        self.assertTrue(all(row.status == 'restored' for row in ads.restore(self.host)))
        self.assertEqual(self.host.registry, {self.ref: 1})
        self.assertIsNone(self.record())

    def test_external_change_is_left_by_apply_and_restore(self):
        ads.apply(self.host)
        self.host.registry[self.ref] = 9
        self.assertEqual(ads.apply(self.host)[0].status, 'left')
        self.assertEqual(ads.restore(self.host)[0].status, 'left')
        self.assertEqual(self.host.registry, {self.ref: 9})
        self.assertEqual(len(self.record()['previous']), 1)

    def test_host_failure_continues_and_journal_allows_retry(self):
        real_set = self.host.set_dword
        def fail(key, name, value):
            if (key, name) == self.ref:
                raise WinHostError('write denied')
            real_set(key, name, value)
        with patch.object(self.host, 'set_dword', side_effect=fail):
            rows = ads.apply(self.host)
        self.assertEqual(rows[0].status, 'failed')
        self.assertTrue(all(row.status == 'changed' for row in rows[1:]))
        self.assertEqual(len(self.record()['previous']), 15)
        ads.restore(self.host)
        self.assertEqual(self.host.registry, {})
        self.assertIsNone(self.record())

    def test_readback_failure_and_restore_retry(self):
        with patch.object(self.host, 'set_dword'):
            rows = ads.apply(self.host)
        self.assertTrue(all(row.status == 'failed' for row in rows))
        ads.restore(self.host)
        ads.apply(self.host)
        with patch.object(self.host, 'delete_value'):
            rows = ads.restore(self.host)
        self.assertTrue(all(row.status == 'failed' for row in rows))
        self.assertEqual(len(self.record()['previous']), 15)
        ads.restore(self.host)
        self.assertEqual(self.host.registry, {})

    def test_state_failure_stops_before_write_and_after_restore(self):
        with patch.object(state, 'save_state', side_effect=state.StateError('full')):
            with self.assertRaises(state.StateError):
                ads.apply(self.host)
        self.assertEqual(self.host.registry, {})
        ads.apply(self.host)
        with patch.object(state, 'save_state', side_effect=state.StateError('full')):
            with self.assertRaises(state.StateError):
                ads.restore(self.host)
        self.assertEqual(len(self.host.registry), 14)
        self.assertEqual(len(self.record()['previous']), 15)
        ads.restore(self.host)
        self.assertEqual(self.host.registry, {})

    def test_restore_uses_recorded_off_after_catalog_changes(self):
        ads.apply(self.host)
        with patch.object(ads, 'load_settings', return_value=[]):
            self.assertEqual(len(ads.restore(self.host)), 15)
        self.assertEqual(self.host.registry, {})

    def test_after_write_exception_retains_original_and_restore_reports_target(self):
        self.host.registry[self.ref] = 1
        original_set = self.host.set_dword
        def fail_after_write(key, name, value):
            original_set(key, name, value)
            raise WinHostError('lost connection after write')
        with patch.object(self.host, 'set_dword', side_effect=fail_after_write):
            self.assertTrue(all(row.status == 'failed' for row in ads.apply(self.host)))
        self.assertEqual(self.record()['previous'][0]['data'], 1)
        original_delete = self.host.delete_value
        def fail_after_delete(key, name):
            original_delete(key, name)
            raise WinHostError('lost connection after deletion')
        with patch.object(self.host, 'delete_value', side_effect=fail_after_delete):
            rows = ads.restore(self.host)
        self.assertEqual(rows[0].message, 'Restored original value 1.')
        self.assertTrue(all(row.status == 'failed' for row in rows[1:]))
        self.assertEqual(len(self.record()['previous']), 14)
        ads.restore(self.host)
        self.assertIsNone(self.record())
        self.assertEqual(self.host.registry, {self.ref: 1})

    def test_lock_before_state_read(self):
        with RunLock(), patch.object(state, 'load_state', side_effect=AssertionError('state before lock')):
            for operation in (ads.apply, ads.restore):
                with self.assertRaises(BusyError):
                    operation(self.host)

    def test_cli_json_decline_and_partial_exit(self):
        with patch.object(commands, 'get_host', return_value=self.host):
            code, out, err = run_cli(['windows', 'ads', 'plan', '--json'])
            self.assertEqual(code, 0, err)
            self.assertEqual(len(json.loads(out)['rows']), 15)
            with patch('builtins.input', return_value='no'):
                code, out, err = run_cli(['windows', 'ads', 'apply'])
            self.assertEqual(code, 1)
            self.assertEqual(self.host.registry, {})
            code, out, err = run_cli(['windows', 'ads', 'apply', '--json'])
            self.assertEqual(code, 1)
            self.assertIn('--yes', json.loads(out)['error'])
            with patch.object(self.host, 'set_dword', side_effect=WinHostError('denied')):
                code, out, err = run_cli(['windows', 'ads', 'apply', '--yes', '--json'])
            self.assertEqual(code, 1)
            self.assertTrue(all(row['status'] == 'failed' for row in json.loads(out)['results']))

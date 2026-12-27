import json
import os
import tempfile
import unittest
from unittest.mock import patch

from debloat import state
from debloat.android import ads, commands
from debloat.android.adb import AdbError
from debloat.engine.lock import BusyError, RunLock
from tests.fakes import FakeAdb, run_cli

MODE = 'global/private_dns_mode'
SERVER = 'global/private_dns_specifier'


class AndroidAdsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.env = patch.dict(os.environ, DEBLOAT_HOME=self.temp.name)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.adb = FakeAdb()
        self.device = self.adb.devices()[0]

    def record(self):
        return (state.get_bucket(state.load_state(), 'android', self.device.serial) or {}).get('ads')

    def test_apply_preserves_exact_original_and_restore(self):
        for original in ({}, {MODE: '', SERVER: ''}, {MODE: 'off', SERVER: 'old.example'},
                         {MODE: 'hostname', SERVER: 'old.example'}):
            with self.subTest(original=original):
                self.adb.settings = original.copy()
                ads.apply(self.adb, self.device, replace=True)
                self.assertEqual(self.record()['previous'], {'mode': original.get(MODE), 'server': original.get(SERVER)})
                self.assertEqual(self.adb.settings, {MODE: 'hostname', SERVER: ads.DEFAULT_SERVER})
                first = self.record()
                self.assertIn('already', ads.apply(self.adb, self.device).lower())
                self.assertEqual(self.record(), first)
                ads.restore(self.adb, self.device)
                self.assertEqual(self.adb.settings, original)
                self.assertIsNone(self.record())

    def test_same_server_already_set_needs_no_replace(self):
        self.adb.settings = {MODE: 'hostname', SERVER: ads.DEFAULT_SERVER}
        self.assertIn('already', ads.apply(self.adb, self.device).lower())
        self.assertEqual(self.adb.settings, {MODE: 'hostname', SERVER: ads.DEFAULT_SERVER})
        self.assertIsNone(self.record())

    def test_other_custom_dns_still_requires_replace(self):
        self.adb.settings = {MODE: 'hostname', SERVER: 'dns.example.org'}
        with self.assertRaisesRegex(ads.AdsError, 'replace'):
            ads.apply(self.adb, self.device)
        self.assertEqual(self.adb.settings[SERVER], 'dns.example.org')

    def test_interactive_apply_refuses_before_asking(self):
        self.adb.settings = {MODE: 'hostname', SERVER: 'dns.example.org'}
        with patch.object(commands, 'get_adb', return_value=self.adb), \
                patch('builtins.input', side_effect=AssertionError('asked before refusing')):
            code, out, err = run_cli(['android', 'ads', 'apply'])
        self.assertEqual(code, 1)
        self.assertIn('--replace', err)

    def test_status_is_raw_and_plan_is_read_only(self):
        current = ads.status(self.adb, self.device)
        self.assertIsNone(current.mode)
        self.assertFalse(current.recorded)
        self.assertFalse(current.ours)
        plan = ads.plan(self.adb, self.device)
        self.assertEqual(plan['target']['server'], ads.DEFAULT_SERVER)
        self.assertEqual(self.adb.settings, {})
        self.assertIsNone(self.record())

    def test_invalid_inputs_and_old_sdk_do_not_mutate(self):
        for server in (None, 123, '', 'https://dns.example', '1.2.3.4', '::1', 'dns:853',
                       'dns.example;reboot', 'bad name', '-bad.example', 'a..b', 'a'*64+'.com', 'é.com'):
            with self.subTest(server=server), self.assertRaises(ads.AdsError):
                ads.apply(self.adb, self.device, server)
        with self.assertRaises(ads.AdsError):
            ads.apply(self.adb, self.device, replace='false')
        self.adb.sdk_version = 27
        for operation in (ads.status, ads.plan, ads.apply):
            with self.assertRaisesRegex(ads.AdsError, 'Android 9'):
                operation(self.adb, self.device)
        self.assertEqual(self.adb.settings, {})
        self.assertIsNone(self.record())

    def test_write_failures_keep_journal_and_restore_partial_pair(self):
        for failed_key in ('private_dns_specifier', 'private_dns_mode'):
            self.adb.settings = {MODE: 'off'}
            original_put = self.adb.put_setting
            def put(serial, namespace, key, value):
                if key == failed_key:
                    raise AdbError('disconnected')
                original_put(serial, namespace, key, value)
            with patch.object(self.adb, 'put_setting', side_effect=put), self.assertRaises(AdbError):
                ads.apply(self.adb, self.device)
            self.assertIsNotNone(self.record())
            with self.assertRaisesRegex(ads.AdsError, 'restore'):
                ads.apply(self.adb, self.device)
            ads.restore(self.adb, self.device)
            self.assertEqual(self.adb.settings, {MODE: 'off'})

    def test_silent_failed_apply_is_detected(self):
        with patch.object(self.adb, 'put_setting'), self.assertRaises(ads.AdsError):
            ads.apply(self.adb, self.device)
        self.assertIsNotNone(self.record())
        ads.restore(self.adb, self.device)

    def test_restore_conflict_has_no_writes_and_keeps_journal(self):
        ads.apply(self.adb, self.device)
        self.adb.settings[SERVER] = 'external.example'
        before = self.adb.settings.copy()
        with self.assertRaises(ads.AdsError):
            ads.restore(self.adb, self.device)
        self.assertEqual(self.adb.settings, before)
        self.assertIsNotNone(self.record())

    def test_restore_interruption_and_retry(self):
        self.adb.settings = {MODE: 'off', SERVER: 'old.example'}
        ads.apply(self.adb, self.device)
        original_put = self.adb.put_setting
        def put(serial, namespace, key, value):
            if key == 'private_dns_specifier':
                raise AdbError('disconnected')
            original_put(serial, namespace, key, value)
        with patch.object(self.adb, 'put_setting', side_effect=put), self.assertRaises(AdbError):
            ads.restore(self.adb, self.device)
        self.assertEqual(self.adb.settings[MODE], 'off')
        self.assertIsNotNone(self.record())
        ads.restore(self.adb, self.device)
        self.assertEqual(self.adb.settings, {MODE: 'off', SERVER: 'old.example'})

    def test_state_failure_before_apply_and_after_restore(self):
        with patch.object(state, 'save_state', side_effect=state.StateError('disk full')):
            with self.assertRaises(state.StateError):
                ads.apply(self.adb, self.device)
        self.assertEqual(self.adb.settings, {})
        ads.apply(self.adb, self.device)
        with patch.object(state, 'save_state', side_effect=state.StateError('disk full')):
            with self.assertRaises(state.StateError):
                ads.restore(self.adb, self.device)
        self.assertIsNotNone(self.record())
        self.assertEqual(self.adb.settings, {})
        ads.restore(self.adb, self.device)
        self.assertIsNone(self.record())

    def test_lock_is_acquired_before_state_read(self):
        with RunLock(), patch.object(state, 'load_state', side_effect=AssertionError('loaded before lock')):
            for operation in (ads.apply, ads.restore):
                with self.assertRaises(BusyError):
                    operation(self.adb, self.device)

    def test_cli_json_and_decline(self):
        with patch.object(commands, 'get_adb', return_value=self.adb):
            code, out, err = run_cli(['android', 'ads', 'plan', '--json'])
            self.assertEqual(code, 0, err)
            self.assertEqual(json.loads(out)['target']['server'], ads.DEFAULT_SERVER)
            with patch('builtins.input', side_effect=EOFError):
                code, out, err = run_cli(['android', 'ads', 'apply'])
            self.assertNotEqual(code, 0)
            self.assertEqual(self.adb.settings, {})
            code, out, err = run_cli(['android', 'ads', 'apply', '--json'])
            self.assertEqual(code, 1)
            self.assertIn('--yes', json.loads(out)['error'])
            code, out, err = run_cli(['android', 'ads', 'apply', '--json', '--yes'])
            self.assertEqual(code, 0, err)
            self.assertTrue(json.loads(out)['message'])
            code, out, err = run_cli(['android', 'ads', 'restore', '--json'])
            self.assertEqual(code, 0, err)
            self.assertTrue(json.loads(out)['message'])

    def test_json_refusal_is_one_json_value_with_current_server(self):
        self.adb.settings = {MODE: 'hostname', SERVER: 'dns.example.org'}
        with patch.object(commands, 'get_adb', return_value=self.adb):
            code, out, err = run_cli(['android', 'ads', 'apply', '--json', '--yes'])
        self.assertEqual(code, 1)
        self.assertIn('dns.example.org', json.loads(out)['error'])
        self.assertEqual(err, '')

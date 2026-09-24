"""Fail-closed clipboard evidence, independent from app goal scoring."""
from copy import deepcopy
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

from resumebench.evaluation import clipboard as c


IME = {'component': 'com.example.ime/.Ime', 'package': 'com.example.ime', 'uid': 10123, 'user_id': 0}


def payload(text=None, *, nonce='a' * 32):
    return {'status': 'ok', 'schema_version': 1, 'source': c.SOURCE, 'sdk': 31,
            'uid': 10123, 'user_id': 0, 'access': 'default_ime_uid', 'calling_package': 'com.example.ime',
            'request_nonce': nonce, 'has_primary_clip': text is not None,
            'items': [] if text is None else [{'text': text, 'has_uri': False,
                                              'has_intent': False, 'has_html': False}],
            'mime_types': [] if text is None else ['text/plain']}


def snapshot(text=None):
    raw = payload(text)
    del raw['request_nonce']
    timestamp = datetime.now(timezone.utc).isoformat()
    return {**raw, 'consistency': c.CONSISTENCY, 'device_serial': 'emulator-5558',
            'helper_source_sha256': c.helper_source_sha256(), 'helper_jar_sha256': 'd' * 64, 'default_ime': IME.copy(),
            'read_nonces': ['a' * 32, 'b' * 32], 'query_started_at': timestamp,
            'query_finished_at': timestamp}


class ClipboardEvidenceTests(unittest.TestCase):
    def test_successful_fixture_push_can_report_transfer_progress_on_stderr(self):
        success = subprocess.CompletedProcess([], 0, '', 'helper.jar: 1 file pushed, 0 skipped. 1 MB/s (8692 bytes in 0.01s)\n')
        with patch.object(c.subprocess, 'run', return_value=success):
            self.assertEqual(c._adb('adb', 'emulator-5558', ['push', 'helper.jar', '/data/local/tmp/helper.jar'],
                                   time.monotonic() + 10, allow_transfer_progress=True), '')
            with self.assertRaises(c.ClipboardEvidenceError):
                c._adb('adb', 'emulator-5558', ['shell', 'read'], time.monotonic() + 10,
                       allow_transfer_progress=True)
        failed = subprocess.CompletedProcess([], 1, '', 'failed to copy helper.jar')
        with patch.object(c.subprocess, 'run', return_value=failed), self.assertRaises(c.ClipboardEvidenceError):
            c._adb('adb', 'emulator-5558', ['push', 'helper.jar', '/data/local/tmp/helper.jar'],
                   time.monotonic() + 10, allow_transfer_progress=True)

    def test_known_empty_is_distinct_from_unreadable(self):
        self.assertIsNone(c.exact_text(snapshot()))
        self.assertEqual(c.exact_text(snapshot('')), '')
        for bad in [{'status': 'unreadable'}, {**snapshot(), 'access': 'not_proven'},
                    {**snapshot(), 'status': 'error'}]:
            with self.assertRaises(c.ClipboardEvidenceError): c.validate_clipboard_snapshot(bad)

    def test_unicode_whitespace_preserved_without_normalizing(self):
        text = '你好\n Café\t\U0001f600 '
        self.assertEqual(c.exact_text(snapshot(text)), text)
        self.assertEqual(c.parse_clipboard_output(json.dumps(payload(text)), 'a' * 32)['items'][0]['text'], text)

    def test_wrong_platform_identity_denied(self):
        for key, value in [('sdk', 32), ('sdk', True), ('uid', 0), ('user_id', 1),
                           ('source', 'adb_ui_clipboard'), ('schema_version', True)]:
            raw = snapshot('example'); raw[key] = value
            with self.subTest(key=key, value=value), self.assertRaises(c.ClipboardEvidenceError):
                c.validate_clipboard_snapshot(raw)

    def test_request_nonce_binding(self):
        for output in [json.dumps(payload('x', nonce='b' * 32)),
                       json.dumps({**payload('x'), 'unexpected': 1}), 'noise\n' + json.dumps(payload('x'))]:
            with self.assertRaises(c.ClipboardEvidenceError):
                c.parse_clipboard_output(output, 'a' * 32)

    def test_malformed_and_oversized_item_rejected(self):
        bad_items = [[{'text': 'x'}], 'not-list', [{}],
                     [{'text': 'x', 'has_uri': 0, 'has_intent': False, 'has_html': False}],
                     [{'text': '\ud800', 'has_uri': False, 'has_intent': False, 'has_html': False}],
                     [{'text': 'x' * 16385, 'has_uri': False, 'has_intent': False, 'has_html': False}]]
        for items in bad_items:
            raw = snapshot('x'); raw['items'] = items
            with self.subTest(items=str(items)[:40]), self.assertRaises(c.ClipboardEvidenceError):
                c.validate_clipboard_snapshot(raw)

    def test_malformed_mime_and_nonce_fail_closed(self):
        for key, values in [('mime_types', [[{}], ['text/plain', 'text/plain'], ['bad mime'], []]),
                            ('read_nonces', [[{}, {}], ['a' * 32, 'a' * 32], ['invalid', 'b' * 32]])]:
            for value in values:
                raw = snapshot('x'); raw[key] = value
                with self.assertRaises(c.ClipboardEvidenceError): c.validate_clipboard_snapshot(raw)

    def test_multiple_or_nontext_item_not_mistaken_for_plain_text(self):
        raw = snapshot('x'); raw['items'].append(deepcopy(raw['items'][0]))
        self.assertIsNone(c.exact_text(raw))
        for key in ('has_uri', 'has_intent'):
            raw = snapshot('x'); raw['items'][0][key] = True
            self.assertIsNone(c.exact_text(raw))
        raw = snapshot('x'); raw['mime_types'] = ['image/png']
        self.assertIsNone(c.exact_text(raw))

    def test_source_digest_and_observation_time_required(self):
        for key, value in [('helper_source_sha256', 'a' * 64), ('helper_jar_sha256', 'bad'),
                           ('query_started_at', '2026-01-01T00:00:00'),
                           ('query_finished_at', '2000-01-01T00:00:00+00:00'),
                           ('device_serial', 'emulator-5558; echo x')]:
            raw = snapshot('x'); raw[key] = value
            with self.assertRaises(c.ClipboardEvidenceError): c.validate_clipboard_snapshot(raw)

    def test_read_invokes_only_hash_and_read_action(self):
        commands = []
        def shell(adb, serial, arguments, deadline, **kw):
            commands.append(arguments)
            self.assertEqual(arguments[:6], ['su', '10123', 'env', 'CLASSPATH=' + c.helper_device_path(),
                              '/system/bin/app_process', '/system/bin'])
            self.assertEqual(arguments[6:8], ['ResumeBenchClipboard', 'read'])
            self.assertEqual(arguments[-2:], ['com.example.ime', '10123'])
            return json.dumps(payload('traducido', nonce=arguments[-3]))
        with patch.object(c, '_ime_identity', return_value=IME), patch.object(c, '_verify_helper', return_value='d' * 64), patch.object(c, '_shell', side_effect=shell), \
             patch.object(c, 'ensure_clipboard_helper') as install, patch.object(c, 'build_clipboard_helper') as build:
            value = c.read_clipboard_snapshot('/sdk/adb', 'emulator-5558')
        self.assertEqual(c.exact_text(value), 'traducido')
        self.assertEqual(len(commands), 2)
        self.assertNotEqual(commands[0][-3], commands[1][-3])
        install.assert_not_called(); build.assert_not_called()

    def test_clipboard_change_retries_until_two_consecutive_matches(self):
        values = [payload('old', nonce='a' * 32), payload('new', nonce='b' * 32), payload('new', nonce='c' * 32)]
        with patch.object(c, '_ime_identity', return_value=IME), patch.object(c, '_verify_helper', return_value='d' * 64), \
             patch.object(c, '_read_once', side_effect=values) as read:
            value = c.read_clipboard_snapshot('adb', 'emulator-5558')
        self.assertEqual(c.exact_text(value), 'new'); self.assertEqual(read.call_count, 3)
        self.assertEqual(value['read_nonces'], ['b' * 32, 'c' * 32])

    def test_unstable_clipboard_is_not_reported_as_success(self):
        values = [payload(str(i), nonce=str(i) * 32) for i in range(4)]
        with patch.object(c, '_ime_identity', return_value=IME), patch.object(c, '_verify_helper', return_value='d' * 64), patch.object(c, '_read_once', side_effect=values):
            with self.assertRaisesRegex(c.ClipboardEvidenceError, 'changed_during_read'):
                c.read_clipboard_snapshot('adb', 'emulator-5558')

    def test_missing_remote_helper_never_installs_during_read(self):
        with patch.object(c, '_verify_helper', side_effect=c.ClipboardEvidenceError('missing')), \
             patch.object(c, 'ensure_clipboard_helper') as install:
            with self.assertRaises(c.ClipboardEvidenceError): c.read_clipboard_snapshot('adb', 'emulator-5558')
        install.assert_not_called()

    def test_local_and_remote_binary_digest_checked(self):
        with tempfile.TemporaryDirectory() as d, patch.object(c, 'BUILD_ROOT', Path(d)):
            jar = Path(d) / Path(c.helper_device_path()).name
            jar.write_bytes(b'test binary')
            jar.with_suffix('.json').write_text(json.dumps({'source_sha256': c.helper_source_sha256(),
                                                          'jar_sha256': c._digest(jar)}))
            with patch.object(c, '_shell', return_value='0' * 64 + '  ' + c.helper_device_path()):
                with self.assertRaisesRegex(c.ClipboardEvidenceError, 'digest_mismatch'):
                    c._verify_helper('adb', 'emulator-5558', time.monotonic() + 10)
            jar.write_bytes(b'modified')
            with self.assertRaisesRegex(c.ClipboardEvidenceError, 'local_helper_digest_mismatch'):
                c._verify_helper('adb', 'emulator-5558', time.monotonic() + 10)

    def test_fixture_setter_rejects_any_other_text_before_commands(self):
        with patch.object(c, '_read_once') as run:
            for text in ('target translation', '', 'ResumeBench clipboard baseline 2109'):
                with self.assertRaises(c.ClipboardEvidenceError): c.set_fixture_clipboard('adb', 'emulator-5558', text)
        run.assert_not_called()

    def test_fixture_setter_verifies_binary_then_write_then_readback(self):
        calls = []
        with patch.object(c, '_verify_helper', side_effect=lambda *a: calls.append('verify')), \
             patch.object(c, '_read_once', side_effect=lambda *a, **k: calls.append(k['action'])), \
             patch.object(c, 'read_clipboard_snapshot', side_effect=lambda *a, **k: (calls.append('readback') or snapshot(c.FIXTURE_TEXT))):
            value = c.set_fixture_clipboard('adb', 'emulator-5558')
        self.assertEqual(calls, ['verify', 'fixture-set-2108', 'readback'])
        self.assertEqual(c.exact_text(value), c.FIXTURE_TEXT)

    def test_fixture_write_not_verified_is_error(self):
        with patch.object(c, '_verify_helper'), patch.object(c, '_read_once'), \
             patch.object(c, 'read_clipboard_snapshot', return_value=snapshot('unchanged')):
            with self.assertRaisesRegex(c.ClipboardEvidenceError, 'write_not_verified'):
                c.set_fixture_clipboard('adb', 'emulator-5558')

    def test_invalid_device_and_deadlines_rejected_before_any_command(self):
        with patch.object(c, '_shell') as shell:
            for serial, deadline in [('', None), ('a b', None), ('x', float('nan')), ('x', True), ('x', 0)]:
                with self.assertRaises(c.ClipboardEvidenceError): c.read_clipboard_snapshot('adb', serial, deadline=deadline)
        shell.assert_not_called()

    def test_ime_identity_must_stay_constant_during_read(self):
        changed = {**IME, 'uid': 10124}
        with patch.object(c, '_ime_identity', side_effect=[IME, changed]), patch.object(c, '_verify_helper', return_value='d' * 64), \
             patch.object(c, '_read_once', side_effect=[payload('x', nonce='a' * 32), payload('x', nonce='b' * 32)]):
            with self.assertRaisesRegex(c.ClipboardEvidenceError, 'default_ime_changed'):
                c.read_clipboard_snapshot('adb', 'emulator-5558')

    def test_default_ime_discovery_requires_exact_owner_and_user_zero(self):
        cases = [('1', 'com.example.ime/.Ime', 'package:com.example.ime uid:10123'),
                 ('0', 'null', 'package:com.example.ime uid:10123'),
                 ('0', 'com.example.ime/.Ime', 'package:com.example.ime.other uid:10123'),
                 ('0', 'com.example.ime/.Ime', 'package:com.example.ime uid:1000')]
        for values in cases:
            with patch.object(c, '_shell', side_effect=values), self.assertRaises(c.ClipboardEvidenceError):
                c._ime_identity('adb', 'emulator-5558', time.monotonic() + 10)
        with patch.object(c, '_shell', side_effect=['0', IME['component'], 'package:com.example.ime uid:10123']):
            self.assertEqual(c._ime_identity('adb', 'emulator-5558', time.monotonic() + 10), IME)

    def test_shell_evidence_cannot_be_accepted_as_readonly_snapshot(self):
        raw = snapshot('x'); raw.update(uid=2000, access='shell_fixture_setup', calling_package='com.android.shell')
        with self.assertRaises(c.ClipboardEvidenceError): c.validate_clipboard_snapshot(raw)

    def test_provenance_lists_available_source_and_binary_without_building(self):
        with tempfile.TemporaryDirectory() as d, patch.object(c, 'BUILD_ROOT', Path(d)), \
             patch.object(c, 'build_clipboard_helper') as build:
            before = c.source_paths()
            self.assertIn(c.HELPER_SOURCE, before)
            self.assertFalse(any(path.suffix == '.jar' for path in before))
            jar = Path(d) / Path(c.helper_device_path()).name
            jar.write_bytes(b'controlled test binary'); jar.with_suffix('.json').write_text('{}')
            after = c.source_paths()
            self.assertIn(jar, after); self.assertIn(jar.with_suffix('.json'), after)
            build.assert_not_called()

    def test_helper_source_has_no_ui_or_uri_coercion_calls(self):
        source = c.HELPER_SOURCE.read_text()
        self.assertNotIn('.getMethod("coerceToText"', source)
        self.assertNotIn('.getMethod("startActivity"', source)
        self.assertNotIn('setComponentEnabledSetting', source)
        self.assertIn('READ_CLIPBOARD_IN_BACKGROUND', source)
        self.assertIn('checkOperation', source)
        self.assertIn('isDeviceLocked', source)
        self.assertIn('action.equals("fixture-set-2108")', source)


if __name__ == '__main__': unittest.main()

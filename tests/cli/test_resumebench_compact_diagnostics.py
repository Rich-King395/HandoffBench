"""Offline bounded diagnostics, with no devices, providers or archived results."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from resumebench.batch import diagnostics, lifecycle_apps, lifecycle_legacy, retention


class DiagnosticsTests(unittest.TestCase):
    def test_secrets_are_redacted_before_truncation_and_compaction_is_idempotent(self):
        samples = (
            ('api_key=fixture-secret timeout', 'fixture-secret'),
            ('OPENAI_API_KEY=fixture-secret timeout', 'fixture-secret'),
            ('Authorization: Bearer fixture-secret timeout', 'fixture-secret'),
            ('authorization="Bearer fixture-secret" timeout', 'fixture-secret'),
            ('password="fixture secret with spaces" timeout', 'fixture secret with spaces'),
            ('https://fixture-user:fixture-password@example.test?token=fixture-secret&state=ok', 'fixture-secret'),
            ('Cookie: session=fixture-secret; other=fixture-extra\nconnection failed', 'fixture-extra'),
            ('bad key sk-test-secret-not-real', 'sk-test-secret-not-real'),
        )
        for message, secret in samples:
            with self.subTest(message=message):
                result = diagnostics.compact_error({'type': 'DeviceError', 'message': message,
                    'phase': 'prepare', 'code': 'E_TIMEOUT', 'snapshot': {'xml': 'raw'}})
                self.assertNotIn(secret, json.dumps(result))
                self.assertNotIn('fixture-password', result['message'])
                self.assertEqual(diagnostics.compact_error(result), result)
                self.assertEqual(set(result), {'type', 'message', 'phase', 'code'})
        result = diagnostics.compact_error(ValueError('timeout ' + 'x' * 3000), phase='run')
        self.assertEqual(len(result['message']), 2000)
        self.assertEqual(result['phase'], 'run')
        self.assertEqual(result['type'], 'ValueError')

    def test_error_text_omits_inline_ui_and_image_payloads(self):
        self.assertNotIn('private-node', diagnostics.sanitize_text('capture failed <hierarchy><node text="private-node"/></hierarchy>'))
        self.assertNotIn('YXdlc29tZQ', diagnostics.sanitize_text('capture failed data:image/png;base64,YXdlc29tZQ=='))
        self.assertIsNone(diagnostics.compact_error({'snapshot': {'token': 'secret'}}))
        self.assertEqual(diagnostics.compact_error({'type': 'Error\nprivate content'})['type'], 'UnspecifiedError')

    def test_named_resume_checks_keep_only_small_verdicts(self):
        result = diagnostics.compact_verdict({'status': 'error', 'checks': {
            'resume_a': {'status': 'false', 'reason': 'wrong foreground', 'snapshot': {'xml': 'raw'}},
            'resume_b': {'status': 'error', 'reason': 'token=fixture-secret capture missing',
                         'capture': '/raw/state.json', 'provider': {'all_rows': [1, 2]}}}})
        self.assertEqual(result['checks'][1], {'check': 'resume_a', 'status': 'false', 'reason': 'wrong foreground'})
        self.assertIn('capture missing', result['checks'][0]['reason'])
        self.assertNotIn('fixture-secret', json.dumps(result))
        self.assertNotIn('/raw/', json.dumps(result))
        self.assertNotIn('provider', json.dumps(result))
        self.assertEqual(diagnostics.compact_verdict(result), result)

    def test_failed_subchecks_survive_a_long_successful_prefix(self):
        verdict = {'status': 'error', 'conditions': [
            *({'name': f'ok_{index}', 'status': 'true'} for index in range(50)),
            {'name': 'final_capture', 'status': 'error', 'reason': 'capture unavailable'}]}
        compact = diagnostics.compact_verdict(verdict)
        self.assertEqual(compact['conditions'][0]['name'], 'final_capture')
        self.assertEqual(compact['conditions'][0]['reason'], 'capture unavailable')

    def test_check_tree_has_global_node_depth_and_reason_bounds(self):
        node = {'status': 'error', 'reason': 'x' * 900, 'screenshot': 'raw'}
        for _ in range(4):
            node = {'status': 'false', 'conditions': [node for _ in range(15)]}
        result = diagnostics.compact_verdict(node)
        def nodes(value, depth=0):
            if isinstance(value, dict):
                self.assertLessEqual(depth, diagnostics.VERDICT_DEPTH_LIMIT)
                if 'reason' in value:
                    self.assertLessEqual(len(value['reason']), 500)
                yield value
                for child in value.values():
                    if isinstance(child, list):
                        for item in child:
                            yield from nodes(item, depth + 1)
                    elif isinstance(child, dict):
                        yield from nodes(child, depth + 1)
        self.assertLessEqual(len(list(nodes(result))), diagnostics.VERDICT_NODE_LIMIT)
        self.assertNotIn('screenshot', json.dumps(result))
        self.assertEqual(diagnostics.compact_verdict(result), result)

    def test_compact_run_preserves_score_diagnostics_and_phase_without_raw_data(self):
        run = {'task_success': False, 'recovery_success': None, 'agent_done': False,
               'score_basis': 'forced_failure', 'scoring_policy_version': 2,
               'phase': 'evaluate', 'failed_phase': 'evaluate',
               'budgets': {'max_steps': 20}, 'counts': {'steps': 20},
               'error': {'type': 'CaptureError', 'message': 'capture unavailable token=fixture-secret'},
               'task_check': {'check': 'task_goal', 'status': 'error', 'reason': 'capture unavailable', 'xml': 'raw'},
               'resume_check': None, 'captures': ['/raw/state.json']}
        compact = retention.compact_trial({'id': 'x', 'phase': 'run', 'run': {'report': run}, 'stages': {}})
        small = compact['run']['report']
        for field in ('agent_done', 'score_basis', 'scoring_policy_version', 'phase', 'failed_phase', 'budgets', 'counts'):
            self.assertEqual(small[field], run[field])
        self.assertEqual(small['task_check'], {'check': 'task_goal', 'status': 'error', 'reason': 'capture unavailable'})
        self.assertIsNone(small['resume_check'])
        self.assertNotIn('fixture-secret', json.dumps(compact))
        self.assertNotIn('/raw/', json.dumps(compact))
        self.assertEqual(retention.compact_trial(compact), compact)

    def test_child_diagnostics_only_read_contained_small_regular_receipts(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            stage = root / 'stage'; stage.mkdir()
            inside = stage / 'child.json'
            inside.write_text(json.dumps({'error': {'type': 'DeviceError', 'message': 'inner failure password=fixture-secret'}}))
            report = {'error': {'type': 'LifecycleError', 'message': 'generic contract'},
                      'children': [{'result': str(inside)}]}
            result = diagnostics.failure_message('Preparation failed', report, child_root=stage)
            self.assertIn('inner failure', result)
            self.assertNotIn('fixture-secret', result)
            outside = root / 'outside.json'
            outside.write_text(json.dumps({'error': {'message': 'outside sentinel'}}))
            linked = stage / 'link.json'; linked.symlink_to(outside)
            nested_link = stage / 'directory-link'; nested_link.symlink_to(root, target_is_directory=True)
            large = stage / 'large.json'; large.write_text(' ' * (diagnostics.RECEIPT_BYTE_LIMIT + 1))
            for candidate in (outside, linked, nested_link / 'outside.json', stage / '../outside.json', large):
                with self.subTest(candidate=candidate), patch.object(Path, 'open', wraps=Path.open) as reader:
                    result = diagnostics.failure_message('Preparation failed', {'helper_result': str(candidate)}, child_root=stage)
                    reader.assert_not_called()
                    self.assertEqual(result, 'Preparation failed')

    def test_receipt_errors_cannot_change_failed_identity_verdict(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'result.json'
            child = Path(temporary) / 'child.json'
            child.write_text(json.dumps({'error': {'type': 'DeviceError', 'message': 'inner permission denied token=fixture-secret'}}))
            app_report = {'passed': False, 'error': {'message': 'generic app contract'},
                          'children': [{'result': str(child)}]}
            with self.assertRaises(lifecycle_apps.LifecycleError) as caught:
                lifecycle_apps.verify_stage(path, app_report, 1, task={'id': 2012},
                                            suite={'scenario': None}, state='baseline', phase='prepare')
            self.assertIn('inner permission denied', str(caught.exception))
            self.assertNotIn('fixture-secret', str(caught.exception))
            legacy_report = {'passed': False, 'helper_result': str(child), 'error': {'message': 'generic legacy contract'}}
            with self.assertRaises(lifecycle_legacy.LifecycleError) as caught:
                lifecycle_legacy.verify_stage(path, legacy_report, 1, task={'id': 2008}, suite={})
            self.assertIn('inner permission denied', str(caught.exception))
            self.assertNotIn('fixture-secret', str(caught.exception))

    def test_underlying_helper_validation_retains_short_error_without_payload(self):
        report = {'passed': False, 'error': {'type': 'DeviceError', 'message': 'resource not found api_key=fixture-secret'},
                  'provider_snapshots': ['raw'], 'xml': '<hierarchy/>'}
        for module, callback in ((lifecycle_apps, lambda: lifecycle_apps.validate_child(report, 1, 2012, 'baseline')),
                                 (lifecycle_legacy, lambda: lifecycle_legacy._helper_report_checks(2008, report, 'baseline'))):
            with self.subTest(module=module.__name__), self.assertRaises(module.LifecycleError) as caught:
                callback()
            self.assertIn('resource not found', str(caught.exception))
            self.assertNotIn('fixture-secret', str(caught.exception))
            self.assertNotIn('provider_snapshots', str(caught.exception))


if __name__ == '__main__':
    unittest.main()

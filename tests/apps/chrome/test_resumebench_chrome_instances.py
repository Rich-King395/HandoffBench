"""Bookmark parameter boundaries use one retained instance and an isolated delete fixture."""
from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from resumebench.agents.reference import validate_plan
from resumebench.core.instances import get_instance
from resumebench.evaluation.apps import chrome as evidence
from resumebench.evaluation.checks import Checker
from resumebench.schemas import chrome
from scripts.chrome.instance_config import build, reference_plan
from scripts.chrome.prepare import (
    PreparationError, seed_manifest, validate_manifest, validate_content_assets,
)
from scripts.chrome.seed_config import build as seed_build
from tests.apps.chrome.test_resumebench_chrome import document, score


# The deleted parameter record remains only as renderer/evidence test data.
# It is never loaded through, or inserted into, the active instance registry.
RECORDS = {row['task_id']: row for row in json.loads(
    (Path(__file__).parent / 'fixtures/bookmark-instance-records.json').read_text())}


def record(task_id=2086):
    return deepcopy(RECORDS[task_id] if task_id in RECORDS else get_instance(task_id))


def task_document(task_id, target=False):
    spec = chrome.task_spec(task_id)
    doc = document(target)
    for row in doc['roots']['synced']['children']:
        if row.get('url') == chrome.TARGET['url']:
            row.update(spec['target'])
        elif row.get('url') == chrome.PROTECTED['url']:
            row.update(spec['protected'])
    return doc


def snapshot(doc, task_id):
    spec = chrome.task_spec(task_id)
    return {'status': 'ok', 'source': chrome.SOURCE, 'package': chrome.PACKAGE,
            'task_id': task_id, 'source_task_id': spec['source_task_id'],
            'parameters_sha256': spec['parameters_sha256'],
            'consistency': 'two_equal_atomic_json_reads',
            'rows': evidence.parse_bookmarks(json.dumps(doc))}


def empty_snapshot(task_id):
    doc = task_document(task_id)
    doc['roots']['synced']['children'] = [doc['roots']['synced']['children'][1]]
    return snapshot(doc, task_id)


def base_documents():
    fragment = seed_build()
    return {key: ({key: value} if key != 'scenarios' else value)
            for key, value in fragment.items()}


class ChromeInstanceTests(unittest.TestCase):
    def setUp(self):
        lookup = patch.object(chrome, 'get_instance', side_effect=record)
        lookup.start()
        self.addCleanup(lookup.stop)

    def test_records_require_exact_source_scenario_environment_and_task_urls(self):
        for tid in (2086, 2087):
            original = record(tid)
            self.assertEqual(chrome.validate_record(original), original['parameters'])
            mutations = [
                ('source_task_id', 9999), ('template_id', 'chrome.unknown.v1'),
                ('source_scenario_id', 'chrome_2082_wrong'), ('scenario_id', 'chrome_2086_wrong'),
            ]
            for key, value in mutations:
                with self.subTest(tid=tid, field=key):
                    bad = deepcopy(original); bad[key] = value
                    with self.assertRaises(chrome.ChromeSpecError): chrome.validate_record(bad)
            for key, value in [('url', chrome.TARGET['url']), ('url', original['parameters']['target']['url']+'?copy=1'),
                               ('url', 'https://example.org/grocery-2086.html'), ('name', "ResumeBench user's list")]:
                with self.subTest(tid=tid, object_field=key, value=value):
                    bad = deepcopy(original); bad['parameters']['target'][key] = value
                    with self.assertRaises(chrome.ChromeSpecError): chrome.validate_record(bad)
            bad = deepcopy(original); bad['parameters']['environment']['width'] = 1080.0
            with self.assertRaises(chrome.ChromeSpecError): chrome.validate_record(bad)
            bad = deepcopy(original); bad['parameters']['protected'] = deepcopy(bad['parameters']['target'])
            with self.assertRaises(chrome.ChromeSpecError): chrome.validate_record(bad)
            bad = deepcopy(original); bad['parameters']['unused'] = 'not permitted'
            with self.assertRaises(chrome.ChromeSpecError): chrome.validate_record(bad)

    def test_undeclared_or_other_app_task_never_inherits_chrome_operation(self):
        self.assertIsNone(get_instance(2087))  # The scoped fixture does not register its retired task.
        for tid in (9999, 2084, True, '2086'):
            with self.subTest(tid=tid), self.assertRaises(ValueError): chrome.task_spec(tid)

    def test_new_initials_have_false_goals_and_exact_source_behavior(self):
        for tid, source in ((2086, 2082), (2087, 2083)):
            initial = snapshot(task_document(tid, source == 2083), tid)
            final = snapshot(task_document(tid, source == 2082), tid)
            self.assertEqual(score(initial, kind='initial'), 'true')
            self.assertEqual(score(initial), 'false')
            self.assertEqual(score(initial, final), 'true')
            self.assertEqual(score(initial, kind='preserved'), 'true')

    def test_old_seed_object_cannot_satisfy_new_save_goal(self):
        initial = snapshot(task_document(2086), 2086)
        wrong = task_document(2086, True)
        wrong['roots']['synced']['children'][1].update(chrome.TARGET)
        self.assertEqual(score(initial, snapshot(wrong, 2086)), 'false')
        wrong['roots']['synced']['children'][1].update(chrome.task_spec(2087)['target'])
        self.assertEqual(score(initial, snapshot(wrong, 2086)), 'false')

    def test_delete_requires_real_instance_identity_and_preserves_old_seed(self):
        doc = task_document(2087, True)
        old = dict(chrome.TARGET, type='url', id='10', guid='00000000-0000-4000-a000-000000000010')
        doc['roots']['synced']['children'].append(old)
        initial = snapshot(doc, 2087)
        final = deepcopy(doc); final['roots']['synced']['children'].pop(1)
        self.assertEqual(score(initial, snapshot(final, 2087)), 'true')
        final['roots']['synced']['children'].pop()
        self.assertEqual(score(initial, snapshot(final, 2087)), 'false')
        wrong = deepcopy(doc); wrong['roots']['synced']['children'][1].update(chrome.TARGET)
        self.assertEqual(score(initial, snapshot(wrong, 2087)), 'false')

    def test_instance_protection_rejects_changed_identity_or_sibling_order(self):
        initial = snapshot(task_document(2086), 2086)
        for change in ('identity', 'order'):
            final = task_document(2086, True)
            if change == 'identity':
                final['roots']['synced']['children'][0].update(id='99', guid='00000000-0000-4000-a000-000000000099')
            else:
                final['roots']['synced']['children'].reverse()
            self.assertEqual(score(initial, snapshot(final, 2086)), 'false')

    def test_snapshot_missing_stale_or_cross_instance_binding_is_rejected(self):
        initial = snapshot(task_document(2086), 2086)
        for key, value in [('source_task_id', 2083), ('parameters_sha256', '0'*64), ('task_id', 2087)]:
            bad = deepcopy(initial); bad[key] = value
            with self.subTest(key=key), self.assertRaises(evidence.ChromeEvidenceError):
                evidence.validate_chrome_snapshot(bad)
        bad = deepcopy(initial); del bad['parameters_sha256']
        with self.assertRaises(evidence.ChromeEvidenceError): evidence.validate_chrome_snapshot(bad)

    def test_reader_retains_real_id_parameter_binding_and_read_only_queries(self):
        response = SimpleNamespace(returncode=0, stderr=b'', stdout=json.dumps(task_document(2086)).encode())
        with patch.object(evidence.subprocess, 'run', return_value=response) as run, patch.object(evidence.time, 'sleep'):
            actual = evidence.read_chrome_snapshot('adb', 'emulator-test', 2086)
        self.assertEqual(actual['task_id'], 2086)
        self.assertEqual(actual['source_task_id'], 2082)
        self.assertEqual(actual['parameters_sha256'], chrome.task_spec(2086)['parameters_sha256'])
        self.assertEqual(len(run.call_args_list), 2)
        self.assertTrue(all('su 0 cat ' in call.args[0][-1] for call in run.call_args_list))

    def test_manifest_binds_instance_device_parameters_and_refuses_seed_v1(self):
        original = empty_snapshot(2086)
        manifest = seed_manifest(original, 'same-device')
        self.assertEqual(manifest['version'], 2)
        self.assertEqual(manifest['task_id'], 2086)
        validate_manifest(manifest, snapshot(task_document(2086), 2086), 'same-device')
        for key, value in [('task_id', 2087), ('source_task_id', 2083), ('version', 1),
                           ('parameters_sha256', '0'*64), ('device', 'other-device')]:
            bad = deepcopy(manifest); bad[key] = value
            with self.subTest(key=key), self.assertRaises(PreparationError):
                validate_manifest(bad, original, 'same-device')
        with self.assertRaises(PreparationError):
            validate_manifest(manifest, empty_snapshot(2087), 'same-device')
        from tests.apps.chrome.test_resumebench_chrome import snapshot as seed_snapshot
        seed_doc = document(False); seed_doc['roots']['synced']['children'] = [seed_doc['roots']['synced']['children'][1]]
        old = seed_manifest(seed_snapshot(seed_doc), 'same-device')
        with self.assertRaises(PreparationError): validate_manifest(old, original, 'same-device')

    def test_manifest_refuses_title_collision_and_foreign_inventory_changes(self):
        original = empty_snapshot(2086)
        manifest = seed_manifest(original, 'same-device')
        with self.assertRaises(PreparationError): seed_manifest(snapshot(task_document(2086), 2086), 'same-device')
        changed = task_document(2086)
        changed['roots']['synced']['children'][1]['name'] = 'User edited other bookmark'
        with self.assertRaises(PreparationError): validate_manifest(manifest, snapshot(changed, 2086), 'same-device')
        collision = task_document(2086)
        collision['roots']['synced']['children'][1]['name'] = chrome.task_spec(2086)['target']['name']
        with self.assertRaises(PreparationError): validate_manifest(manifest, snapshot(collision, 2086), 'same-device')

    def test_new_renderer_namespaces_every_parameter_guard_and_preserves_base(self):
        base = base_documents(); before = deepcopy(base)
        fragment = build(base, [record(2086), record(2087)])
        self.assertEqual(base, before)
        self.assertEqual([row['id'] for row in fragment['tasks']], [2086, 2087])
        for tid in (2086, 2087):
            self.assertTrue(any(name.startswith(f'chrome_{tid}_') for name in fragment['checks']))
        for name, rule in fragment['checks'].items():
            self.assertTrue(name.startswith(('chrome_2086_', 'chrome_2087_')))
            if rule.get('source') == chrome.SOURCE:
                self.assertIn(rule['task_id'], (2086, 2087))
                if rule.get('ui_check'): self.assertIn(rule['ui_check'], fragment['checks'])
        for flow in fragment['flows'].values():
            for state in flow['states'].values():
                self.assertIn(state['check'], fragment['checks'])
                if 'action' in state: self.assertIn(state['action']['target'], fragment['locators'])
        for section in ('checks', 'locators', 'flows'):
            encoded = json.dumps(fragment[section])
            self.assertNotIn(chrome.TARGET['name'], encoded)
            self.assertNotIn(chrome.PROTECTED['name'], encoded)
        for scenario in fragment['scenarios']['scenarios']:
            self.assertNotIn('Travel Checklist', scenario['user_intent'])
            self.assertNotIn('Weekend Reading', scenario['user_intent'])
        with self.assertRaises(ValueError): build(base, [record(2086), record(2086)])

    def test_new_handoff_binds_correct_page_to_real_bookmark_effect(self):
        fragment = build(base_documents(), [record(2086), record(2087)])
        checker = Checker({'version': 11, 'checks': fragment['checks']})
        xml = (Path(__file__).parent/'fixtures/target-page.xml').read_text()
        for tid in (2086, 2087):
            spec = chrome.task_spec(tid)
            page = xml.replace(chrome.TARGET['name'], spec['protected']['name']).replace('travel.html', spec['protected']['url'].rsplit('/', 1)[1])
            initial = snapshot(task_document(tid, tid == 2087), tid)
            state = {'xml': page, 'activity': [chrome.PACKAGE+'/com.google.android.apps.chrome.Main'],
                     'initial_chrome_snapshot': initial, 'chrome_snapshot': snapshot(task_document(tid), tid)}
            self.assertEqual(checker.check(f'chrome_{tid}_handoff', state)['status'], 'true')
            bad = task_document(tid, True)
            state['chrome_snapshot'] = snapshot(bad, tid)
            self.assertEqual(checker.check(f'chrome_{tid}_handoff', state)['status'], 'false')

    def test_controlled_assets_match_declared_titles_and_stale_title_is_rejected(self):
        for tid in (2082, 2083, 2086): validate_content_assets(chrome.task_spec(tid))
        bad = chrome.task_spec(2086); bad['target']['name'] = 'ResumeBench Incorrect title'
        with self.assertRaises(PreparationError): validate_content_assets(bad)
        bad = chrome.task_spec(2086); bad['target']['url'] = 'http://127.0.0.1:8765/missing-2086.html'
        with self.assertRaises(PreparationError): validate_content_assets(bad)

    def test_reference_paths_keep_operation_and_twenty_total_decisions(self):
        expected = {2086: (6, 8), 2087: (5, 5)}
        for tid, counts in expected.items():
            for mode, count in zip(('no_takeover', 'takeover'), counts):
                plan = reference_plan(tid, mode); validate_plan(plan)
                self.assertEqual(plan['task_id'], tid)
                self.assertEqual(len(plan['steps']), count)
                self.assertLessEqual(count, 20)
                encoded = json.dumps(plan)
                self.assertNotIn(chrome.TARGET['name'], encoded)
                self.assertNotIn(chrome.PROTECTED['name'], encoded)
                if mode == 'takeover': self.assertEqual(plan['scenario_id'], record(tid)['scenario_id'])


if __name__ == '__main__':
    unittest.main()

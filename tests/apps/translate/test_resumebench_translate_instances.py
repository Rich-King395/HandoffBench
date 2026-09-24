"""Parameter-bound offline phrase outcomes, ownership and preparation boundaries."""
from copy import deepcopy
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock, patch

from resumebench.schemas.translate import TARGET, PROTECTED, contract, contract_sha256, validate_record
from resumebench.evaluation.apps.translate import evaluate_translate, matches
from scripts.translate.configuration import legacy_fragment
from scripts.translate.fixture import FixtureError, manifest_for, reset_sql, validate_ownership
from scripts.translate.instance_config import build, instance_records, reference_plan_from_record
from scripts.translate.prepare import TranslatePreparer
from tests.apps.translate.test_resumebench_translate_evidence import initial, row


class TranslateInstanceTests(unittest.TestCase):
    def setUp(self):
        self.records = {item['task_id']: item for item in instance_records()}
        self.lookup = patch('resumebench.core.instances.get_instance', side_effect=lambda tid: deepcopy(self.records.get(tid)))
        self.lookup.start()
        self.addCleanup(self.lookup.stop)

    def start(self, tid):
        value = initial(tid)
        if contract(tid)['operation'] == 'remove':
            target = contract(tid)['target']
            value['tables']['saved'].append(row(target, '*target'))
            value['tables']['history'].append(row(target, '*target-history'))
        return value

    def outcome(self, current, before=None, kind='goal'):
        state = {'translate_snapshot': current}
        if before is not None:
            state['initial_translate_snapshot'] = before
        return evaluate_translate({'source': 'android_translate', 'package': current['package'],
                                   'task_id': current['task_id'], 'kind': kind}, state)['status']

    def test_save_requires_own_phrase_and_exact_offline_translation(self):
        before = self.start(2116)
        self.assertEqual(self.outcome(before, kind='initial'), 'true')
        self.assertEqual(self.outcome(before, before), 'false')
        target = contract(2116)['target']
        correct = deepcopy(before)
        correct['tables']['saved'].append(row(target, '*target'))
        self.assertEqual(self.outcome(correct, before), 'true')
        for wrong in (TARGET, {**target, 'tl': 'zh-CN'}, {**target, 'output': 'Incorrect output'}):
            after = deepcopy(before)
            after['tables']['saved'].append(row(wrong, '*target'))
            self.assertEqual(self.outcome(after, before), 'false')
        correct['tables']['saved'].append(row(target, '*target-duplicate'))
        self.assertEqual(self.outcome(correct, before), 'false')

    def test_remove_preserves_seed_and_protection_phrase(self):
        before = self.start(2117)
        before['tables']['saved'].append(row(TARGET, '*z-seed'))
        self.assertEqual(self.outcome(before, kind='initial'), 'true')
        self.assertEqual(self.outcome(before, before), 'false')
        after = deepcopy(before)
        after['tables']['saved'] = [item for item in after['tables']['saved'] if item['id'] != '*target']
        self.assertEqual(self.outcome(after, before), 'true')
        self.assertEqual(self.outcome(after, before, 'handoff'), 'true')
        for identifier in ('*protected', '*z-seed'):
            damaged = deepcopy(after)
            damaged['tables']['saved'] = [item for item in damaged['tables']['saved'] if item['id'] != identifier]
            self.assertEqual(self.outcome(damaged, before), 'false')

    def test_save_initial_rejects_target_already_in_history(self):
        before = self.start(2116)
        before['tables']['history'].append(row(contract(2116)['target'], '*target-history'))
        self.assertEqual(self.outcome(before, kind='initial'), 'false')

    def test_parameter_change_invalidates_bound_evidence(self):
        before = self.start(2116)
        digest = contract_sha256(2116)
        self.records[2116]['parameters']['translated_text'] = 'Otro texto.'
        self.assertNotEqual(contract_sha256(2116), digest)
        with self.assertRaisesRegex(ValueError, 'translate_contract_binding_mismatch'):
            self.outcome(before, kind='initial')

    def test_other_task_manifest_is_not_reusable(self):
        original = self.start(2116)
        manifest = manifest_for(2116, 'emulator-5558', original, original)
        with self.assertRaisesRegex(FixtureError, 'invalid_translate_ownership_manifest'):
            validate_ownership(self.start(2117), 2117, 'emulator-5558', manifest)

    def test_owned_reset_removes_only_instance_target(self):
        before = self.start(2117)
        before['tables']['saved'].append(row(TARGET, '*z-seed'))
        connection = sqlite3.connect(':memory:')
        self.addCleanup(connection.close)
        fields = before['tables']['saved'][0]
        columns = ', '.join('"'+name+'" '+('INTEGER' if type(value) is int else 'TEXT') for name, value in fields.items())
        connection.execute('CREATE TABLE entries ('+columns+')')
        connection.execute('PRAGMA user_version=2')
        for item in before['tables']['saved']:
            connection.execute('INSERT INTO entries VALUES ('+', '.join('?' for _ in item)+')', tuple(item.values()))
        sql = reset_sql(before, 'saved').replace('.bail on\n', '')
        connection.executescript(sql)
        self.assertEqual(connection.execute('SELECT id FROM entries ORDER BY id').fetchall(), [('*protected',), ('*z-seed',)])

    def worker(self, tid, directory, snapshots):
        worker = TranslatePreparer(Mock(serial='emulator-5558'), tid, directory, {})
        worker.snapshot = Mock(side_effect=snapshots)
        worker.reset_owned = Mock()
        worker.home = Mock()
        worker.set_language = Mock()
        worker.save_phrase = Mock(return_value={'directory': 'ui-detail'})
        worker.wait = Mock(return_value={'directory': 'ui-home'})
        return worker

    def test_normal_save_prepare_does_not_translate_target(self):
        before = self.start(2116)
        with tempfile.TemporaryDirectory() as directory:
            worker = self.worker(2116, directory, [before, before])
            worker.run('baseline', manifest_path=Path(directory)/'ownership.json', seed_owned_phrases=True)
            worker.save_phrase.assert_not_called()
            manifest = json.loads((Path(directory)/'ownership.json').read_text())
            self.assertEqual(manifest['task_id'], 2116)
            self.assertEqual(manifest['contract_sha256'], contract_sha256(2116))

    def test_remove_prepare_uses_own_phrase(self):
        after = self.start(2117)
        before = deepcopy(after)
        for table in ('saved', 'history'):
            before['tables'][table] = [item for item in before['tables'][table] if not matches(item, contract(2117)['target'])]
        with tempfile.TemporaryDirectory() as directory:
            worker = self.worker(2117, directory, [before, after])
            worker.run('baseline', manifest_path=Path(directory)/'ownership.json', seed_owned_phrases=True)
            worker.save_phrase.assert_called_once_with(contract(2117)['target'])

    def test_render_rebinds_exact_ui_private_checks_and_references(self):
        seed = legacy_fragment()
        base = {name: {name: seed[name]} for name in ('tasks', 'checks', 'flows', 'locators', 'recipes')}
        base['scenarios'] = {'entries': seed['entries'], 'scenarios': seed['scenarios']}
        frozen = deepcopy(base)
        result = build(base, list(self.records.values()))
        self.assertEqual(base, frozen)
        for tid, source in ((2116, 2100), (2117, 2101)):
            target = contract(tid)['target']
            check = result['checks'][f'translate_{tid}_goal']
            self.assertEqual(check['task_id'], tid)
            encoded = json.dumps({key: value for key, value in result['checks'].items() if f'_{tid}_' in key}, ensure_ascii=False)
            self.assertIn(target['input'], encoded)
            self.assertIn(target['output'], encoded)
            self.assertNotIn(TARGET['input'], encoded)
            for mode in ('no_takeover', 'takeover'):
                reference = reference_plan_from_record(self.records[tid], mode)
                self.assertEqual(reference['task_id'], tid)
                self.assertLessEqual(len(reference['steps']), 20)
                self.assertIn(target['input'], json.dumps(reference, ensure_ascii=False))
                self.assertNotIn(TARGET['input'], json.dumps(reference))

    def test_rejects_seed_protected_and_unsafe_selector_parameters(self):
        for value in (TARGET['input'], PROTECTED['input'], "Don't go.", 'Text\nmore', ' padded '):
            bad = deepcopy(self.records[2116])
            bad['parameters']['source_text'] = value
            with self.assertRaises(ValueError):
                validate_record(bad)


if __name__ == '__main__':
    unittest.main()

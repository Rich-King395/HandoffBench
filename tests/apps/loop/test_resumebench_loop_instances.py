"""Parameter instances retain Loop identities, complete histories and blind takeover."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from resumebench.schemas.loop import contract, task_ids, spec_from_record, contract_sha256
from resumebench.evaluation.apps.loop import LoopEvidenceError, validate_loop_snapshot, read_loop_snapshot
from scripts.loop.fixture import FixtureError, prepare_operations
from scripts.loop.instance_config import instance_records, fragment_from_records, reference_plan_from_record
from scripts.loop.prepare import LoopPreparer
from resumebench.agents.reference import validate_plan
from resumebench.evaluation.checks import Checker
from tests.apps.loop.test_resumebench_loop_evidence import prepared, habit, verdict, encoded
from tests.apps.loop.test_resumebench_loop_configuration import state, EDIT_ACTIVITY

RECORDS = {row['task_id']: row for row in instance_records() if row['source_task_id'] in (2102, 2103)}
ROOT = Path(__file__).resolve().parents[3]


class LoopInstanceTests(unittest.TestCase):
    def setUp(self):
        for name in ('resumebench.schemas.loop.get_instance', 'scripts.loop.prepare.get_instance'):
            mock = patch(name, side_effect=lambda tid: deepcopy(RECORDS.get(tid)))
            mock.start()
            self.addCleanup(mock.stop)

    def initial(self, tid):
        value = prepared(tid)
        value['parameters_sha256'] = contract(tid)['parameters_sha256']
        return value

    def goal(self, before):
        value, spec = deepcopy(before), contract(before['task_id'])
        if spec['source_task_id'] == 2102:
            value['tables']['Habits'].append(habit(4, **spec['target']))
        else:
            value['tables']['Habits'][-1]['name'] = spec['target']['new_name']
        return value

    def test_instance_identity_and_distinct_parameters(self):
        self.assertEqual(contract(2118)['source_task_id'], 2102)
        self.assertEqual(contract(2119)['source_task_id'], 2103)
        self.assertEqual(contract(2118)['target']['name'], 'Stretch 5 Minutes')
        self.assertEqual(contract(2119)['target']['new_name'], 'Walk 20 Minutes')
        self.assertNotEqual(contract_sha256(2118), contract_sha256(2102))
        with patch('resumebench.schemas.loop.instances_for_source', side_effect=lambda source: [r for r in RECORDS.values() if r['source_task_id'] == source]):
            self.assertEqual(task_ids(), (2102, 2103, 2110, 2111, 2118, 2119))

    def test_unknown_foreign_records_and_malformed_parameters_fail(self):
        with self.assertRaises(ValueError): contract(2120)
        for field, value in [('task_id', True), ('source_task_id', 2110), ('app', 'other'), ('scenario_id', 'loop_2102_complete_creation')]:
            changed = deepcopy(RECORDS[2118]); changed[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError): spec_from_record(changed)
        for field, value in [('target', {'name': 'Water Plants', 'question': 'Other?'}),
                             ('target', {'name': "can't", 'question': 'Other?'}), ('environment', {})]:
            changed = deepcopy(RECORDS[2118]); changed['parameters'][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError): spec_from_record(changed)
        changed = deepcopy(RECORDS[2119]); changed['parameters']['target']['name'] = 'Water Plants'
        with self.assertRaises(ValueError): spec_from_record(changed)

    def test_completion_and_takeover_follow_source_operation(self):
        for tid in RECORDS:
            initial = self.initial(tid)
            self.assertEqual(verdict(initial, kind='initial'), 'true')
            self.assertEqual(verdict(initial, initial), 'false')
            self.assertEqual(verdict(self.goal(initial), initial), 'true')
            self.assertEqual(verdict(initial, initial, 'checkpoint'), 'true')
            if tid == 2118:
                self.assertEqual(verdict(self.goal(initial), initial, 'handoff'), 'true')
                self.assertEqual(verdict(initial, initial, 'handoff'), 'false')
            else:
                handoff = deepcopy(initial); handoff['foreground']['binding'] = 'resumed_detail'
                self.assertEqual(verdict(handoff, initial, 'handoff'), 'true')
                self.assertEqual(verdict(self.goal(handoff), initial, 'handoff'), 'false')

    def test_seed_targets_never_satisfy_parameter_goal(self):
        for tid in RECORDS:
            initial = self.initial(tid); wrong = deepcopy(initial)
            if tid == 2118:
                wrong['tables']['Habits'].append(habit(4, **contract(2102)['target']))
            else:
                wrong['tables']['Habits'][-1]['name'] = contract(2103)['target']['new_name']
            self.assertEqual(verdict(wrong, initial), 'false')

    def test_creation_duplicates_question_frequency_reminder_and_checkins_fail(self):
        initial = self.initial(2118)
        for field, value in [('question', 'Wrong?'), ('freq_den', 7), ('reminder_hour', 9), ('type', 1)]:
            changed = self.goal(initial); changed['tables']['Habits'][-1][field] = value
            self.assertEqual(verdict(changed, initial), 'false')
        changed = self.goal(initial); changed['tables']['Habits'].append(habit(5, **contract(2118)['target']))
        self.assertEqual(verdict(changed, initial), 'false')
        changed = self.goal(initial)
        changed['tables']['Repetitions'].append({'id': 4, 'habit': 4, 'timestamp': 42, 'value': 2, 'notes': ''})
        self.assertEqual(verdict(changed, initial), 'false')

    def test_all_protected_habits_and_complete_histories_remain_exact(self):
        for tid in RECORDS:
            initial = self.initial(tid)
            for index in (0, 1):
                changed = self.goal(initial); changed['tables']['Habits'][index]['color'] = 19
                self.assertEqual(verdict(changed, initial), 'false')
            for index in range(3):
                changed = self.goal(initial); changed['tables']['Repetitions'][index]['notes'] = 'changed'
                self.assertEqual(verdict(changed, initial), 'false')
        initial = self.initial(2119)
        for field, value in [('uuid', 'recreated'), ('question', 'changed'), ('reminder_days', 0)]:
            changed = self.goal(initial); changed['tables']['Habits'][-1][field] = value
            self.assertEqual(verdict(changed, initial), 'false')
        wrong = deepcopy(initial); wrong['foreground']['habit_id'] = 2
        self.assertEqual(verdict(wrong, initial, 'checkpoint'), 'false')

    def test_snapshots_and_manifests_cannot_cross_instances_or_parameters(self):
        for tid in RECORDS:
            initial = self.initial(tid)
            manifest, operations, _ = prepare_operations(initial, tid, 'device', seed_owned_habits=True)
            self.assertEqual(operations, [])
            self.assertEqual(manifest['parameters_sha256'], contract(tid)['parameters_sha256'])
            for digest in (None, '0' * 64):
                changed = deepcopy(initial); changed['parameters_sha256'] = digest
                with self.assertRaises(LoopEvidenceError): validate_loop_snapshot(changed)
                changed = deepcopy(manifest); changed['parameters_sha256'] = digest
                with self.assertRaises(FixtureError): prepare_operations(initial, tid, 'device', manifest=changed)
            with self.assertRaises(FixtureError): prepare_operations(initial, tid, 'another-device', manifest=manifest)
        with self.assertRaises(FixtureError): prepare_operations(self.initial(2118), 2118, 'device', manifest=manifest)
        with self.assertRaises(LoopEvidenceError): verdict(self.goal(self.initial(2118)), self.initial(2119))

    def test_owned_rename_is_only_permitted_write_and_creation_requires_restore(self):
        initial = self.initial(2119)
        manifest, _, _ = prepare_operations(initial, 2119, 'device', seed_owned_habits=True)
        _, operations, expected = prepare_operations(self.goal(initial), 2119, 'device', manifest=manifest)
        self.assertEqual(len(operations), 1)
        self.assertEqual(expected['tables'], initial['tables'])
        self.assertIn('WHERE id=3', operations[0])
        wrong = self.goal(initial); wrong['tables']['Repetitions'][-1]['notes'] = 'changed'
        with self.assertRaises(FixtureError): prepare_operations(wrong, 2119, 'device', manifest=manifest)
        initial = self.initial(2118)
        manifest, _, _ = prepare_operations(initial, 2118, 'device', seed_owned_habits=True)
        for supplied in (None, manifest):
            with self.assertRaises(FixtureError): prepare_operations(self.goal(initial), 2118, 'device', manifest=supplied, seed_owned_habits=True)

    def test_measured_rename_form_accepts_only_new_instance_target(self):
        fragment = fragment_from_records(list(RECORDS.values()))
        checker = Checker({'version': 11, 'checks': fragment['checks']})
        old = state('loop-rename-draft.xml', EDIT_ACTIVITY)
        updated = dict(old, xml=old['xml'].replace('Walk 15 Minutes', 'Walk 20 Minutes'))
        self.assertEqual(checker.check('loop_2119_entry_ui', updated)['status'], 'true')
        self.assertEqual(checker.check('loop_2119_entry_ui', old)['status'], 'false')
        text = json.dumps(fragment)
        self.assertNotIn('loop_2102_', text)
        self.assertNotIn('loop_2103_', text)
        for record in RECORDS.values():
            for mode in ('no_takeover', 'takeover'):
                plan = reference_plan_from_record(record, mode)
                validate_plan(plan)
                self.assertLessEqual(len(plan['steps']), 20)
                self.assertEqual(plan, json.loads((ROOT / f'scripts/loop/reference/{record["task_id"]}-{mode}.json').read_text()))
                if mode == 'takeover': self.assertEqual(plan['scenario_id'], record['scenario_id'])

    @patch('resumebench.evaluation.apps.loop.subprocess.run')
    def test_collector_binds_new_parameters_and_rename_activity(self, run):
        before = self.initial(2119)
        raw_activity = (Path(__file__).parent / 'fixtures/edit_activity.txt').read_text()
        run.side_effect = [subprocess.CompletedProcess([], 0, value, '') for value in (encoded(before), raw_activity, encoded(before), raw_activity)]
        snapshot = read_loop_snapshot('/adb', 'device', 2119)
        self.assertEqual(snapshot['parameters_sha256'], contract(2119)['parameters_sha256'])
        self.assertEqual(snapshot['foreground']['habit_id'], 3)
        self.assertEqual(run.call_count, 4)

    def test_entry_preparation_uses_parameter_branch_and_no_creation_for_rename(self):
        for tid in RECORDS:
            with tempfile.TemporaryDirectory() as temp:
                report = {}; device = Mock(adb_path='/adb', serial='device')
                worker = LoopPreparer(device, tid, temp, report)
                worker.wait_check = Mock(return_value={})
                before = self.initial(tid)
                with patch('scripts.loop.prepare.prepare_fixture', return_value={'fixture_manifest': 'fixture'}), patch('scripts.loop.prepare.read_loop_snapshot', return_value=before):
                    worker.run('entry', manifest_path='fixture', seed_owned_habits=True)
                actions = report['operations']
                if tid == 2118:
                    self.assertEqual([a['text'] for a in actions if a['op'] == 'input'],
                        ['Stretch 5 Minutes', 'Did you stretch for 5 minutes today?'])
                else:
                    self.assertEqual([a['text'] for a in actions if a['op'] == 'replace_text'], ['Walk 20 Minutes'])
                    self.assertFalse(any(a.get('target', {}).get('value', '').endswith('actionCreateHabit') for a in actions))
                self.assertEqual(actions[-1], {'op': 'hide_keyboard'})


if __name__ == '__main__': unittest.main()

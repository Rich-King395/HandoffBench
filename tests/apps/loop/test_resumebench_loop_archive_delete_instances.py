"""Owned archive/delete parameters preserve the original seeds and identities."""
from copy import deepcopy
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock, patch

from resumebench.agents.reference import validate_plan
from resumebench.evaluation.apps.loop import LoopEvidenceError, fixture_valid
from resumebench.evaluation.checks import Checker
from resumebench.schemas.loop import contract, SCHEMA, task_ids
from scripts.loop.fixture import FixtureError, prepare_operations, transaction_sql
from scripts.loop.instance_config import instance_records, fragment_from_records, reference_plan_from_record
from scripts.loop.prepare import LoopPreparer
from scripts.loop.configuration import fragment
from tests.apps.loop.test_resumebench_loop_evidence import verdict
from tests.apps.loop.test_resumebench_loop_round2 import seed
from tests.apps.loop.test_resumebench_loop_round2_configuration import state

RECORDS = {row['task_id']: row for row in instance_records() if row['source_task_id'] in (2110, 2111)}
ROOT = Path(__file__).resolve().parents[3]


class LoopArchiveDeleteInstanceTests(unittest.TestCase):
    def setUp(self):
        for name in ('resumebench.schemas.loop.get_instance', 'scripts.loop.prepare.get_instance'):
            mock = patch(name, side_effect=lambda tid: deepcopy(RECORDS.get(tid)))
            mock.start()
            self.addCleanup(mock.stop)

    def original(self, tid):
        spec = contract(tid)
        value = seed(spec['source_task_id'])
        value.update(task_id=tid, parameters_sha256=spec['parameters_sha256'])
        return value

    def prepared(self, tid):
        manifest, operations, current = prepare_operations(self.original(tid), tid, 'device', seed_owned_habits=True)
        current['foreground']['habit_id'] = tid
        return manifest, operations, current

    def goal(self, initial):
        current, tid = deepcopy(initial), initial['task_id']
        if contract(tid)['source_task_id'] == 2110:
            next(row for row in current['tables']['Habits'] if row['id'] == tid)['archived'] = 1
        else:
            current['tables']['Habits'] = [row for row in current['tables']['Habits'] if row['id'] != tid]
            current['tables']['Repetitions'] = [row for row in current['tables']['Repetitions'] if row['habit'] != tid]
        return current

    def test_fresh_seed_creates_only_owned_target_and_fixed_history(self):
        for tid in RECORDS:
            original = self.original(tid)
            manifest, operations, current = self.prepared(tid)
            self.assertEqual(len(operations), 3)
            self.assertTrue(all(sql.startswith('INSERT INTO') for sql in operations))
            self.assertEqual(manifest['owned']['target'], contract(tid)['target_identity'])
            self.assertEqual(manifest['original_snapshot'], original)
            self.assertEqual(current['tables']['Habits'][:-1], original['tables']['Habits'])
            self.assertEqual(current['tables']['Repetitions'][:-2], original['tables']['Repetitions'])
            self.assertEqual(current['tables']['Repetitions'][-2:], contract(tid)['target_history'])
            self.assertEqual(verdict(current, kind='initial'), 'true')
            self.assertEqual(prepare_operations(current, tid, 'device', manifest=manifest)[1], [])
            self.assertEqual(verdict(current, current), 'false')
            self.assertEqual(verdict(self.goal(current), current), 'true')

    def test_existing_names_id_uuid_or_history_cannot_be_claimed(self):
        for tid in RECORDS:
            _, _, current = self.prepared(tid)
            with self.assertRaises(FixtureError):
                prepare_operations(current, tid, 'device', seed_owned_habits=True)
            for field, value in contract(tid)['target_identity'].items():
                wrong = self.original(tid)
                wrong['tables']['Habits'][0][field] = value
                wrong['tables']['Habits'].sort(key=lambda row: row['id'])
                if field == 'id':
                    wrong['tables']['Repetitions'][0]['habit'] = value
                with self.assertRaises(FixtureError):
                    prepare_operations(wrong, tid, 'device', seed_owned_habits=True)
            wrong = self.original(tid)
            wrong['tables']['Habits'][0]['name'] = contract(tid)['target']['name']
            with self.assertRaises(FixtureError):
                prepare_operations(wrong, tid, 'device', seed_owned_habits=True)
            wrong = self.original(tid)
            wrong['tables']['Repetitions'][0]['id'] = contract(tid)['target_history'][0]['id']
            wrong['tables']['Repetitions'].sort(key=lambda row: row['id'])
            with self.assertRaises(FixtureError):
                prepare_operations(wrong, tid, 'device', seed_owned_habits=True)

    def test_completed_target_and_manifest_tampering_require_restore(self):
        for tid in RECORDS:
            manifest, _, current = self.prepared(tid)
            with self.assertRaises(FixtureError):
                prepare_operations(self.goal(current), tid, 'device', manifest=manifest)
            for field in ('parameters_sha256', 'contract_sha256'):
                wrong = deepcopy(manifest); wrong[field] = '0' * 64
                with self.assertRaises(FixtureError): prepare_operations(current, tid, 'device', manifest=wrong)
            wrong = deepcopy(manifest)
            wrong['baseline_snapshot']['tables']['Habits'][0]['color'] = 99
            with self.assertRaises(FixtureError): prepare_operations(current, tid, 'device', manifest=wrong)
            wrong = deepcopy(current); wrong['tables']['Habits'][-1]['uuid'] = 'replacement'
            self.assertFalse(fixture_valid(wrong['tables'], tid))
            with self.assertRaises(FixtureError): prepare_operations(wrong, tid, 'device', manifest=manifest)

    def test_sql_transaction_appends_fixture_and_rejects_changed_precondition(self):
        tid = 2134
        before = self.original(tid)
        _, operations, current = self.prepared(tid)
        connection = sqlite3.connect(':memory:')
        self.addCleanup(connection.close)
        connection.row_factory = sqlite3.Row
        connection.execute('PRAGMA user_version=25')
        for table, fields in SCHEMA.items():
            columns = ','.join('"' + key + '"' for key in fields)
            connection.execute(f'CREATE TABLE "{table}" ({columns})')
            for row in before['tables'][table]:
                placeholders = ','.join('?' for _ in row)
                connection.execute(f'INSERT INTO "{table}" VALUES ({placeholders})', tuple(row.values()))
        connection.commit()
        sql = transaction_sql(before, operations).replace('.bail on\n', '')
        connection.executescript(sql)
        for table in SCHEMA:
            actual = [dict(row) for row in connection.execute(f'SELECT * FROM "{table}" ORDER BY id')]
            self.assertEqual(actual, current['tables'][table])
        with self.assertRaises(sqlite3.IntegrityError): connection.executescript(sql)

    def test_archive_keeps_same_target_history_and_all_other_habits(self):
        _, _, before = self.prepared(2134)
        for table, index, field, value in (
                ('Habits', -1, 'uuid', 'replacement'), ('Habits', -1, 'question', 'Other?'),
                ('Repetitions', -1, 'notes', 'changed'), ('Habits', 2, 'archived', 1),
                ('Repetitions', 2, 'notes', 'changed')):
            current = self.goal(before); current['tables'][table][index][field] = value
            self.assertEqual(verdict(current, before), 'false')
        deleted = self.goal(before)
        deleted['tables']['Habits'].pop()
        deleted['tables']['Repetitions'] = deleted['tables']['Repetitions'][:-2]
        self.assertEqual(verdict(deleted, before), 'false')
        self.assertEqual(verdict(self.goal(before), before, 'handoff'), 'true')
        self.assertEqual(verdict(before, before, 'handoff'), 'false')

    def test_delete_preserves_evening_walk_and_exact_foreground_binding(self):
        _, _, before = self.prepared(2135)
        self.assertEqual(verdict(before, before, 'handoff'), 'true')
        self.assertEqual(verdict(self.goal(before), before, 'handoff'), 'false')
        wrong = self.goal(before); wrong['tables']['Habits'][2]['archived'] = 1
        self.assertEqual(verdict(wrong, before), 'false')
        wrong = self.goal(before); wrong['tables']['Repetitions'][2]['notes'] = 'changed'
        self.assertEqual(verdict(wrong, before), 'false')
        wrong = self.goal(before); wrong['tables']['Repetitions'].append(before['tables']['Repetitions'][-1])
        with self.assertRaises(LoopEvidenceError): verdict(wrong, before)
        wrong = deepcopy(before); wrong['foreground']['habit_id'] = 3
        self.assertEqual(verdict(wrong, before, 'checkpoint'), 'false')
        self.assertEqual(verdict(wrong, before, 'handoff'), 'false')

    def test_derived_ui_references_and_new_browsing_label(self):
        data = fragment_from_records(list(RECORDS.values()))
        checker = Checker({'version': 11, 'checks': data['checks']})
        for tid, fixture in ((2134, 'loop-selected'), (2135, 'loop-delete-handoff-ready')):
            measured = state(fixture)
            rebound = dict(measured, xml=measured['xml'].replace('Evening Walk', contract(tid)['target']['name'])
                           .replace('Did you walk this evening?', contract(tid)['target']['question']))
            suffix = 'entry_ui' if tid == 2134 else 'handoff_ui'
            self.assertEqual(checker.check(f'loop_{tid}_{suffix}', rebound)['status'], 'true')
            self.assertEqual(checker.check(f'loop_{tid}_{suffix}', measured)['status'], 'false')
        old_scenario = next(row for row in fragment()['scenarios'] if row['id'] == 'loop_2111_cancel_delete')
        self.assertEqual(old_scenario['tags'], ['6_progress_rollback', 'task_specific'])
        new_scenario = next(row for row in data['scenarios']['scenarios'] if row['id'] == RECORDS[2135]['scenario_id'])
        self.assertEqual(new_scenario['tags'], ['2_context_switch', 'task_specific'])
        recipe = next(row for row in data['recipes'] if row['task_id'] == 2135)
        self.assertEqual(recipe['scenarios'][0]['takeover_type'], ['2_context_switch'])
        for record in RECORDS.values():
            for mode in ('no_takeover', 'takeover'):
                plan = reference_plan_from_record(record, mode)
                validate_plan(plan)
                self.assertLessEqual(len(plan['steps']), 20)
                self.assertEqual(plan, json.loads((ROOT / f'scripts/loop/reference/{record["task_id"]}-{mode}.json').read_text()))
        with patch('resumebench.schemas.loop.instances_for_source', side_effect=lambda source: [r for r in RECORDS.values() if r['source_task_id'] == source]):
            self.assertEqual(task_ids(), (2102, 2103, 2110, 2111, 2134, 2135))

    def test_entry_preparer_uses_source_branch_for_owned_parameter_target(self):
        for tid in RECORDS:
            with tempfile.TemporaryDirectory() as temp:
                report = {}; device = Mock(adb_path='/adb', serial='device')
                worker = LoopPreparer(device, tid, temp, report)
                worker.wait_check = Mock(return_value={})
                _, _, before = self.prepared(tid)
                with patch('scripts.loop.prepare.prepare_fixture', return_value={'fixture_manifest': 'fixture'}), patch('scripts.loop.prepare.read_loop_snapshot', return_value=before):
                    worker.run('entry', manifest_path='fixture', seed_owned_habits=True)
                actions = report['operations']
                self.assertEqual(actions[0]['op'], 'long_click' if tid == 2134 else 'click')
                self.assertIn(contract(tid)['target']['name'], actions[0]['target']['value'])
                self.assertFalse(any(action['op'] in ('input', 'replace_text', 'hide_keyboard') for action in actions))
                self.assertEqual(len(actions), 1 if tid == 2134 else 3)


if __name__ == '__main__': unittest.main()

"""Loop scoring preserves persistent identities, exact history and owned fixtures."""
from copy import deepcopy
import math
from pathlib import Path
import sqlite3
import subprocess
import unittest
from unittest.mock import patch

from resumebench.schemas.loop import PACKAGE, SOURCE, SCHEMA, SCHEMA_VERSION, contract
from resumebench.evaluation.apps.loop import (
    SCOPE, CONSISTENCY, LoopEvidenceError, evaluate_loop, validate_loop_snapshot,
    parse_inventory, inventory_sql, read_loop_snapshot, parse_foreground,
)
from scripts.loop.fixture import prepare_operations, transaction_sql, FixtureError


def habit(identity, name, question):
    return {'id': identity, 'archived': 0, 'color': 8, 'description': '', 'freq_den': 1,
            'freq_num': 1, 'highlight': 0, 'name': name, 'position': identity - 1,
            'reminder_hour': None, 'reminder_min': None, 'reminder_days': 127,
            'type': 0, 'target_type': 0, 'target_value': 0.0, 'unit': '',
            'question': question, 'uuid': 'owned-habit-' + str(identity)}


def prepared(task=2102):
    return {'foreground': {'package': PACKAGE, 'activity': '.activities.habits.edit.EditHabitActivity',
                'task_id': 96, 'habit_id': 3, 'binding': 'resumed_edit_immediate_detail_parent'},
            'status': 'ok', 'source': SOURCE, 'package': PACKAGE, 'task_id': task,
            'schema_version': SCHEMA_VERSION, 'scope': SCOPE, 'consistency': CONSISTENCY,
            'tables': {'Habits': [
                habit(1, 'ResumeBench Read Daily', 'Did you read today?'),
                habit(2, 'Water Plants', 'Did you water the plants?'),
                habit(3, 'Evening Walk', 'Did you walk this evening?')],
                'Repetitions': [
                    {'id': 1, 'habit': 1, 'timestamp': 1790121600000, 'value': 2, 'notes': ''},
                    {'id': 2, 'habit': 3, 'timestamp': 1789862400000, 'value': 2, 'notes': 'first'},
                    {'id': 3, 'habit': 3, 'timestamp': 1789948800000, 'value': 2, 'notes': 'second'}]}}


def completed(initial):
    result = deepcopy(initial)
    spec = contract(initial['task_id'])
    if initial['task_id'] == 2102:
        result['tables']['Habits'].append(habit(4, **spec['target']))
    else:
        result['tables']['Habits'][2]['name'] = spec['target']['new_name']
    return result


def verdict(current, initial=None, kind='goal'):
    state = {'loop_snapshot': current}
    if initial is not None:
        state['initial_loop_snapshot'] = initial
    return evaluate_loop({'source': SOURCE, 'package': PACKAGE,
        'task_id': current['task_id'], 'kind': kind}, state)['status']


def encoded(snapshot):
    lines = [f'VERSION|{SCHEMA_VERSION}']
    def encode(value):
        if value is None: return 'N'
        if type(value) is int: return 'I' + str(value)
        if type(value) is float: return 'R' + repr(value)
        return 'T' + value.encode().hex().upper()
    for name, fields in SCHEMA.items():
        rows = snapshot['tables'][name]
        lines.append(f'TABLE|{name}|{len(rows)}')
        lines.extend('|'.join(encode(row[field]) for field in fields) for row in rows)
    return '\n'.join([*lines, 'END|LOOP', ''])


class LoopScoringTests(unittest.TestCase):
    def test_initial_and_goal_use_persistence_not_visible_draft(self):
        for task in (2102, 2103):
            before = prepared(task)
            self.assertEqual(verdict(before, kind='initial'), 'true')
            self.assertEqual(verdict(before, before), 'false')
            self.assertEqual(verdict(before, before, 'checkpoint'), 'true')
            self.assertEqual(verdict(completed(before), before), 'true')
            self.assertEqual(verdict(completed(before), kind='initial'), 'false')

    def test_handoff_distinguishes_completion_and_discard(self):
        create, rename = prepared(), prepared(2103)
        self.assertEqual(verdict(completed(create), create, 'handoff'), 'true')
        self.assertEqual(verdict(create, create, 'handoff'), 'false')
        rename['foreground'].update(binding='resumed_detail', activity='.activities.habits.show.ShowHabitActivity')
        self.assertEqual(verdict(rename, rename, 'handoff'), 'true')
        self.assertEqual(verdict(completed(rename), rename, 'handoff'), 'false')

    def test_create_duplicates_wrong_kind_frequency_question_reminder_fail(self):
        before = prepared()
        for change in ({'type': 1}, {'freq_den': 7}, {'question': 'Other question'},
                       {'reminder_hour': 9, 'reminder_min': 0}, {'archived': 1}):
            current = completed(before)
            current['tables']['Habits'][-1].update(change)
            self.assertEqual(verdict(current, before), 'false')
        current = completed(before)
        current['tables']['Habits'].append(habit(5, **contract(2102)['target']))
        self.assertEqual(verdict(current, before), 'false')

    def test_create_must_not_check_in_new_habit(self):
        before = prepared(); current = completed(before)
        current['tables']['Repetitions'].append(
            {'id': 4, 'habit': 4, 'timestamp': 1790121600000, 'value': 2, 'notes': ''})
        self.assertEqual(verdict(current, before), 'false')

    def test_wrong_habit_rename_and_deleted_recreated_target_fail(self):
        before = prepared(2103)
        current = deepcopy(before)
        current['tables']['Habits'][1]['name'] = 'Walk 15 Minutes'
        self.assertEqual(verdict(current, before), 'false')
        current = completed(before)
        current['tables']['Habits'][2].update(id=30, uuid='replacement')
        for row in current['tables']['Repetitions']:
            if row['habit'] == 3: row['habit'] = 30
        self.assertEqual(verdict(current, before), 'false')

    def test_full_history_preserved_not_only_total_count(self):
        before = prepared(2103)
        for change in ({'timestamp': 1790035200000}, {'notes': 'changed'}, {'value': 1}, {'id': 30}):
            current = completed(before)
            current['tables']['Repetitions'][-1].update(change)
            self.assertEqual(verdict(current, before), 'false')
        current = completed(before)
        current['tables']['Repetitions'].pop()
        self.assertEqual(verdict(current, before), 'false')

    def test_every_protected_field_or_record_change_fails(self):
        for task in (2102, 2103):
            before = prepared(task)
            for row_id in (0, 1):
                for field, value in [('color', 2), ('description', 'changed'), ('name', 'Changed'),
                                     ('archived', 1), ('position', 9), ('reminder_days', 1)]:
                    current = completed(before)
                    current['tables']['Habits'][row_id][field] = value
                    self.assertEqual(verdict(current, before), 'false')
            current = completed(before)
            current['tables']['Repetitions'][0]['notes'] = 'changed'
            self.assertEqual(verdict(current, before), 'false')
        before = prepared(2103); current = completed(before)
        current['tables']['Habits'][2]['question'] = 'changed'
        self.assertEqual(verdict(current, before), 'false')

    def test_missing_evidence_initial_task_schema_and_orphan_are_errors(self):
        before = prepared()
        for modify in (lambda s: s.pop('tables'), lambda s: s.update(schema_version=26),
                       lambda s: s['tables']['Repetitions'][0].update(habit=999)):
            current = completed(before); modify(current)
            with self.assertRaises(LoopEvidenceError): verdict(current, before)
        with self.assertRaises(LoopEvidenceError): verdict(completed(before))
        other = prepared(2103)
        with self.assertRaises(LoopEvidenceError): verdict(completed(before), other)


class LoopReadTests(unittest.TestCase):
    def test_typed_projection_round_trip_and_complete_real_fields(self):
        before = prepared()
        before['tables']['Repetitions'][0]['notes'] = 'a|b\n测试'
        parsed = parse_inventory(encoded(before), 2102)
        self.assertEqual(parsed['tables'], before['tables'])
        self.assertIn('"uuid"', inventory_sql())
        self.assertIn('"notes"', inventory_sql())
        self.assertIn('PRAGMA query_only=ON;', inventory_sql())

    def test_truncation_invalid_trailer_and_wrong_version_are_errors(self):
        raw = encoded(prepared())
        for bad in (raw.replace('VERSION|25', 'VERSION|26'), raw.replace('END|LOOP', 'BROKEN'),
                    raw.replace('TABLE|Habits|3', 'TABLE|Habits|4'), raw[:50]):
            with self.assertRaises(LoopEvidenceError): parse_inventory(bad, 2102)

    @patch('resumebench.evaluation.apps.loop.subprocess.run')
    def test_two_equal_reads_never_stop_or_write(self, run):
        run.return_value = subprocess.CompletedProcess([], 0, encoded(prepared()), '')
        actual = read_loop_snapshot('/adb', 'emulator-5558', 2102)
        self.assertEqual(actual['reads'], 2)
        self.assertEqual(run.call_count, 2)
        for call in run.call_args_list:
            self.assertIn('-readonly', call.args[0][-1])
            self.assertNotIn('force-stop', call.args[0][-1])
            self.assertNotIn('UPDATE', call.kwargs['input'])

    @patch('resumebench.evaluation.apps.loop.subprocess.run')
    def test_different_complete_reads_error_instead_of_false(self, run):
        variants = [prepared() for _ in range(3)]
        for i, value in enumerate(variants): value['tables']['Habits'][0]['color'] = i
        run.side_effect = [subprocess.CompletedProcess([], 0, encoded(s), '') for s in variants]
        with self.assertRaisesRegex(LoopEvidenceError, 'changed_during_read'):
            read_loop_snapshot('/adb', 'emulator-5558', 2102)

    @patch('resumebench.evaluation.apps.loop.subprocess.run')
    def test_read_failure_is_error(self, run):
        run.return_value = subprocess.CompletedProcess([], 1, '', 'Permission denied')
        with self.assertRaises(LoopEvidenceError): read_loop_snapshot('/adb', 'emulator-5558', 2102)



class LoopForegroundTests(unittest.TestCase):
    def test_actual_resumed_edit_binds_immediate_parent_id(self):
        raw = (Path(__file__).parent / 'fixtures/edit_activity.txt').read_text()
        result = parse_foreground(raw)
        self.assertEqual(result['habit_id'], 3)
        self.assertEqual(result['binding'], 'resumed_edit_immediate_detail_parent')

    def test_stale_parent_in_different_task_never_binds(self):
        raw = (Path(__file__).parent / 'fixtures/edit_activity.txt').read_text()
        raw = raw.replace('* Hist #1: ActivityRecord{6e2b84c u0 org.isoron.uhabits/.activities.habits.show.ShowHabitActivity t96}',
                          '* Hist #1: ActivityRecord{6e2b84c u0 org.isoron.uhabits/.activities.habits.show.ShowHabitActivity t95}')
        result = parse_foreground(raw)
        self.assertIsNone(result['habit_id'])
        self.assertEqual(result['binding'], 'no_habit_binding')

    def test_wrong_target_parent_false_and_missing_identity_error(self):
        initial = prepared(2103)
        current = deepcopy(initial); current['foreground']['habit_id'] = 2
        self.assertEqual(verdict(current, initial, 'checkpoint'), 'false')
        current.pop('foreground')
        with self.assertRaises(LoopEvidenceError): verdict(current, initial, 'checkpoint')

class LoopOwnershipTests(unittest.TestCase):
    def test_missing_explicit_seed_or_wrong_serial_manifest_rejected(self):
        before = prepared(2103)
        with self.assertRaises(FixtureError): prepare_operations(before, 2103, 'device')
        manifest, operations, _ = prepare_operations(before, 2103, 'device', seed_owned_habits=True)
        self.assertFalse(operations)
        with self.assertRaises(FixtureError):
            prepare_operations(before, 2103, 'other-device', manifest=manifest)

    def test_only_owned_rename_is_reset_and_protection_is_checked(self):
        before = prepared(2103)
        manifest, _, _ = prepare_operations(before, 2103, 'device', seed_owned_habits=True)
        _, operations, expected = prepare_operations(completed(before), 2103, 'device', manifest=manifest)
        self.assertEqual(expected['tables'], before['tables'])
        self.assertEqual(len(operations), 1)
        self.assertTrue(operations[0].startswith('UPDATE Habits SET name='))
        broken = completed(before); broken['tables']['Repetitions'][0]['value'] = 0
        with self.assertRaises(FixtureError): prepare_operations(broken, 2103, 'device', manifest=manifest)
        broken = deepcopy(manifest); broken['owned']['target']['id'] = 99
        with self.assertRaises(FixtureError): prepare_operations(before, 2103, 'device', manifest=broken)

    def test_unowned_existing_creation_never_deleted_by_name(self):
        before = prepared()
        manifest, _, _ = prepare_operations(before, 2102, 'device', seed_owned_habits=True)
        for supplied in (manifest, None):
            with self.assertRaises(FixtureError):
                prepare_operations(completed(before), 2102, 'device', manifest=supplied, seed_owned_habits=True)

    def test_guarded_update_checks_every_row_and_stale_inventory_rolls_back(self):
        before = prepared(2103)
        manifest, _, _ = prepare_operations(before, 2103, 'device', seed_owned_habits=True)
        current = completed(before)
        _, operations, expected = prepare_operations(current, 2103, 'device', manifest=manifest)
        connection = sqlite3.connect(':memory:')
        for table, fields in SCHEMA.items():
            declarations = ['"' + key + '" ' + ('INTEGER' if typ is int else 'REAL' if typ is float else 'TEXT') for key, typ in fields.items()]
            connection.execute('CREATE TABLE "' + table + '" (' + ','.join(declarations) + ')')
            for row in current['tables'][table]:
                connection.execute('INSERT INTO "' + table + '" (' + ','.join(row) + ') VALUES (' + ','.join('?' for _ in row) + ')', list(row.values()))
        connection.execute(f'PRAGMA user_version={SCHEMA_VERSION}')
        connection.commit()
        sql = transaction_sql(current, operations).replace('.bail on\n', '')
        connection.executescript(sql)
        self.assertEqual(connection.execute('SELECT name FROM Habits WHERE id=3').fetchone()[0], 'Evening Walk')
        with self.assertRaises(sqlite3.IntegrityError): connection.executescript(sql)
        connection.rollback()
        self.assertEqual(connection.execute('SELECT name FROM Habits WHERE id=3').fetchone()[0], 'Evening Walk')
        connection.close()


if __name__ == '__main__':
    unittest.main()

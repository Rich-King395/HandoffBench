"""Archive/delete must affect the exact restored seed and its complete history."""
from copy import deepcopy
import unittest
from unittest.mock import patch
import subprocess

from resumebench.schemas.loop import contract, contract_sha256
from resumebench.evaluation.apps.loop import LoopEvidenceError, fixture_valid, read_loop_snapshot
from scripts.loop.fixture import FixtureError, prepare_operations
from tests.apps.loop.test_resumebench_loop_evidence import prepared, verdict, encoded


def seed(task=2110):
    value = prepared(task)
    spec = contract(task)
    value['tables']['Habits'][-1].update(spec['target_identity'])
    value['tables']['Repetitions'][1:] = deepcopy(spec['target_history'])
    value['foreground'].update(binding='resumed_detail', activity='.activities.habits.show.ShowHabitActivity')
    return value


def goal(before):
    value = deepcopy(before)
    if before['task_id'] == 2110:
        value['tables']['Habits'][-1]['archived'] = 1
    else:
        value['tables']['Habits'] = value['tables']['Habits'][:-1]
        value['tables']['Repetitions'] = value['tables']['Repetitions'][:1]
    return value


class LoopRound2ScoringTests(unittest.TestCase):
    def test_initial_and_goal_are_independent_and_identity_bound(self):
        for task in (2110, 2111):
            before = seed(task)
            self.assertEqual(verdict(before, kind='initial'), 'true')
            self.assertEqual(verdict(before, before), 'false')
            self.assertEqual(verdict(goal(before), before), 'true')
            self.assertEqual(verdict(goal(before), kind='initial'), 'false')
            wrong = deepcopy(before); wrong['tables']['Habits'][-1]['uuid'] = 'replacement'
            self.assertFalse(fixture_valid(wrong['tables'], task))
            with self.assertRaises(LoopEvidenceError): verdict(goal(wrong), wrong)

    def test_initial_requires_complete_fixed_seed_history_not_just_two_rows(self):
        for task in (2110, 2111):
            for field, value in (('timestamp', 17), ('notes', 'substituted'), ('value', 1), ('id', 8)):
                current = seed(task); current['tables']['Repetitions'][-1][field] = value
                self.assertEqual(verdict(current, kind='initial'), 'false')

    def test_archive_handoff_is_completed_but_delete_handoff_is_cancelled(self):
        archive, delete = seed(), seed(2111)
        self.assertEqual(verdict(goal(archive), archive, 'handoff'), 'true')
        self.assertEqual(verdict(archive, archive, 'handoff'), 'false')
        self.assertEqual(verdict(delete, delete, 'handoff'), 'true')
        self.assertEqual(verdict(goal(delete), delete, 'handoff'), 'false')

    def test_archive_does_not_accept_deletion_rename_or_replacement(self):
        before = seed()
        candidates = []
        deleted = deepcopy(before); deleted['tables']['Habits'].pop(); deleted['tables']['Repetitions'] = deleted['tables']['Repetitions'][:1]
        candidates.append(deleted)
        renamed = goal(before); renamed['tables']['Habits'][-1]['name'] = 'Archived Evening Walk'; candidates.append(renamed)
        replacement = goal(before); replacement['tables']['Habits'][-1]['uuid'] = 'replacement'; candidates.append(replacement)
        for current in candidates: self.assertEqual(verdict(current, before), 'false')

    def test_archive_only_archived_field_can_change(self):
        before = seed()
        for index in range(3):
            for field, value in (('color', 99), ('position', 9), ('question', 'changed'), ('reminder_days', 3)):
                current = goal(before); current['tables']['Habits'][index][field] = value
                self.assertEqual(verdict(current, before), 'false')
        for index in range(3):
            current = goal(before); current['tables']['Repetitions'][index]['notes'] = 'changed'
            self.assertEqual(verdict(current, before), 'false')

    def test_delete_does_not_accept_archive_or_cancel(self):
        before = seed(2111)
        current = deepcopy(before); current['tables']['Habits'][-1]['archived'] = 1
        self.assertEqual(verdict(current, before), 'false')
        self.assertEqual(verdict(before, before), 'false')

    def test_delete_requires_cascade_and_rejects_orphans_as_evidence_error(self):
        before = seed(2111); current = goal(before)
        current['tables']['Repetitions'].append(deepcopy(before['tables']['Repetitions'][-1]))
        with self.assertRaises(LoopEvidenceError): verdict(current, before)

    def test_delete_protects_all_survivor_fields_ids_order_and_history(self):
        before = seed(2111)
        for index in range(2):
            for field, value in (('color', 99), ('position', 9), ('question', 'changed'), ('uuid', 'new')):
                current = goal(before); current['tables']['Habits'][index][field] = value
                self.assertEqual(verdict(current, before), 'false')
        current = goal(before); current['tables']['Repetitions'][0]['notes'] = 'changed'
        self.assertEqual(verdict(current, before), 'false')
        current = goal(before); current['tables']['Habits'].append(deepcopy(before['tables']['Habits'][-1]))
        self.assertEqual(verdict(current, before), 'false')

    def test_delete_dialog_and_handoff_bind_exact_resumed_detail(self):
        before = seed(2111)
        for kind in ('checkpoint', 'handoff'):
            self.assertEqual(verdict(before, before, kind), 'true')
            for field, value in (('habit_id', 2), ('binding', 'resumed_edit_immediate_detail_parent'), ('package', 'other')):
                current = deepcopy(before); current['foreground'][field] = value
                self.assertEqual(verdict(current, before, kind), 'false')
            current = deepcopy(before); current.pop('foreground')
            with self.assertRaises(LoopEvidenceError): verdict(current, before, kind)

    def test_initial_snapshot_task_mismatch_or_missing_never_scores_absence(self):
        for task in (2110, 2111):
            before = seed(task)
            with self.assertRaises(LoopEvidenceError): verdict(goal(before))
            wrong = deepcopy(before); wrong['task_id'] = 2111 if task == 2110 else 2110
            with self.assertRaises(LoopEvidenceError): verdict(goal(before), wrong)


class LoopRound2FixtureTests(unittest.TestCase):
    def test_new_manifests_bind_exact_seed_without_writes(self):
        for task in (2110, 2111):
            before = seed(task)
            manifest, operations, expected = prepare_operations(before, task, 'device', seed_owned_habits=True)
            self.assertEqual(operations, [])
            self.assertEqual(expected, before)
            self.assertEqual(manifest['initial_contract'], 'loop_habits_round2_v1')
            self.assertEqual(manifest['owned']['target'], contract(task)['target_identity'])
            self.assertEqual(manifest['contract_sha256'], contract_sha256(task))
            self.assertEqual(prepare_operations(before, task, 'device', manifest=manifest)[1], [])

    def test_completed_or_unknown_same_name_seed_requires_snapshot(self):
        for task in (2110, 2111):
            before = seed(task)
            manifest, _, _ = prepare_operations(before, task, 'device', seed_owned_habits=True)
            for passed_manifest in (manifest, None):
                with self.assertRaises(FixtureError):
                    prepare_operations(goal(before), task, 'device', manifest=passed_manifest, seed_owned_habits=True)
            current = deepcopy(before); current['tables']['Habits'][-1]['uuid'] = 'unowned'
            with self.assertRaises(FixtureError): prepare_operations(current, task, 'device', seed_owned_habits=True)

    def test_other_mutations_cannot_be_reset_and_old_contract_not_accepted(self):
        for task in (2110, 2111):
            before = seed(task)
            manifest, _, _ = prepare_operations(before, task, 'device', seed_owned_habits=True)
            current = deepcopy(before); current['tables']['Habits'][0]['color'] = 17
            with self.assertRaises(FixtureError): prepare_operations(current, task, 'device', manifest=manifest)
            manifest['initial_contract'] = 'loop_habits_v1'
            with self.assertRaises(FixtureError): prepare_operations(before, task, 'device', manifest=manifest)

    @patch('resumebench.evaluation.apps.loop.subprocess.run')
    def test_new_delete_preparation_can_skip_activity_but_scoring_reads_it(self, run):
        before = seed(2111)
        run.return_value = subprocess.CompletedProcess([], 0, encoded(before), '')
        read_loop_snapshot('/adb', 'device', 2111, include_foreground=False)
        self.assertEqual(run.call_count, 2)
        for call in run.call_args_list: self.assertNotIn('dumpsys', call.args[0][-1])


if __name__ == '__main__': unittest.main()

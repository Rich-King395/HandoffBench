"""A Notes-only handoff never completes or changes the original habit goal."""
from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import patch, Mock
import tempfile

from resumebench.agents.reference import validate_plan
from resumebench.core.user_effects import UserEffectConfigError
from resumebench.evaluation.checks import Checker
from resumebench.evaluation.apps.loop import (
    evaluate_loop, LoopEvidenceError, validate_loop_user_effects, loop_note_effect,
)
from resumebench.schemas.loop import spec_from_record
from scripts.loop.instance_config import fragment_from_records, reference_plan_from_record
from scripts.loop.prepare import LoopPreparer
from tests.apps.loop.test_resumebench_loop_evidence import prepared, habit

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / 'tests/fixtures/recorded_inputs/loop'
RECORD = json.loads((FIXTURES / 'additional_note_instances.json').read_text())['instances'][0]
TID = RECORD['task_id']


class LoopAdditionalNoteTests(unittest.TestCase):
    def setUp(self):
        self.spec = spec_from_record(RECORD)
        self.data = fragment_from_records([RECORD])
        self.task = self.data['tasks'][0]
        self.scenario = self.data['scenarios']['scenarios'][0]
        self.flow = self.data['flows'][RECORD['scenario_id']]
        for name in ('resumebench.schemas.loop.get_instance', 'scripts.loop.prepare.get_instance'):
            stub = patch(name, side_effect=lambda tid: deepcopy(RECORD) if tid == TID else None)
            stub.start(); self.addCleanup(stub.stop)
        self.initial = prepared(TID)
        self.initial['parameters_sha256'] = self.spec['parameters_sha256']
        self.active = {self.spec['user_effect_id']: loop_note_effect(self.spec)}

    def current(self, note=''):
        result = deepcopy(self.initial)
        row = habit(4, **self.spec['target']); row['description'] = note
        result['tables']['Habits'].append(row)
        return result

    def evaluate(self, current, kind='goal', effects=None):
        state = {'loop_snapshot': current, 'initial_loop_snapshot': self.initial}
        if effects is not None: state['active_user_effects'] = effects
        return evaluate_loop({'source':'android_loop','package':RECORD['app'],
                              'task_id':TID,'kind':kind}, state)['status']

    def test_ordinary_never_requires_hidden_note(self):
        self.assertEqual(self.evaluate(self.current()), 'true')
        self.assertEqual(self.evaluate(self.current(self.spec['user_added_note'])), 'false')
        self.assertEqual(self.evaluate(self.initial), 'false')

    def test_valid_effect_requires_persisted_note_and_requested_goal(self):
        current = self.current(self.spec['user_added_note'])
        for kind in ('goal', 'goal_after_note'):
            self.assertEqual(self.evaluate(current, kind, self.active), 'true')
            self.assertEqual(self.evaluate(self.current(), kind, self.active), 'false')
            self.assertEqual(self.evaluate(self.initial, kind, self.active), 'false')
        current['tables']['Habits'][-1]['question'] = ''
        self.assertEqual(self.evaluate(current, effects=self.active), 'false')

    def test_authorization_cannot_be_inferred_from_final_note(self):
        with self.assertRaises(LoopEvidenceError):
            self.evaluate(self.current(self.spec['user_added_note']), 'goal_after_note')
        wrong = deepcopy(self.active)
        wrong[self.spec['user_effect_id']]['target'] = 'Water Plants'
        with self.assertRaises(LoopEvidenceError): self.evaluate(self.current(), effects=wrong)

    def test_handoff_is_unsaved_and_existing_objects_unchanged(self):
        self.assertEqual(self.evaluate(self.initial, 'handoff'), 'true')
        self.assertEqual(self.evaluate(self.current(self.spec['user_added_note']), 'handoff'), 'false')
        changed = deepcopy(self.initial)
        changed['tables']['Habits'][1]['description'] = self.spec['user_added_note']
        self.assertEqual(self.evaluate(changed, 'handoff'), 'false')

    def test_note_does_not_relax_protected_rows_or_duplicate_check(self):
        changed = self.current(self.spec['user_added_note'])
        changed['tables']['Habits'][1]['description'] = 'damaged'
        self.assertEqual(self.evaluate(changed, effects=self.active), 'false')
        changed = self.current(self.spec['user_added_note'])
        changed['tables']['Habits'].append(habit(5, **self.spec['target']))
        self.assertEqual(self.evaluate(changed, effects=self.active), 'false')
        changed = self.current(self.spec['user_added_note'])
        changed['tables']['Repetitions'][0]['notes'] = 'damaged'
        self.assertEqual(self.evaluate(changed, effects=self.active), 'false')

    def test_effect_validated_against_exact_draft_and_private_resume(self):
        checker = Checker({'version':11,'checks':self.data['checks']})
        self.assertEqual(validate_loop_user_effects(self.scenario,self.task,self.flow,checker),self.active)
        for mutation in ('wrong_target','wrong_note','missing_private_handoff','no_resume', 'weaken_ui'):
            scenario, checks = deepcopy(self.scenario), deepcopy(self.data['checks'])
            if mutation == 'wrong_target': scenario['user_effects'][self.spec['user_effect_id']]['target']='Other'
            elif mutation == 'wrong_note': scenario['user_effects'][self.spec['user_effect_id']]['value']='Other'
            elif mutation == 'missing_private_handoff': checks[f'loop_{TID}_handoff']={}
            elif mutation == 'no_resume': scenario['resume_checks']=[]
            else: checks[f'loop_{TID}_handoff_ui']['conditions'][-1]['exactly']=0
            with self.subTest(mutation=mutation),self.assertRaises(UserEffectConfigError):
                validate_loop_user_effects(scenario,self.task,self.flow,Mock(config={'checks':checks}))

    def test_variant_rejects_other_operations_and_malformed_notes(self):
        for value in ('', '  hidden', 'line\nbreak', 1):
            changed=deepcopy(RECORD);changed['parameters']['user_added_note']=value
            with self.assertRaises(ValueError):spec_from_record(changed)
        changed=deepcopy(RECORD);changed['parameters']['takeover_variant']='arbitrary'
        with self.assertRaises(ValueError):spec_from_record(changed)

    def test_reference_and_public_goal_never_supply_the_hidden_note(self):
        text=json.dumps({'description':self.task['description'],'contract':self.task['visible_contract']})
        self.assertNotIn(self.spec['user_added_note'],text)
        for mode in ('no_takeover','takeover'):
            plan=reference_plan_from_record(RECORD,mode);validate_plan(plan)
            self.assertEqual(len(plan['steps']),7)
            self.assertNotIn(self.spec['user_added_note'],json.dumps(plan))
            self.assertEqual(plan,json.loads((ROOT/f'scripts/loop/reference/{TID}-{mode}.json').read_text()))

    def test_measured_blank_question_entry_and_note_handoff_are_distinct(self):
        from resumebench.devices.appium import normalize_source
        from scripts.loop.configuration import EDIT_ACTIVITY
        def state(name):
            return {'xml': normalize_source((FIXTURES / name).read_text()), 'activity': [EDIT_ACTIVITY]}
        checker = Checker({'version':11, 'checks':self.data['checks']})
        entry = state('loop-add-note-entry.xml')
        handoff = state('loop-add-note-handoff.xml')
        self.assertEqual(checker.check(f'loop_{TID}_entry_ui', entry)['status'], 'true')
        self.assertEqual(checker.check(f'loop_{TID}_handoff_ui', handoff)['status'], 'true')
        self.assertEqual(checker.check(f'loop_{TID}_entry_ui', handoff)['status'], 'false')
        self.assertEqual(checker.check(f'loop_{TID}_handoff_ui', entry)['status'], 'false')
        wrong = dict(handoff, xml=handoff['xml'].replace('Read After Lunch', 'Another Habit'))
        self.assertEqual(checker.check(f'loop_{TID}_handoff_ui', wrong)['status'], 'false')

    def test_entry_preparer_leaves_requested_question_and_note_empty(self):
        with tempfile.TemporaryDirectory() as directory:
            device=Mock(adb_path='/adb',serial='fixture-device');report={}
            worker=LoopPreparer(device,TID,directory,report);worker.wait_check=Mock(return_value={})
            with patch('scripts.loop.prepare.prepare_fixture',return_value={'fixture_manifest':'fixture'}),\
                 patch('scripts.loop.prepare.read_loop_snapshot',return_value=self.initial):
                worker.run('entry',manifest_path='fixture',seed_owned_habits=True)
            inputs=[row['text'] for row in report['operations'] if row['op']=='input']
            self.assertEqual(inputs,[self.spec['target']['name']])


if __name__=='__main__':unittest.main()

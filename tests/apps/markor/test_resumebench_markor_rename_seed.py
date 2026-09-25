"""Measured cancel-rename guards and exact owned-file outcomes for seed2142."""
from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import patch

from resumebench.agents.reference import validate_plan, matching_nodes
from resumebench.evaluation.checks import Checker
from scripts.markor.rename_config import fragment, reference_plan, prepare_entry, SCENARIO, P
from scripts.markor.fixtures import FIXTURES
from scripts.markor.prepare import MAIN, EDITOR, MarkorPreparer
from tests.apps.markor.test_resumebench_markor_preparation import snapshot, page, FakeDevice

FIXTURES_DIR = Path(__file__).parent / 'fixtures'


def measured(name, activity=MAIN):
    return {'xml':(FIXTURES_DIR/name).read_text(), 'activity':[activity]}


class RenameSeedTests(unittest.TestCase):
    def setUp(self):
        self.fragment = fragment()
        self.checker = Checker({'version':6,'checks':self.fragment['checks']})

    def check(self, name, state):
        return self.checker.check(P+name,state)['status']

    def test_measured_entry_requires_complete_unconfirmed_target_name(self):
        state=measured('rename-unsaved-meeting.xml')
        self.assertEqual(self.check('entry',state),'true')
        for name in ('draft.txt','draft.txtmeeting.txt','meeting.txt.txt'):
            wrong={**state,'xml':state['xml'].replace('meeting.txt',name)}
            self.assertEqual(self.check('entry',wrong),'false')
        self.assertEqual(self.check('entry',measured('rename-saved-directory.xml')),'false')

    def test_cancel_keeps_original_selected_then_explicit_deselection_is_required(self):
        cancelled=measured('rename-cancelled-selected.xml')
        directory=measured('rename-cancelled-directory.xml')
        self.assertEqual(self.check('selected',cancelled),'true')
        self.assertEqual(self.check('directory',cancelled),'false')
        self.assertEqual(self.check('directory',directory),'true')
        self.assertEqual(self.check('selected',directory),'false')
        # An unrelated file selection is never mistaken for the cancelled draft.
        wrong={**cancelled,'xml':cancelled['xml'].replace('Selected draft.txt','File draft.txt')}
        self.assertEqual(self.check('selected',wrong),'false')

    def test_handoff_requires_unmodified_protected_note(self):
        state=measured('rename-protected-note.xml',EDITOR)
        self.assertEqual(self.check('handoff',state),'true')
        wrong={**state,'xml':state['xml'].replace('Keep this note unchanged.','Changed.')}
        self.assertEqual(self.check('handoff',wrong),'false')
        wrong={**state,'activity':[MAIN]}
        self.assertEqual(self.check('handoff',wrong),'false')

    def verdict(self, files, *, tid=2142, initial=True):
        state={'xml':'<hierarchy/>','activity':[], 'android_files':snapshot(tid,files=files)}
        if initial:state['initial_android_files']=snapshot(2142)
        return self.check('goal',state)

    def test_exact_goal_rejects_copy_lost_or_changed_content_and_extra_files(self):
        original=FIXTURES[2142]['files'];goal={'meeting.txt':original['draft.txt'],'keep.txt':original['keep.txt']}
        self.assertEqual(self.verdict(goal),'true')
        for wrong in (original,{**goal,'draft.txt':original['draft.txt']},
                      {**goal,'meeting.txt':'Changed.'}, {'meeting.txt':original['draft.txt']},
                      {**goal,'keep.txt':'Changed.'},{**goal,'meeting-copy.txt':original['draft.txt']}):
            self.assertEqual(self.verdict(wrong),'false')
        self.assertEqual(self.verdict(goal,tid=2013),'error')
        self.assertEqual(self.verdict(goal,initial=False),'error')

    def test_checkpoint_rejects_already_renamed_disk_even_if_dialog_matches(self):
        state=measured('rename-unsaved-meeting.xml')
        self.assertEqual(self.check('checkpoint',{**state,'android_files':snapshot(2142)}),'true')
        files=FIXTURES[2142]['files'];renamed={'meeting.txt':files['draft.txt'],'keep.txt':files['keep.txt']}
        self.assertEqual(self.check('checkpoint',{**state,'android_files':snapshot(2142,files=renamed)}),'false')

    def test_reference_selects_all_through_visible_toolbar_and_shares_twenty_decisions(self):
        for mode, decisions in [('no_takeover',8),('takeover',15)]:
            plan=reference_plan(mode);validate_plan(plan)
            self.assertTrue(plan['include_system_windows']);self.assertEqual(len(plan['steps']),decisions)
            names=[s['name'] for s in plan['steps']]
            self.assertIn('initial_select_all',names)
            if mode=='takeover':
                self.assertIn('resume_select_all',names)
                self.assertLess(names.index('leave_protected_note'),names.index('resume_select_draft'))
        states=self.fragment['flows'][SCENARIO]['states']
        self.assertEqual(states['cancelled']['action'],{'op':'click','target':P+'draft'})

    def test_two_public_backs_distinguish_dismissing_keyboard_from_leaving_note(self):
        plan=reference_plan('takeover')
        before=(FIXTURES_DIR/'rename-handoff-keyboard.xml').read_text()
        after=(FIXTURES_DIR/'rename-handoff-keyboard-dismissed.xml').read_text()
        steps={s['name']:s for s in plan['steps']}
        for name, xml in [('dismiss_visible_keyboard',before),('leave_protected_note',after)]:
            action=steps[name]
            self.assertEqual(action['action'],{'action':'back'})
            for guard in action['guards']:
                self.assertEqual(len(matching_nodes(xml,guard['selector'])),guard['count'])
        first_keyboard=steps['dismiss_visible_keyboard']['guards'][-1]
        second_keyboard=steps['leave_protected_note']['guards'][-1]
        self.assertEqual(len(matching_nodes(after,first_keyboard['selector'])),0)
        self.assertEqual(len(matching_nodes(before,second_keyboard['selector'])),1)

    def test_standalone_entry_uses_public_dialog_only_and_never_confirms(self):
        device=FakeDevice(page(2142));device.execute_control=lambda action,deadline:actions.append(action)
        actions=[];report={}
        worker=MarkorPreparer(device,2142,Path('/tmp/offline-markor-rename'),report)
        with patch.object(worker,'wait_page',return_value=measured('rename-unsaved-meeting.xml')):
            prepare_entry(worker)
        self.assertEqual([a['op'] for a in actions],['long_click','click','input'])
        self.assertEqual(actions[-1]['text'],'meeting.txt')
        self.assertTrue(actions[-1]['clear'])
        self.assertFalse(any('button1' in a.get('target',{}).get('value','') for a in actions))


if __name__=='__main__':
    unittest.main()

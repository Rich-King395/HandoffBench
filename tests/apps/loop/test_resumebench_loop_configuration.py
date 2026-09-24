"""Measured form/activity checks reject wrong lifecycle and draft identities."""
from pathlib import Path
import json
import unittest
import xml.etree.ElementTree as ET

from resumebench.agents.reference import validate_plan
from resumebench.devices.appium import normalize_source
from resumebench.evaluation.checks import Checker
from scripts.loop.configuration import fragment, EDIT_ACTIVITY, DETAIL_ACTIVITY, LIST_ACTIVITY, PREFIX

FIXTURES = Path(__file__).parent / 'fixtures'


def state(name, activity):
    return {'xml': normalize_source((FIXTURES / name).read_text()), 'activity': [activity]}


class LoopConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.fragment = fragment()
        self.checker = Checker({'version': 11, 'checks': self.fragment['checks']})

    def test_all_references_use_public_actions_and_total_budget(self):
        for name, plan in self.fragment['references'].items():
            validate_plan(plan)
            self.assertLessEqual(len(plan['steps']), 20)
            checked_in = json.loads((Path('scripts/loop/reference') / (name + '.json')).read_text())
            self.assertEqual(plan, checked_in)
        self.assertEqual(len(self.fragment['tasks']), 4)
        self.assertEqual(len(self.fragment['scenarios']), 4)

    def test_measured_edit_draft_and_discarded_details_are_distinct(self):
        draft = state('loop-rename-draft.xml', EDIT_ACTIVITY)
        discarded = state('loop-after-first-back.xml', DETAIL_ACTIVITY)
        saved = state('loop-rename-saved.xml', DETAIL_ACTIVITY)
        self.assertEqual(self.checker.check('loop_2103_entry_ui', draft)['status'], 'true')
        self.assertEqual(self.checker.check('loop_2103_handoff_ui', discarded)['status'], 'true')
        self.assertEqual(self.checker.check('loop_2103_entry_ui', discarded)['status'], 'false')
        self.assertEqual(self.checker.check('loop_2103_handoff_ui', saved)['status'], 'false')

    def test_measured_initial_list_requires_the_observed_launcher_activity(self):
        measured = json.loads((FIXTURES / 'loop-list-initial.json').read_text())
        initial = {'xml': normalize_source((FIXTURES / 'loop-list-initial.xml').read_text()),
                   'activity': measured['activity']}
        for check in ('loop_2102_initial_ui', 'loop_2103_initial_ui'):
            with self.subTest(check=check):
                self.assertEqual(self.checker.check(check, initial)['status'], 'true')
                for wrong in (EDIT_ACTIVITY, DETAIL_ACTIVITY,
                              'org.isoron.uhabits/.activities.habits.list.ListHabitsActivity'):
                    self.assertEqual(self.checker.check(check,
                        dict(initial, activity=[wrong]))['status'], 'false')

    def test_form_guard_rejects_missing_question_wrong_frequency_and_saved_page(self):
        baseline = state('loop-rename-draft.xml', EDIT_ACTIVITY)
        for resource, changed in [('questionInput', 'Other habit question'),
                                  ('boolean_frequency_picker', 'Every week'),
                                  ('reminderTimePicker', '9:00 AM'), ('nameInput', 'Evening Walk')]:
            current = dict(baseline)
            tree = ET.fromstring(current['xml'])
            for node in tree.iter('node'):
                if node.get('resource-id') == PREFIX + resource:
                    node.set('text', changed)
            current['xml'] = ET.tostring(tree, encoding='unicode')
            self.assertEqual(self.checker.check('loop_2103_entry_ui', current)['status'], 'false')
        wrong_activity = dict(baseline, activity=[LIST_ACTIVITY])
        self.assertEqual(self.checker.check('loop_2103_entry_ui', wrong_activity)['status'], 'false')

    def test_public_contract_declares_every_protection_scored(self):
        first, second = self.fragment['tasks'][:2]
        self.assertIn('do not check it in', first['description'])
        self.assertIn('every existing habit', first['visible_contract'])
        self.assertIn('complete check-in history', second['visible_contract'])
        self.assertIn('Do not delete and recreate', second['visible_contract'])
        for scenario in self.fragment['scenarios']:
            self.assertEqual(scenario['prefix_max_decisions'], 20)
            self.assertEqual(scenario['resume_max_decisions'], 20)


if __name__ == '__main__':
    unittest.main()

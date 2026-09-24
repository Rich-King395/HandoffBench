"""Measured Loop selection/dialog UI and persistent identity must agree."""
from copy import deepcopy
import json
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

from resumebench.agents.reference import matching_nodes
from resumebench.devices.appium import normalize_source
from resumebench.evaluation.checks import Checker
from resumebench.evaluation.apps.loop import parse_foreground
from scripts.loop.configuration import fragment, PREFIX, PACKAGE, DETAIL_ACTIVITY
from scripts.loop.round2_config import selection_overflow
from tests.apps.loop.test_resumebench_loop_round2 import seed, goal

FIXTURES = Path(__file__).parent / 'fixtures'


def state(name):
    return {'xml': normalize_source((FIXTURES / (name + '.xml')).read_text()),
            'activity': [PACKAGE + '/' + json.loads((FIXTURES / (name + '.activity.json')).read_text())]}


class LoopRound2ConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.fragment = fragment()
        self.checker = Checker({'version': 11, 'checks': self.fragment['checks']})

    def test_selected_exact_target_entry_requires_one_identity_not_just_count(self):
        measured = state('loop-selected')
        self.assertEqual(self.checker.check('loop_2110_entry_ui', measured)['status'], 'true')
        tree = ET.fromstring(measured['xml'])
        for node in tree.iter('node'):
            if node.get('class') == 'android.widget.TextView':
                if node.get('text') == 'Evening Walk': node.set('selected', 'false')
                if node.get('text') == 'Water Plants': node.set('selected', 'true')
        wrong = dict(measured, xml=ET.tostring(tree, encoding='unicode'))
        self.assertEqual(self.checker.check('loop_2110_entry_ui', wrong)['status'], 'false')
        tree = ET.fromstring(measured['xml'])
        for node in tree.iter('node'):
            if node.get('text') == 'Water Plants': node.set('selected', 'true')
        multiple = dict(measured, xml=ET.tostring(tree, encoding='unicode'))
        self.assertEqual(self.checker.check('loop_2110_entry_ui', multiple)['status'], 'false')

    def test_selection_overflow_is_scoped_away_from_hidden_normal_toolbar(self):
        measured = state('loop-selected')
        generic = {'equals': {'package': PACKAGE, 'content-desc': 'More options'}}
        self.assertEqual(len(matching_nodes(measured['xml'], generic)), 2)
        self.assertEqual(len(matching_nodes(measured['xml'], selection_overflow())), 1)

    def test_archive_popup_is_not_a_target_bound_entry(self):
        popup = state('loop-archive-entry-ready')
        self.assertEqual(self.checker.check('loop_2110_archive_menu_ui', popup)['status'], 'true')
        self.assertEqual(self.checker.check('loop_2110_entry_ui', popup)['status'], 'false')
        self.assertEqual(self.checker.check('loop_2110_initial_ui', state('loop-selected'))['status'], 'false')

    def test_archive_handoff_requires_exact_saved_business_effect(self):
        current = state('loop-archived-ready')
        current.update(initial_loop_snapshot=seed(), loop_snapshot=goal(seed()))
        self.assertEqual(self.checker.check('loop_2110_handoff', current)['status'], 'true')
        current['loop_snapshot'] = seed()
        self.assertEqual(self.checker.check('loop_2110_handoff', current)['status'], 'false')

    def test_delete_dialog_binds_exact_current_detail_not_generic_yes_button(self):
        measured = state('loop-delete-confirm-ready')
        initial = seed(2111)
        current = dict(measured, loop_snapshot=deepcopy(initial), initial_loop_snapshot=initial)
        self.assertEqual(self.checker.check('loop_2111_checkpoint', current)['status'], 'true')
        current['loop_snapshot']['foreground']['habit_id'] = 2
        self.assertEqual(self.checker.check('loop_2111_checkpoint', current)['status'], 'false')
        current = dict(measured, activity=[PACKAGE + '/.MainActivity'])
        self.assertEqual(self.checker.check('loop_2111_entry_ui', current)['status'], 'false')
        self.assertEqual(self.checker.check('loop_2111_entry_ui', state('loop-detail-menu-ready'))['status'], 'false')

    def test_cancel_handoff_is_original_statistics_and_no_dialog(self):
        measured = state('loop-delete-handoff-ready')
        self.assertEqual(self.checker.check('loop_2111_handoff_ui', measured)['status'], 'true')
        self.assertEqual(self.checker.check('loop_2111_entry_ui', measured)['status'], 'false')
        tree = ET.fromstring(measured['xml'])
        for node in tree.iter('node'):
            if node.get('resource-id') == PREFIX + 'totalCountLabel': node.set('text', '1')
        self.assertEqual(self.checker.check('loop_2111_handoff_ui', dict(measured,
            xml=ET.tostring(tree, encoding='unicode')))['status'], 'false')

    def test_measured_delete_dump_binds_habit_three(self):
        foreground = parse_foreground((FIXTURES / 'delete_activity.txt').read_text())
        self.assertEqual(foreground['habit_id'], 3)
        self.assertEqual(foreground['binding'], 'resumed_detail')
        self.assertEqual(PACKAGE + '/' + foreground['activity'], DETAIL_ACTIVITY)

    def test_archive_reference_verifies_unarchive_without_executing_it(self):
        for mode in ('no_takeover', 'takeover'):
            plan = self.fragment['references']['2110-' + mode]
            self.assertEqual(plan['steps'][-1]['action'], {'action': 'done'})
            self.assertEqual(plan['steps'][-1]['guards'][0]['selector']['equals']['text'], 'Unarchive')
            for step in plan['steps'][:-1]:
                self.assertNotEqual(step.get('selector', {}).get('equals', {}).get('text'), 'Unarchive')


if __name__ == '__main__': unittest.main()

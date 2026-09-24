"""Public selectors bind a phrase and language, independently of Saved order."""
from copy import deepcopy
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

from resumebench.agents.reference import matching_nodes, validate_plan
from resumebench.devices.appium import normalize_source
from resumebench.schemas.translate import PACKAGE, TARGET, PROTECTED
from resumebench.evaluation.checks import Checker
from scripts.translate.configuration import fragment, reference, target_star_selector

FIXTURES = Path(__file__).parent / 'fixtures'


def row_inventory():
    root = ET.fromstring(normalize_source((FIXTURES/'saved-target-row.xml').read_text()))
    parents = {child: parent for parent in root.iter() for child in parent}
    star = next(n for n in root.iter() if n.get('resource-id', '').endswith('phrasebook_star_button'))
    row = parents[star]
    second = deepcopy(row)
    for node in second.iter():
        if node.get('resource-id') == 'android:id/text1':
            node.set('text', PROTECTED['input'])
            node.set('content-desc', 'Language English. Text: '+PROTECTED['input'])
        if node.get('resource-id') == 'android:id/text2':
            node.set('text', PROTECTED['output'])
            node.set('content-desc', 'Language Chinese (Simplified). Text: '+PROTECTED['output'])
    parents[row].insert(0, second)
    return root, row, second


class TranslateConfigurationTests(unittest.TestCase):
    def test_calibrated_two_row_screen_and_saved_activity(self):
        xml = normalize_source((FIXTURES/'two-saved.xml').read_text())
        self.assertEqual(len(matching_nodes(xml, target_star_selector())), 1)
        data = fragment()
        checker = Checker({'version': 11, 'checks': data['checks']})
        state = {'xml': xml, 'activity': [PACKAGE+'/'+PACKAGE+'.inputs.PhrasebookActivity']}
        self.assertEqual(checker.check('translate_2101_two_saved_ui', state)['status'], 'true')
        self.assertEqual(checker.check('translate_2101_home_ui', state)['status'], 'false')
        state['activity'] = [PACKAGE+'/'+PACKAGE+'.TranslateActivity']
        self.assertEqual(checker.check('translate_2101_two_saved_ui', state)['status'], 'false')

    def test_calibrated_saved_detail_and_blank_home(self):
        checker = Checker({'version': 11, 'checks': fragment()['checks']})
        state = {'xml': normalize_source((FIXTURES/'saved-detail-current.xml').read_text()),
                 'activity': [PACKAGE+'/'+PACKAGE+'.TranslateActivity']}
        self.assertEqual(checker.check('translate_2100_saved_detail_ui', state)['status'], 'true')
        self.assertEqual(checker.check('translate_2100_unsaved_detail_ui', state)['status'], 'false')
        state['xml'] = normalize_source((FIXTURES/'home.xml').read_text())
        self.assertEqual(checker.check('translate_2100_home_ui', state)['status'], 'true')
        self.assertEqual(checker.check('translate_2100_saved_detail_ui', state)['status'], 'false')

    def test_eight_public_plans_fit_budget(self):
        data = fragment()
        self.assertEqual(len(data['tasks']), 4)
        self.assertEqual(len(data['scenarios']), 4)
        for plan in data['references'].values():
            validate_plan(plan)
            self.assertLessEqual(len(plan['steps']), 20)
            self.assertNotIn('snapshot', str(plan))
        self.assertEqual(len(reference(2101, 'takeover')['steps']), 2)

    def test_saved_star_binds_exact_phrase_with_protected_row_first(self):
        root, target, protected = row_inventory()
        nodes = matching_nodes(ET.tostring(root, encoding='unicode'), target_star_selector())
        self.assertEqual(len(nodes), 1)
        # An ancestor containing the entire inventory must never bind both stars.
        self.assertEqual(nodes[0].get('bounds'), next(n for n in target.iter()
            if n.get('resource-id', '').endswith('phrasebook_star_button')).get('bounds'))
        for node in target.iter():
            if node.get('resource-id') == 'android:id/text2':
                node.set('content-desc', 'Language French. Text: '+TARGET['output'])
        self.assertEqual(matching_nodes(ET.tostring(root, encoding='unicode'), target_star_selector()), [])

    def test_target_absence_does_not_select_remaining_protected_star(self):
        root, target, _ = row_inventory()
        next(n for n in root.iter() if target in list(n)).remove(target)
        self.assertEqual(matching_nodes(ET.tostring(root, encoding='unicode'), target_star_selector()), [])

    def test_initial_and_replay_contracts_differ(self):
        data = fragment()
        for tid in (2100, 2101):
            prefix = f'translate_{tid}_'
            self.assertEqual(data['checks'][prefix+'initial']['ui_check'], prefix+'home_ui')
            self.assertNotEqual(data['checks'][prefix+'initial']['ui_check'],
                                data['checks'][prefix+'checkpoint']['ui_check'])
            flow = data['flows'][data['scenarios'][tid-2100]['id']]
            self.assertEqual(flow['max_transitions'], 1)
            self.assertEqual(flow['before_check'], prefix+'checkpoint')
            self.assertEqual(flow['after_check'], prefix+'handoff')


if __name__ == '__main__':
    unittest.main()

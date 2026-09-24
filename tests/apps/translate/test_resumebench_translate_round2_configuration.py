"""Measured History row selection excludes the underlying editor and other row."""
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

from resumebench.agents.reference import matching_nodes
from resumebench.devices.appium import normalize_source
from resumebench.evaluation.checks import Checker
from resumebench.schemas.translate import PACKAGE, TARGET, PROTECTED
from scripts.translate.configuration import ui, history_conditions, history_row_selector, history_row_xpath, round2_fragment

FIXTURES = Path(__file__).parent/'fixtures'


class HistoryConfigurationTests(unittest.TestCase):
    def test_exact_history_row_selects_target_despite_underlying_same_phrase_editor(self):
        xml = normalize_source((FIXTURES/'translate-history-reopened.xml').read_text())
        selected = matching_nodes(xml, history_row_selector(TARGET))
        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0].get('class'), 'android.view.ViewGroup')
        self.assertEqual(selected[0].get('clickable'), 'true')
        self.assertEqual(len(matching_nodes(xml, history_row_selector(PROTECTED))), 1)
        # The public tree contains this phrase in both History and its editor.
        self.assertEqual(sum(n.get('text') == TARGET['input'] for n in ET.fromstring(xml).iter()), 2)

    def test_history_check_binds_activity_both_phrases_and_lang_descriptions(self):
        xml = normalize_source((FIXTURES/'translate-history-two.xml').read_text())
        checker = Checker({'version': 11, 'checks': {'two': ui(*history_conditions(True)),
                                                    'remaining': ui(*history_conditions(False))}})
        state = {'xml': xml, 'activity': [PACKAGE+'/'+PACKAGE+'.TranslateActivity']}
        self.assertEqual(checker.check('two', state)['status'], 'true')
        self.assertEqual(checker.check('remaining', state)['status'], 'false')
        tree = ET.fromstring(xml)
        next(n for n in tree.iter() if n.get('content-desc') == 'Language Spanish. Text: '+TARGET['output']).set('content-desc', 'Language French. Text: '+TARGET['output'])
        state['xml'] = ET.tostring(tree, encoding='unicode')
        self.assertEqual(checker.check('two', state)['status'], 'false')
        self.assertEqual(matching_nodes(state['xml'], history_row_selector(TARGET)), [])
        state['xml'] = xml
        state['activity'] = [PACKAGE+'/'+PACKAGE+'.inputs.PhrasebookActivity']
        self.assertEqual(checker.check('two', state)['status'], 'false')

    def test_xpath_locator_has_full_two_language_identity_and_no_coordinates(self):
        path = history_row_xpath(TARGET)
        self.assertIn("@resource-id='"+PACKAGE+":id/recycler_view'", path)
        self.assertIn('Language English. Text: '+TARGET['input'], path)
        self.assertIn('Language Spanish. Text: '+TARGET['output'], path)
        self.assertNotIn('bounds', path)
        self.assertNotIn('[1]', path)


class Round2MeasuredHandoffTests(unittest.TestCase):
    def test_history_handoff_ignores_same_phrase_in_underlying_editor(self):
        data = round2_fragment()
        checker = Checker({'version': 11, 'checks': data['checks']})
        state = {'xml': normalize_source((FIXTURES/'translate-history-after-swipe.xml').read_text()),
                 'activity': [PACKAGE+'/'+PACKAGE+'.TranslateActivity']}
        self.assertEqual(checker.check('translate_2109_remaining_history_ui', state)['status'], 'true')
        self.assertEqual(checker.check('translate_2109_two_history_ui', state)['status'], 'false')
        self.assertEqual(matching_nodes(state['xml'], history_row_selector(TARGET)), [])

    def test_protected_copy_handoff_requires_correct_phrase_language_and_copy_control(self):
        data = round2_fragment()
        checker = Checker({'version': 11, 'checks': data['checks']})
        state = {'xml': normalize_source((FIXTURES/'translate-fresh-protected-clipboard-ime-read.xml').read_text()),
                 'activity': [PACKAGE+'/'+PACKAGE+'.TranslateActivity']}
        self.assertEqual(checker.check('translate_2108_protected_detail_ui', state)['status'], 'true')
        self.assertEqual(checker.check('translate_2108_target_detail_ui', state)['status'], 'false')


if __name__ == '__main__':
    unittest.main()

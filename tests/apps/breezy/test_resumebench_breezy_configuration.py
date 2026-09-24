"""Measured UI guards reject wrong cities, dialogs and incomplete entry pages."""
from copy import deepcopy
from pathlib import Path
import json
import unittest
import xml.etree.ElementTree as ET

from resumebench.agents.reference import matching_nodes, validate_plan
from resumebench.devices.appium import normalize_source
from resumebench.evaluation.checks import Checker
from scripts.breezy.configuration import fragment, reference, paris_selector, PARIS_REGION, MAIN_ACTIVITY, SETTINGS_ACTIVITY, SEARCH_ACTIVITY

FIXTURES = Path(__file__).parent / 'fixtures'


def screen(name):
    return {'xml': normalize_source((FIXTURES / (name+'.xml')).read_text()),
            'activity': [SEARCH_ACTIVITY if name == 'paris-results' else
                         SETTINGS_ACTIVITY if name in ('units-celsius', 'unit-picker') else MAIN_ACTIVITY]}


class BreezyConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.checker = Checker({'version': 11, 'checks': fragment()['checks']})

    def test_paris_requires_exact_french_result_in_same_clickable_row(self):
        state = screen('paris-results')
        self.assertEqual(self.checker.check('breezy_2104_search_results_ui', state)['status'], 'true')
        self.assertEqual(len(matching_nodes(state['xml'], paris_selector())), 1)
        root = ET.fromstring(state['xml'])
        for node in root.iter('node'):
            if node.get('text') == PARIS_REGION:
                node.set('text', 'United States, Texas, Lamar')
        state['xml'] = ET.tostring(root, encoding='unicode')
        self.assertEqual(self.checker.check('breezy_2104_search_results_ui', state)['status'], 'false')
        self.assertEqual(matching_nodes(state['xml'], paris_selector()), [])

    def test_city_and_country_in_different_rows_are_not_entry(self):
        state = screen('paris-results')
        root = ET.fromstring(state['xml'])
        parents = {child: node for node in root.iter() for child in node}
        country = next(n for n in root.iter() if n.get('text') == PARIS_REGION)
        for node in parents[country]:
            if node.get('text') == 'Paris':
                node.set('text', 'Wrong City')
        state['xml'] = ET.tostring(root, encoding='unicode')
        self.assertEqual(self.checker.check('breezy_2104_search_results_ui', state)['status'], 'false')
        self.assertEqual(matching_nodes(state['xml'], paris_selector()), [])

    def test_locations_and_weather_are_different_surfaces(self):
        self.assertEqual(self.checker.check('breezy_2104_locations_ui', screen('locations'))['status'], 'true')
        self.assertEqual(self.checker.check('breezy_2104_home_ui', screen('locations'))['status'], 'false')
        self.assertEqual(self.checker.check('breezy_2104_home_ui', screen('london-weather'))['status'], 'true')
        self.assertEqual(self.checker.check('breezy_2104_locations_ui', screen('london-weather'))['status'], 'false')

    def test_celsius_entry_excludes_picker_and_regional_preference(self):
        self.assertEqual(self.checker.check('breezy_2105_celsius_ui', screen('units-celsius'))['status'], 'true')
        self.assertEqual(self.checker.check('breezy_2105_celsius_ui', screen('unit-picker'))['status'], 'false')
        self.assertEqual(self.checker.check('breezy_2105_temperature_picker_ui', screen('unit-picker'))['status'], 'true')
        state = screen('units-celsius')
        state['xml'] = state['xml'].replace('text="degrees Celsius"', 'text="Regional preference (degrees Celsius)"')
        self.assertEqual(self.checker.check('breezy_2105_celsius_ui', state)['status'], 'false')

    def test_correct_xml_in_wrong_foreground_activity_does_not_trigger(self):
        for name, check in [('units-celsius', 'breezy_2105_celsius_ui'),
                            ('london-weather', 'breezy_2104_home_ui'),
                            ('paris-results', 'breezy_2104_search_results_ui')]:
            state = screen(name)
            state['activity'] = ['org.breezyweather/.WrongActivity']
            self.assertEqual(self.checker.check(check, state)['status'], 'false')

    def test_references_use_public_actions_and_share_twenty_decision_ceiling(self):
        for task_id in (2104, 2105):
            for mode in ('no_takeover', 'takeover'):
                plan = reference(task_id, mode)
                validate_plan(plan)
                self.assertLessEqual(len(plan['steps']), 20)
                self.assertNotIn('snapshot', json.dumps(plan))
                self.assertNotIn('performEditorAction', json.dumps(plan))
                self.assertEqual(plan, json.loads((Path('scripts/breezy/reference')/f'{task_id}-{mode}.json').read_text()))


if __name__ == '__main__':
    unittest.main()

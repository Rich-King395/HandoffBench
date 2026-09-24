"""Measured round-two UI boundaries and public-only reference budgets."""
from copy import deepcopy
from pathlib import Path
import json
import unittest
import xml.etree.ElementTree as ET

from resumebench.agents.reference import validate_plan, matching_nodes
from resumebench.devices.appium import normalize_source
from resumebench.evaluation.checks import Checker
from scripts.breezy.configuration import fragment, reference, SETTINGS_ACTIVITY, MAIN_ACTIVITY, SEARCH_ACTIVITY

FIXTURES = Path(__file__).parent / 'fixtures'


def screen(name, activity=SETTINGS_ACTIVITY):
    return {'xml': normalize_source((FIXTURES / (name+'.xml')).read_text()), 'activity': [activity]}


class BreezyRound2ConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.checker = Checker({'version': 11, 'checks': fragment()['checks']})

    def verdict(self, suffix, state, tid=2113):
        return self.checker.check(f'breezy_{tid}_'+suffix, state)['status']

    def test_theme_picker_is_not_appearance_or_committed_dark(self):
        picker = screen('theme-picker')
        self.assertEqual(self.verdict('theme_picker_ui', picker), 'true')
        self.assertEqual(self.verdict('dark_ui', picker), 'false')
        self.assertEqual(self.verdict('light_ui', picker), 'false')

    def test_follow_system_light_is_not_explicit_app_light_or_dark(self):
        appearance = screen('appearance-system')
        self.assertEqual(self.verdict('appearance_ui', appearance), 'true')
        self.assertEqual(self.verdict('theme_picker_ui', appearance), 'false')
        self.assertEqual(self.verdict('light_ui', appearance), 'false')
        self.assertEqual(self.verdict('dark_ui', appearance), 'false')

    def test_measured_light_dark_and_london_handoff_are_distinct(self):
        light, dark = screen('appearance-light'), screen('appearance-dark')
        self.assertEqual(self.verdict('light_ui', light), 'true')
        self.assertEqual(self.verdict('dark_ui', light), 'false')
        self.assertEqual(self.verdict('dark_ui', dark), 'true')
        self.assertEqual(self.verdict('light_ui', dark), 'false')
        handoff = screen('theme-handoff', MAIN_ACTIVITY)
        self.assertEqual(self.verdict('fahrenheit_home_ui', handoff), 'true')
        self.assertEqual(self.verdict('dark_ui', handoff), 'false')

    def test_theme_value_must_belong_to_app_theme_row(self):
        state = screen('appearance-dark')
        tree = ET.fromstring(state['xml'])
        for node in tree.iter('node'):
            if node.get('text') == 'App dark mode':
                node.set('text', 'A different setting')
            elif node.get('text') == 'Location-based dark mode':
                node.set('text', 'App dark mode')
        state['xml'] = ET.tostring(tree, encoding='unicode')
        self.assertEqual(self.verdict('dark_ui', state), 'false')

    def test_duplicate_theme_rows_fail_unique_control_contract(self):
        state = screen('appearance-dark')
        tree = ET.fromstring(state['xml'])
        row = next(node for node in tree.iter('node') if node.get('clickable') == 'true'
                   and any(child.get('text') == 'App dark mode' for child in node))
        tree.append(deepcopy(row))
        state['xml'] = ET.tostring(tree, encoding='unicode')
        self.assertEqual(self.verdict('dark_ui', state), 'false')

    def test_public_theme_reference_done_guard_uses_same_row(self):
        plan = reference(2113, 'no_takeover')
        guards = plan['steps'][-1]['guards']
        dark, light = screen('appearance-dark'), screen('appearance-light')
        self.assertTrue(all(len(matching_nodes(dark['xml'], guard['selector'])) == guard['count'] for guard in guards))
        self.assertFalse(all(len(matching_nodes(light['xml'], guard['selector'])) == guard['count'] for guard in guards))

    def test_wrong_activity_or_foreign_package_cannot_trigger_theme(self):
        state = screen('theme-picker', MAIN_ACTIVITY)
        self.assertEqual(self.verdict('theme_picker_ui', state), 'false')
        state = screen('theme-picker')
        state['xml'] = state['xml'].replace('org.breezyweather', 'other.application')
        self.assertEqual(self.verdict('theme_picker_ui', state), 'false')

    def test_unnamed_location_settings_is_not_a_paris_entry(self):
        state = screen('location-edit', MAIN_ACTIVITY)
        self.assertEqual(self.verdict('location_edit_ui', state, 2112), 'true')
        self.assertEqual(self.verdict('paris_home_ui', state, 2112), 'false')
        self.assertEqual(self.verdict('home_ui', state, 2112), 'false')

    def test_two_city_list_and_london_handoff_do_not_trigger_paris_entry(self):
        cities = screen('two-cities', MAIN_ACTIVITY)
        self.assertEqual(self.verdict('two_cities_ui', cities, 2112), 'true')
        self.assertEqual(self.verdict('paris_home_ui', cities, 2112), 'false')
        london = screen('city-handoff', MAIN_ACTIVITY)
        self.assertEqual(self.verdict('fahrenheit_home_ui', london, 2112), 'true')
        self.assertEqual(self.verdict('paris_home_ui', london, 2112), 'false')
        cities['xml'] = cities['xml'].replace('text=\"Paris\"', 'text=\"Lyon\"')
        self.assertEqual(self.verdict('two_cities_ui', cities, 2112), 'false')

    def test_delete_confirmation_requires_exact_paris_body(self):
        step = next(step for step in reference(2112, 'no_takeover')['steps']
                    if step['name'] == 'confirm_delete_paris')
        state = screen('paris-delete-confirm', MAIN_ACTIVITY)
        self.assertTrue(all(len(matching_nodes(state['xml'], guard['selector'])) == guard['count']
                            for guard in step['guards']))
        state['xml'] = state['xml'].replace('Paris', 'London')
        self.assertFalse(all(len(matching_nodes(state['xml'], guard['selector'])) == guard['count']
                             for guard in step['guards']))

    def test_save_city_dialog_bound_to_search_activity(self):
        state = screen('save-city-dialog', SEARCH_ACTIVITY)
        self.assertEqual(self.verdict('save_city_ui', state, 2112), 'true')
        state['activity'] = [MAIN_ACTIVITY]
        self.assertEqual(self.verdict('save_city_ui', state, 2112), 'false')

    def test_new_references_are_public_and_within_shared_twenty_including_done(self):
        for task_id in (2112, 2113):
            for mode in ('no_takeover', 'takeover'):
                plan = reference(task_id, mode)
                validate_plan(plan)
                self.assertLessEqual(len(plan['steps']), 20)
                self.assertEqual(plan['steps'][-1]['action'], {'action': 'done'})
                self.assertNotIn('snapshot', json.dumps(plan))
                self.assertNotIn('breezyweather.db', json.dumps(plan))
                self.assertNotIn('performEditorAction', json.dumps(plan))
                self.assertEqual(plan, json.loads((Path('scripts/breezy/reference')/f'{task_id}-{mode}.json').read_text()))


if __name__ == '__main__':
    unittest.main()

"""Recorded Maps Explore hints remain distinct from places, routes and popups."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from resumebench.agents.reference import matching_nodes, validate_plan
from resumebench.core.instances import get_instance
from resumebench.environments.catalog_verification import ui_ready
from resumebench.evaluation.apps import maps_preferences as maps
from resumebench.evaluation.checks import Checker
from scripts.maps import instance_config
from tests.apps.maps.test_resumebench_maps_instances import documents
from tests.apps.maps.test_resumebench_maps_preferences import FakeDevice, mutated, recorded
from tests.paths import PROJECT_ROOT, TESTS_ROOT

HOME_RULES = ('maps_home', 'maps_2011_home_ui', 'maps_2046_home')


def other_recorded(directory, name):
    folder = TESTS_ROOT / 'fixtures' / directory
    state = json.loads((folder / (name + '.json')).read_text())
    state['xml'] = (folder / (name + '.xml')).read_text()
    return state


def with_hint(hint):
    def change(tree):
        next(n for n in tree.iter('node')
             if n.get('resource-id') == maps.PREFIX + 'search_omnibox_text_box').set('content-desc', hint)
    return mutated('home_dynamic_hint', change)


class MapsHomeHintTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.documents = documents()
        cls.checker = Checker(cls.documents['checks'])

    def test_recorded_default_and_dynamic_home_pass_private_catalog_and_public_checks(self):
        for name in ('home', 'home_compass', 'home_dynamic_hint'):
            state = recorded(name)
            with self.subTest(fixture=name):
                self.assertEqual(maps.classify_maps_page(state), {'page': 'home', 'distance_units': None})
                self.assertTrue(ui_ready(state, 'maps'))
                for rule in HOME_RULES:
                    self.assertEqual(self.checker.check(rule, state)['status'], 'true', rule)

    def test_dynamic_home_preferences_read_returns_home_without_changing_units(self):
        states = [recorded(n) for n in ('home_dynamic_hint', 'profile', 'settings_miles',
                  'units_miles', 'settings_miles', 'home_dynamic_hint')]
        device = FakeDevice(states)
        with tempfile.TemporaryDirectory() as directory:
            report = maps.read_maps_preferences(device, Path(directory) / 'read')
        self.assertEqual(report['status'], 'ok', report)
        self.assertEqual(report['distance_units'], 'miles')
        self.assertEqual(report['original_page'], report['restored_page'])
        self.assertEqual([action['op'] for action in device.actions], ['click', 'click', 'click', 'back', 'back'])

    def test_nonhome_recordings_remain_rejected_by_private_and_public_home_checks(self):
        for directory, name in [('maps_157_preparation', 'search'), ('maps_157_preparation', 'entry'),
                                ('maps_157_preparation', 'route'), ('maps_2007_preparation', 'overflow')]:
            state = other_recorded(directory, name)
            with self.subTest(directory=directory, fixture=name):
                with self.assertRaises(maps.MapsPreferencesError):
                    maps.classify_maps_page(state)
                for rule in HOME_RULES:
                    self.assertNotEqual(self.checker.check(rule, state)['status'], 'true', rule)

    def test_unknown_empty_and_partial_match_labels_are_not_home(self):
        for hint in ('', 'Private place', 'Search here now', 'Try gas stations, ATMs nearby',
                     ' Try gas stations, ATMs', 'Try gas stations, ATMs\n'):
            state = with_hint(hint)
            with self.subTest(hint=hint):
                with self.assertRaises(maps.MapsPreferencesError):
                    maps.classify_maps_page(state)
                for rule in HOME_RULES:
                    self.assertNotEqual(self.checker.check(rule, state)['status'], 'true', rule)

    def test_dynamic_hint_does_not_replace_required_home_structure(self):
        for change in ('search_missing', 'search_duplicate', 'explore_unselected', 'profile_signed_in',
                       'location_missing', 'foreign_node', 'second_window'):
            def alter(tree):
                def one(suffix):
                    return next(n for n in tree.iter('node') if n.get('resource-id') == maps.PREFIX + suffix)
                if change == 'search_missing': one('search_omnibox_text_box').set('resource-id', maps.PREFIX + 'other')
                if change == 'search_duplicate': tree[0].append(deepcopy(one('search_omnibox_text_box')))
                if change == 'explore_unselected': one('explore_tab_strip_button').set('selected', 'false')
                if change == 'profile_signed_in': one('selected_account_disc').set('content-desc', 'Account')
                if change == 'location_missing': one('mylocation_button').set('resource-id', maps.PREFIX + 'other')
                if change == 'foreign_node': ET.SubElement(tree[0], 'node', {'package': 'other.app'})
                if change == 'second_window': tree.append(deepcopy(tree[0]))
            with self.subTest(change=change), self.assertRaises(maps.MapsPreferencesError):
                maps.classify_maps_page(mutated('home_dynamic_hint', alter))
        state = recorded('home_dynamic_hint'); state['activity'] = ['other.app/.Main']
        with self.assertRaises(maps.MapsPreferencesError):
            maps.classify_maps_page(state)

    def test_dynamic_hint_with_route_or_popup_overlay_is_still_rejected(self):
        additions = [{'resource-id': maps.PREFIX + suffix} for suffix in ('directions_mode_tabs', 'edit_waypoints_list')]
        additions += [{'class': 'android.app.Dialog'}, {'class': 'android.widget.PopupWindow'},
                      {'resource-id': 'android:id/button1'}]
        for attrs in additions:
            def alter(tree):
                ET.SubElement(tree[0], 'node', {'package': maps.PACKAGE, **attrs})
            with self.subTest(overlay=attrs), self.assertRaises(maps.MapsPreferencesError):
                maps.classify_maps_page(mutated('home_dynamic_hint', alter))

    def test_public_hints_use_fullmatch_with_other_home_guards_preserved(self):
        for rule in HOME_RULES:
            conditions = self.documents['checks']['checks'][rule]['conditions']
            search = next(c for c in conditions if c['name'] == 'empty_search_field')
            self.assertEqual(search, {'name': 'empty_search_field',
                'equals': {'resource-id': maps.PREFIX + 'search_omnibox_text_box'},
                'regex': {'content-desc': '(?:Search here|Try gas stations, ATMs)'}, 'exactly': 1})
            self.assertTrue({'signed_out_profile', 'explore_tab', 'no_place_photo', 'no_expanded_place',
                             'no_route_destination', 'no_route_modes'} <= {c['name'] for c in conditions})

    def test_generator_preserves_formal_active_rules_and_both_saved_reference_plans(self):
        row = get_instance(2046)
        fragment = instance_config.build(self.documents, [row])
        for name, rule in fragment['checks'].items():
            self.assertEqual(rule, self.documents['checks']['checks'][name], name)
        for mode in ('no_takeover', 'takeover'):
            plan = instance_config.reference_plan(row, mode)
            validate_plan(plan)
            path = PROJECT_ROOT / f'scripts/maps/reference/2046-{mode}.json'
            self.assertEqual(plan, json.loads(path.read_text()))
            selector = plan['steps'][0]['selector']
            for name in ('home', 'home_dynamic_hint'):
                self.assertEqual(len(matching_nodes(recorded(name)['xml'], selector)), 1)
            for hint in ('Private place', 'Search here now', 'Try gas stations, ATMs nearby', ''):
                self.assertEqual(matching_nodes(with_hint(hint)['xml'], selector), [])


if __name__ == '__main__':
    unittest.main()

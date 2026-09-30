"""Route-instance guards use real task IDs; synthetic variants are not calibration."""
from copy import deepcopy
import json
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import yaml
from resumebench.agents.reference import ReferenceAgent, matching_nodes, validate_plan
from resumebench.core.instances import get_instance
from resumebench.evaluation.checks import Checker
from scripts.maps import prepare_maps_157 as prep, instance_config
from tests.apps.maps.test_resumebench_maps_preparation import recorded, FakeMapsDevice
from tests.paths import PROJECT_ROOT


def documents():
    result = {}
    for key in ('tasks', 'scenarios', 'flows', 'locators', 'checks', 'recipes'):
        path = PROJECT_ROOT / 'resumebench/configs' / (key + ('.json' if key == 'tasks' else '.yaml'))
        result[key] = json.loads(path.read_text()) if key == 'tasks' else yaml.safe_load(path.read_text())
    return result


def synthetic_state(name, row):
    """Change only place roles in the old recorded frame for isolated guard tests."""
    params = row['parameters']; state = recorded(name)
    if name == 'search':
        tree = ET.Element('hierarchy')
        root = ET.SubElement(tree, 'node', {'package': prep.PACKAGE, 'class': 'android.widget.FrameLayout'})
        ET.SubElement(root, 'node', {'package': prep.PACKAGE, 'class': 'android.widget.EditText',
                      'resource-id': prep.PREFIX+'search_omnibox_edit_text', 'text': params['search_query']})
        ET.SubElement(root, 'node', {'package': prep.PACKAGE, 'resource-id': prep.PREFIX+'search_omnibox_menu_button',
                      'content-desc': 'Navigate up', 'clickable': 'true'})
        suggestion = ET.SubElement(root, 'node', {'package': prep.PACKAGE, 'class': 'android.widget.LinearLayout',
                                   'clickable': 'true', 'enabled': 'true'})
        for value in (params['place_name'], params['suggestion_address']):
            ET.SubElement(suggestion, 'node', {'package': prep.PACKAGE, 'class': 'android.widget.TextView', 'text': value})
        state['xml'] = ET.tostring(tree, encoding='unicode')
        state['fixture_scope'] = 'synthetic_search_not_live_calibration'
        return state
    tree = ET.fromstring(state['xml'])
    mapping = {'Golden Gate Bridge': params['place_name'], prep.ADDRESS: params['suggestion_address'],
               'Bridge': params['category'], 'Directions to Golden Gate Bridge, Golden Gate Brg': params['directions_description'],
               'Address: Golden Gate Brg, San Francisco, CA, United States': params['address_description'],
               'Website: goldengate.org': params.get('website_description') or 'unrelated website',
               'Golden Gate Bridge, Golden Gate Bridge, San Francisco, CA': params['entry_omnibox_descriptions'][0],
               'Golden Gate Bridge, Golden Gate Brg, San Francisco, CA, United States': params['entry_omnibox_descriptions'][0],
               'Destination, Golden Gate Bridge': 'Destination, '+params['place_name']}
    for node in tree.iter('node'):
        for key, value in list(node.attrib.items()):
            if value in mapping:
                node.set(key, mapping[value])
        if node.get('resource-id') == prep.PREFIX+'search_omnibox_edit_text' and name == 'search':
            node.set('text', params['search_query'])
    state['xml'] = ET.tostring(tree, encoding='unicode')
    state['fixture_scope'] = 'synthetic_parameter_substitution_not_live_calibration'
    return state


class MapsInstanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = documents()
        # Keep the contrasting gallery layout as an offline historical renderer input.
        historical = json.loads((PROJECT_ROOT / 'tests/fixtures/retired-parameter-rendering.json').read_text())
        assert get_instance(2047) is None
        cls.records = {2046: get_instance(2046), 2047: historical['2047']}

    def checker(self, row):
        fragment = instance_config.build(self.base, [row])
        return Checker({'version': self.base['checks']['version'], 'checks': fragment['checks']}), fragment['tasks'][0]

    def test_builder_preserves_all_legacy_documents_and_namespaces_every_dependency(self):
        before = deepcopy(self.base)
        for tid, row in self.records.items():
            with self.subTest(task=tid):
                fragment = instance_config.build(self.base, [row])
                for section in ('checks', 'locators', 'flows'):
                    self.assertTrue(fragment[section])
                    self.assertTrue(all(key.startswith(f'maps_{tid}_') for key in fragment[section]))
                self.assertEqual(fragment['tasks'][0]['id'], tid)
                self.assertEqual(fragment['tasks'][0]['environment'], prep.ENVIRONMENT)
                self.assertEqual(fragment['recipes'][0]['task_id'], tid)
                for flow in fragment['flows'].values():
                    for state in flow['states'].values():
                        self.assertIn(state['check'], fragment['checks'])
                        if 'action' in state:
                            self.assertIn(state['action']['target'], fragment['locators'])
                self.assertNotIn('Golden Gate Bridge', json.dumps(fragment))
                self.assertNotIn('goldengate.org', json.dumps(fragment))
        self.assertEqual(self.base, before)

    def test_explicit_identity_mismatch_or_different_environment_fails(self):
        for tid, row in self.records.items():
            checker, task = self.checker(row)
            contract = instance_config.preparation_contract(row)
            prep.validate_task(task, contract)
            for key, value in [('id', 157), ('rule_key', 'maps_route'), ('app', 'other.app')]:
                bad = deepcopy(task); bad[key] = value
                with self.subTest(task=tid, key=key), self.assertRaises(prep.MapsPreparationError):
                    prep.validate_task(bad, contract)
            bad = deepcopy(row); bad['parameters']['environment']['location']['latitude'] = 0
            with self.assertRaises(ValueError):
                instance_config.preparation_contract(bad)

    def test_only_declared_destination_passes_and_home_is_not_goal(self):
        for tid, row in self.records.items():
            checker, _ = self.checker(row)
            good = synthetic_state('route', row)
            self.assertEqual(checker.check(f'maps_{tid}_route', good)['status'], 'true')
            self.assertNotEqual(checker.check(f'maps_{tid}_route', recorded('route'))['status'], 'true')
            self.assertNotEqual(checker.check(f'maps_{tid}_route', recorded('baseline'))['status'], 'true')
            wrong = deepcopy(good); tree = ET.fromstring(wrong['xml'])
            for node in tree.iter('node'):
                if node.get('content-desc') == 'Start location, Your location':
                    node.set('text', 'Other origin'); node.set('content-desc', 'Start location, Other origin')
            wrong['xml'] = ET.tostring(tree, encoding='unicode')
            self.assertEqual(checker.check(f'maps_{tid}_route', wrong)['status'], 'false')

    def test_namespaced_helper_uses_query_and_exact_address_and_preserves_default_contract(self):
        original = deepcopy(prep.LEGACY_CONTRACT)
        for tid, row in self.records.items():
            checker, task = self.checker(row)
            states = [synthetic_state(name, row) for name in ('baseline', 'baseline', 'baseline', 'search', 'search', 'entry')]
            with tempfile.TemporaryDirectory() as directory:
                report = {}; device = FakeMapsDevice(states)
                worker = prep.MapsPreparer(device, checker, directory, report,
                                          contract=instance_config.preparation_contract(row))
                worker.run('entry', task)
                self.assertEqual(device.actions[-2]['text'], row['parameters']['search_query'])
                self.assertEqual(report['final_check'], f'maps_{tid}_entry')
                self.assertEqual(device.preflight.call_args.args[0]['id'], tid)
                self.assertIn(row['parameters']['suggestion_address'], device.actions[-1]['target']['value'])
                self.assertNotIn('coords', json.dumps(device.actions))
        self.assertEqual(prep.LEGACY_CONTRACT, original)
        self.assertEqual(prep.NAME, 'Golden Gate Bridge')

    def test_wrong_query_or_address_does_not_match_new_helper(self):
        row = self.records[2046]; contract = instance_config.preparation_contract(row)
        self.assertFalse(prep.known_search(prep.guarded_tree(recorded('search')), contract))
        self.assertFalse(prep.exact_suggestion(prep.guarded_tree(recorded('search')), contract))
        state = synthetic_state('search', row); tree = prep.guarded_tree(state)
        self.assertTrue(prep.known_search(tree, contract)); self.assertTrue(prep.exact_suggestion(tree, contract))
        for node in tree.iter('node'):
            if node.get('text') == row['parameters']['suggestion_address']:
                node.set('text', 'Another city')
        self.assertFalse(prep.exact_suggestion(tree, contract))

    def test_transit_twin_is_excluded_but_duplicate_places_refuse(self):
        row = self.records[2046]; contract = instance_config.preparation_contract(row)
        tree = prep.guarded_tree(synthetic_state('search', row))
        original = next(node for node in tree.iter('node') if node.get('class') == 'android.widget.LinearLayout'
                        and node.get('clickable') == 'true' and any(child.get('text') == row['parameters']['suggestion_address']
                                                                   for child in node.iter('node')))
        transit = deepcopy(original)
        ET.SubElement(transit, 'node', {'package': prep.PACKAGE, 'content-desc': 'Transit station'})
        tree[0].append(transit)
        self.assertTrue(prep.exact_suggestion(tree, contract))
        plan = instance_config.reference_plan(row, 'no_takeover')
        nodes = matching_nodes(ET.tostring(tree, encoding='unicode'), plan['steps'][2]['selector'])
        self.assertEqual(len(nodes), 1)
        tree[0].append(deepcopy(original))
        with self.assertRaisesRegex(prep.MapsPreparationError, 'ambiguous'):
            prep.exact_suggestion(tree, contract)

    def test_unknown_or_foreign_ui_does_not_trigger_automatic_back(self):
        row = self.records[2047]; checker, task = self.checker(row)
        for state in (recorded('entry'), recorded('route')):
            with tempfile.TemporaryDirectory() as directory:
                device = FakeMapsDevice([state]); report = {}
                worker = prep.MapsPreparer(device, checker, directory, report,
                                          contract=instance_config.preparation_contract(row))
                with self.assertRaises(prep.MapsPreparationError):
                    worker.run('baseline', task)
                self.assertEqual(device.actions, [{'op': 'activate_app', 'package': prep.PACKAGE}])

    def test_reference_is_public_ui_bounded_and_identity_specific(self):
        for tid, row in self.records.items():
            for mode in ('no_takeover', 'takeover'):
                plan = instance_config.reference_plan(row, mode)
                validate_plan(plan)
                self.assertEqual(plan['task_id'], tid)
                self.assertLessEqual(len(plan['steps']), 20)
                self.assertEqual(plan['steps'][1]['action']['input_text'], row['parameters']['search_query'])
                self.assertEqual(plan['steps'][-1]['action'], {'action': 'done'})
                if mode == 'takeover':
                    self.assertEqual(plan['scenario_id'], row['scenario_id'])
                    first_guard = plan['steps'][3]['guards'][0]['selector']['equals']
                    if row['parameters'].get('photo_handoff') == 'immersive_viewer':
                        self.assertEqual(first_guard['content-desc'], f'Save {row["parameters"]["place_name"]} to lists')
                    else:
                        self.assertEqual(first_guard['text'], row['parameters']['place_name'])
                self.assertNotIn('Golden Gate Bridge', json.dumps(plan))

    def test_website_optional_does_not_relax_place_identity(self):
        row = deepcopy(self.records[2046]); row['parameters']['website_description'] = None
        fragment = instance_config.build(self.base, [row])
        conditions = fragment['checks']['maps_2046_expanded']['conditions']
        names = {condition['name'] for condition in conditions}
        self.assertNotIn('target_website', names)
        self.assertTrue({'exact_target_title', 'place_category', 'target_address', 'expanded_navigation'} <= names)
        self.assertIn('target_website', {c['name'] for c in self.base['checks']['checks']['maps_expanded']['conditions']})

    def measured(self, name):
        root = Path(__file__).parent / 'fixtures/route-instances'
        state = json.loads((root/(name+'.json')).read_text())
        state['xml'] = (root/(name+'.xml')).read_text()
        return state

    def test_measured_frames_have_explicit_provenance_and_unmodified_xml(self):
        root = Path(__file__).parent / 'fixtures/route-instances'
        manifest = json.loads((root/'manifest.json').read_text())
        self.assertEqual(manifest['fixture_scope'], 'recorded_device_public_xml')
        for name, source in manifest['fixtures'].items():
            self.assertEqual(hashlib.sha256((root/(name+'.xml')).read_bytes()).hexdigest(), source['xml_sha256'])

    def test_measured_place_entries_details_and_routes_pass_only_their_own_instance(self):
        for tid, label in ((2046, 'ferry'), (2047, 'palace')):
            row = self.records[tid]; checker, _ = self.checker(row)
            for suffix, kind in (('entry', 'entry'), ('expanded', 'expanded'), ('back1', 'expanded'), ('route', 'route')):
                with self.subTest(task=tid, page=suffix):
                    state = self.measured(label+'-'+suffix)
                    self.assertEqual(checker.check(f'maps_{tid}_{kind}', state)['status'], 'true')
                    wrong = self.measured(('palace' if tid == 2046 else 'ferry')+'-'+suffix)
                    self.assertNotEqual(checker.check(f'maps_{tid}_{kind}', wrong)['status'], 'true')

    def test_measured_photo_handoffs_distinguish_gallery_from_immersive_viewer(self):
        ferry, _ = self.checker(self.records[2046]); palace, _ = self.checker(self.records[2047])
        self.assertEqual(ferry.check('maps_2046_photo_viewer', self.measured('ferry-gallery'))['status'], 'true')
        self.assertNotEqual(ferry.check('maps_2046_photo_viewer', self.measured('palace-photos'))['status'], 'true')
        self.assertNotEqual(ferry.check('maps_2046_gallery', self.measured('ferry-gallery'))['status'], 'true')
        self.assertNotEqual(palace.check('maps_2047_gallery', self.measured('palace-photos'))['status'], 'true')
        for name in ('palace-gallery', 'palace-gallery-scrolled'):
            self.assertEqual(palace.check('maps_2047_gallery', self.measured(name))['status'], 'true')
        state = self.measured('ferry-gallery');tree = ET.fromstring(state['xml'])
        for node in tree.iter('node'):
            if node.get('class') == 'android.widget.TextView' and node.get('text') == 'Ferry Building':
                node.set('text', 'Another photo author')
        state['xml'] = ET.tostring(tree, encoding='unicode')
        self.assertEqual(ferry.check('maps_2046_photo_viewer', state)['status'], 'true')

    def test_reference_search_photo_return_directions_and_done_match_actual_public_frames(self):
        for tid, label in ((2046, 'ferry'), (2047, 'palace')):
            plan = instance_config.reference_plan(self.records[tid], 'takeover')
            fixtures = {2: label+'-search', 3: label+('-gallery' if tid == 2046 else '-gallery-scrolled'),
                        4: label+'-back1', 5: label+'-route'}
            for index, fixture_name in fixtures.items():
                step = deepcopy(plan['steps'][index]);steps=[step]
                if step['action']['action'] != 'done':
                    steps += [{'name': 'end', 'action': {'action': 'done'}}]
                agent = ReferenceAgent({'version': 1, 'task_id': tid, 'mode': 'no_takeover', 'steps': steps})
                with self.subTest(task=tid, step=step['name']):
                    action = agent.decide(self.measured(fixture_name), '', [])
                    self.assertEqual(action['action'], step['action']['action'])


if __name__ == '__main__':
    unittest.main()

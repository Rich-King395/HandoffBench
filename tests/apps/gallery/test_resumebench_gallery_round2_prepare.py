"""Check actual Gallery favorite/rename entry pages and targeted corruptions."""

from tests.paths import PROJECT_ROOT, TESTS_ROOT
from copy import deepcopy
import json
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

from resumebench.evaluation.checks import Checker
from resumebench.agents.reference import ReferenceAgent
from scripts.gallery.prepare import favorites_album_rule, rename_dialog_rule, fixture_task
from scripts.gallery.fixtures import file_rule
from tests.apps.gallery.test_resumebench_gallery_round2 import evidence

FIXTURES = TESTS_ROOT / 'fixtures/gallery/round2'
P = 'org.fossify.gallery:id/'


def page(name):
    return json.loads((FIXTURES / (name + '.json')).read_text())


class GalleryRound2PreparationTests(unittest.TestCase):
    def setUp(self):
        self.checker = Checker({'version': 7, 'checks': {
            'favorite_entry': favorites_album_rule({'target_a.png': 1, 'target_b.png': 0, 'keep.png': 0}),
            'rename_entry': rename_dialog_rule('travel'),
            'baseline': file_rule(2022),
            'checkpoint': file_rule(2022, checkpoint=True),
        }})

    def test_actual_entry_pages_and_registered_initial_rule_remain_distinct(self):
        self.assertEqual(self.checker.check('favorite_entry', page('favorite-a-entry'))['status'], 'true')
        self.assertEqual(self.checker.check('rename_entry', page('rename-original'))['status'], 'true')
        self.assertEqual(fixture_task(2022)['preparation']['initial_check'], 'gallery_2022_initial')
        checkpoint = {'gallery': evidence(2022, checkpoint=True)}
        self.assertEqual(self.checker.check('checkpoint', checkpoint)['status'], 'true')
        self.assertEqual(self.checker.check('baseline', checkpoint)['status'], 'false')
        self.assertEqual(self.checker.check('checkpoint', {'gallery': evidence(2022)})['status'], 'false')

    def test_star_on_wrong_image_is_rejected_despite_same_total_star_count(self):
        state = page('favorite-a-entry')
        root = ET.fromstring(state['xml'])
        nodes = [n for n in root.iter('node') if n.get('resource-id') == P + 'medium_name']
        for node in nodes:
            if node.get('text') == 'target_a.png':
                node.set('text', 'target_b.png')
            elif node.get('text') == 'target_b.png':
                node.set('text', 'target_a.png')
        state['xml'] = ET.tostring(root, encoding='unicode')
        self.assertEqual(self.checker.check('favorite_entry', state)['status'], 'false')

    def test_rename_requires_exact_old_name_extension_and_live_confirmation(self):
        original = page('rename-original')
        for resource, attr, value in (('rename_item_name', 'text', 'trip'),
                                      ('rename_item_extension', 'text', 'jpg'),
                                      ('android:id/button1', 'enabled', 'false')):
            state = deepcopy(original)
            root = ET.fromstring(state['xml'])
            rid = resource if ':id/' in resource else P + resource
            next(n for n in root.iter('node') if n.get('resource-id') == rid).set(attr, value)
            state['xml'] = ET.tostring(root, encoding='unicode')
            with self.subTest(resource=resource):
                self.assertEqual(self.checker.check('rename_entry', state)['status'], 'false')

    def test_entry_rejects_different_album_or_extra_item(self):
        original = page('favorite-a-entry')
        for kind in ('album', 'extra'):
            state = deepcopy(original)
            root = ET.fromstring(state['xml'])
            if kind == 'album':
                next(n for n in root.iter('node') if n.get('resource-id') == P + 'top_toolbar_search').set('text', 'Search in Personal')
            else:
                row = next(n for n in root.iter('node') if n.get('resource-id') == P + 'media_item_holder')
                root.append(deepcopy(row))
            state['xml'] = ET.tostring(root, encoding='unicode')
            self.assertEqual(self.checker.check('favorite_entry', state)['status'], 'false')

    def reference_step(self, name):
        path = PROJECT_ROOT / 'scripts/gallery/reference/2023-no_takeover.json'
        plan = json.loads(path.read_text())
        self.assertIs(plan['include_system_windows'], True)
        step = next(s for s in plan['steps'] if s['name'] == name)
        plan['steps'] = [step, {'name': 'finish', 'action': {'action': 'done'}}]
        return ReferenceAgent(plan)

    def test_calibrated_select_all_uses_public_window_and_omitted_menu_fails_closed(self):
        agent = self.reference_step('select_all_basename')
        action = agent.decide(page('select-all-menu'), '', [])
        self.assertEqual(action['action'], 'tap')
        self.assertEqual(len(action['coords']), 2)
        with self.assertRaisesRegex(ValueError, 'unique'):
            self.reference_step('select_all_basename').decide(page('single-window-menu-omitted'), '', [])

    def test_replacement_keeps_selection_and_requires_confirmed_cut_menu(self):
        action = self.reference_step('replace_selected_basename').decide(page('cut-menu'), '', [])
        self.assertEqual(action, {'action': 'text', 'input_text': 'trip'})
        with self.assertRaisesRegex(ValueError, 'guard failed'):
            self.reference_step('replace_selected_basename').decide(page('select-all-menu'), '', [])


if __name__ == '__main__':
    unittest.main()

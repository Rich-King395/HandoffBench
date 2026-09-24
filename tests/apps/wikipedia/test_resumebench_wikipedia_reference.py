"""Recorded UI selector regressions, not claims of successful live replay."""
import json
import unittest
import xml.etree.ElementTree as ET

from resumebench.agents.reference import ReferenceAgent, matching_nodes, validate_plan
from tests.paths import PROJECT_ROOT, TESTS_ROOT


FIXTURES = TESTS_ROOT / 'fixtures/wikipedia'


def plan(task, mode):
    return json.loads((PROJECT_ROOT / 'scripts/wikipedia/reference' / f'{task}-{mode}.json').read_text())


def xml(name):
    return (FIXTURES / name).read_text()


def decide_step(step, text):
    # Each recorded transition is checked separately. Live timing, mutation and
    # takeover injection remain the root-run reference acceptance responsibility.
    agent = ReferenceAgent({'version': 1, 'task_id': 2026, 'mode': 'no_takeover',
                            'steps': [step] if step['action']['action'] == 'done' else [step, {'name': 'end', 'action': {'action': 'done'}}]})
    return agent.decide({'xml': text, 'width': 1080, 'height': 2400}, '', [])


class WikipediaReferenceTests(unittest.TestCase):
    def test_four_plans_fit_shared_budget_and_keep_engineering_identity(self):
        counts = {(2026, 'no_takeover'): 8, (2026, 'takeover'): 9, (2027, 'no_takeover'): 6, (2027, 'takeover'): 3}
        for (task, mode), count in counts.items():
            with self.subTest(task=task, mode=mode):
                value = plan(task, mode)
                validate_plan(value)
                self.assertEqual(len(value['steps']), count)
                self.assertEqual(value['steps'][-1]['action']['action'], 'done')

    def test_2026_normal_selectors_resolve_against_actual_calibration(self):
        files = ['home.xml', 'search-tab.xml', 'search-editor.xml', 'bridge-search-results.xml',
                 'bridge-article.xml', 'collections-before-copy.xml', 'collections-expanded.xml', 'bridge-after-save.xml']
        for step, filename in zip(plan(2026, 'no_takeover')['steps'], files):
            with self.subTest(step=step['name']):
                self.assertEqual(decide_step(step, xml(filename))['action'], step['action']['action'])

    def test_2026_takeover_back_is_bound_to_related_full_article(self):
        step = next(s for s in plan(2026, 'takeover')['steps'] if s['name'] == 'return_to_original_article')
        self.assertEqual(decide_step(step, xml('san-francisco-article.xml'))['action'], 'back')
        with self.assertRaises(ValueError):
            decide_step(step, xml('san-francisco-preview.xml'))

    def test_2027_copy_and_remove_select_the_checkable_row(self):
        value = plan(2027, 'no_takeover')
        files = ['bridge-article.xml', 'collections-before-copy.xml', 'bridge-after-copy.xml',
                 'collections-both-lists.xml', 'bridge-after-move.xml']
        for step, filename in zip(value['steps'][1:], files):
            with self.subTest(step=step['name']):
                decide_step(step, xml(filename))
        removal = value['steps'][-2]
        nodes = matching_nodes(xml('collections-both-lists.xml'), removal['selector'])
        self.assertEqual(len(nodes), 1)
        self.assertEqual(nodes[0].get('class'), 'android.view.View')
        self.assertEqual(nodes[0].get('checked'), 'true')
        self.assertTrue(any(n.get('class') == 'android.widget.CheckBox' and n.get('checked') == 'false' for n in nodes[0].iter()))

    def test_already_removed_source_is_not_toggled_back_on(self):
        removal = plan(2027, 'takeover')['steps'][1]
        with self.assertRaises(ValueError):
            decide_step(removal, xml('collections-after-move.xml'))

    def test_unchecked_destination_guard_prevents_undoing_existing_copy(self):
        addition = plan(2027, 'no_takeover')['steps'][2]
        with self.assertRaises(ValueError):
            decide_step(addition, xml('collections-both-lists.xml'))

    def test_child_checkbox_cannot_overrule_unselected_parent_row(self):
        removal = plan(2027, 'takeover')['steps'][1]
        tree = ET.fromstring(xml('collections-both-lists.xml'))
        for node in tree.iter('node'):
            if node.get('class') == 'android.view.View' and node.get('checkable') == 'true':
                if any(child.get('text') == 'ResumeBench 2027 Inbox' for child in node.iter('node')):
                    node.set('checked', 'false')
                    for child in node.iter('node'):
                        if child.get('class') == 'android.widget.CheckBox':
                            child.set('checked', 'true')
        with self.assertRaises(ValueError):
            decide_step(removal, ET.tostring(tree, encoding='unicode'))


if __name__ == '__main__':
    unittest.main()

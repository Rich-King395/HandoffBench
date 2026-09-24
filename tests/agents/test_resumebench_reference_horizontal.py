"""Horizontal row actions use full current public geometry, never fixed pixels."""
from copy import deepcopy
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

from resumebench.agents.reference import ReferenceAgent, matching_nodes, validate_plan

PACKAGE = 'com.google.android.apps.translate'


class HorizontalReferenceTests(unittest.TestCase):
    def plan(self, direction='left', text='The train leaves at noon.'):
        selector = {'equals': {'package': PACKAGE, 'class': 'android.view.ViewGroup', 'clickable': 'true'},
            'ancestor': {'equals': {'resource-id': PACKAGE + ':id/recycler_view'}},
            'descendant': {'equals': {'resource-id': PACKAGE + ':id/original_text', 'text': text}}}
        return {'version': 1, 'task_id': 2109, 'mode': 'no_takeover', 'steps': [
            {'name': 'swipe_exact_history_row', 'action': {'action': 'swipe', 'duration_ms': 500},
             'selector': selector, 'direction': direction},
            {'name': 'finish', 'action': {'action': 'done'}}]}

    def observation(self, bounds='[20,200][1020,400]', row_attrs='', outer_attrs='', hierarchy_attrs=''):
        return {'width': 1080, 'height': 2400,
            'xml': f'<hierarchy {hierarchy_attrs}><node resource-id="{PACKAGE}:id/recycler_view" '
                   f'bounds="[0,100][1080,2200]" {outer_attrs}>'
                   f'<node package="{PACKAGE}" class="android.view.ViewGroup" clickable="true" '
                   f'scrollable="false" enabled="true" bounds="{bounds}" {row_attrs}>'
                   f'<node resource-id="{PACKAGE}:id/original_text" text="The train leaves at noon."/>'
                   '</node></node></hierarchy>'}

    def test_clickable_non_scrollable_row_uses_90_to_10_percent_and_one_decision(self):
        for bounds, expected in (('[20,200][1020,400]', [920, 300, 120, 300]),
                                 ('[100,500][900,700]', [820, 600, 180, 600])):
            for direction in ('left', 'right'):
                agent = ReferenceAgent(self.plan(direction))
                observation = self.observation(bounds)
                observation['private_evaluator_hint'] = 'swipe the other row at fixed pixels'
                result = agent.decide(observation, '', [{'action': 'tap', 'coords': [0, 0]}])
                coords = expected if direction == 'left' else expected[2:] + expected[:2]
                self.assertEqual(result, {'action': 'swipe', 'duration_ms': 500, 'coords': coords})
                self.assertEqual(agent.index, 1)
                self.assertEqual(agent.decide(observation, '', []), {'action': 'done'})

    def test_real_history_row_under_disabled_refresh_container_is_enabled_and_usable(self):
        # Actual 2026-09-23 Appium capture, only normalized class tags. The
        # refresh wrapper is disabled; its higher history row remains enabled.
        xml = (Path(__file__).parent / 'fixtures/translate-history-two.xml').read_text()
        plan = self.plan(text='Please open the window.')
        target, = matching_nodes(xml, plan['steps'][0]['selector'])
        self.assertEqual(target.get('scrollable'), 'false')
        self.assertEqual(target.get('enabled'), 'true')
        self.assertEqual(target.get('bounds'), '[0,1891][1080,2098]')
        self.assertEqual(ReferenceAgent(plan).decide({'xml': xml, 'width': 1080, 'height': 2400}, '', []),
                         {'action': 'swipe', 'duration_ms': 500, 'coords': [972, 1994, 108, 1994]})

    def test_real_lower_history_row_uses_screen_space_bounds_not_originless_usable_height(self):
        xml = (Path(__file__).parent / 'fixtures/translate-history-two.xml').read_text()
        observation = {'xml': xml, 'width': 1080, 'height': 2400}
        agent = ReferenceAgent(self.plan())
        self.assertEqual(agent.decide(observation, '', []),
                         {'action': 'swipe', 'duration_ms': 500, 'coords': [972, 2201, 108, 2201]})
        self.assertEqual(agent.index, 1)
        # The measured root height is 2274 usable pixels, while all actual
        # bounds use full screenshot coordinates. True parent clipping still
        # rejects the entire row, regardless of how much text remains visible.
        root = ET.fromstring(xml)
        next(n for n in root.iter('node') if n.get('resource-id') == PACKAGE + ':id/recycler_view').set('bounds', '[0,231][1080,2274]')
        clipped = {**observation, 'xml': ET.tostring(root, encoding='unicode')}
        agent = ReferenceAgent(self.plan())
        with self.assertRaisesRegex(ValueError, 'fully visible'):
            agent.decide(clipped, '', [])
        self.assertEqual(agent.index, 0)

    def test_disabled_hidden_partial_ancestor_and_small_targets_do_not_advance(self):
        observations = [self.observation(row_attrs='displayed="false"'),
                        self.observation(outer_attrs='displayed="false"'),
                        self.observation(bounds='[20,50][1020,200]'),
                        self.observation(bounds='[20,2100][1020,2300]'),
                        self.observation(hierarchy_attrs='height="invalid"'),
                        self.observation(bounds='[20,200][25,400]'),
                        self.observation(bounds='[20,200][1020,201]')]
        disabled = self.observation(); disabled['xml'] = disabled['xml'].replace('enabled="true"', 'enabled="false"')
        observations.append(disabled)
        missing = self.observation(); missing['xml'] = missing['xml'].replace(' enabled="true"', '')
        observations.append(missing)
        for observation in observations:
            agent = ReferenceAgent(self.plan())
            with self.subTest(xml=observation['xml']), self.assertRaises(ValueError):
                agent.decide(observation, '', [])
            self.assertEqual(agent.index, 0)

    def test_duplicate_missing_wrong_phrase_or_noninteractive_target_fails(self):
        obs = self.observation()
        root = ET.fromstring(obs['xml']); outer = list(root)[0]
        outer.append(deepcopy(list(outer)[0]))
        duplicate = {**obs, 'xml': ET.tostring(root, encoding='unicode')}
        wrong = {**obs, 'xml': obs['xml'].replace('The train leaves at noon.', 'Another phrase')}
        inactive = {**obs, 'xml': obs['xml'].replace('clickable="true"', 'clickable="false"')}
        for observation in (duplicate, wrong, inactive):
            agent = ReferenceAgent(self.plan())
            with self.assertRaises(ValueError):
                agent.decide(observation, '', [])
            self.assertEqual(agent.index, 0)
        # A broader selector still cannot make a noninteractive child swipeable.
        plan = self.plan(); del plan['steps'][0]['selector']['equals']['clickable']
        with self.assertRaisesRegex(ValueError, 'interactive'):
            ReferenceAgent(plan).decide(inactive, '', [])

    def test_plan_forbids_precomputed_coordinates_and_unsupported_direction(self):
        for direction in ('diagonal', '', None, 0, ['left']):
            with self.assertRaises(ValueError):
                validate_plan(self.plan(direction))
        plan = self.plan(); plan['steps'][0]['action']['coords'] = [900, 300, 100, 300]
        with self.assertRaises(ValueError):
            validate_plan(plan)
        plan = self.plan(); del plan['steps'][0]['selector']
        with self.assertRaises(ValueError):
            validate_plan(plan)


if __name__ == '__main__':
    unittest.main()

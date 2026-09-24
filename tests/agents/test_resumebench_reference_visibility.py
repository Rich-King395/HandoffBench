"""Counted, public-XML-only scrolling when live result layouts move a target."""
import unittest
from copy import deepcopy

from resumebench.agents.reference import ReferenceAgent, validate_plan


class ReferenceVisibilityTests(unittest.TestCase):
    def plan(self):
        return {"version": 1, "task_id": 2059, "mode": "no_takeover", "steps": [
            {"name": "reveal", "action": {"action": "swipe", "duration_ms": 500},
             "selector": {"equals": {"resource-id": "results"}}, "direction": "up",
             "wait_if_visible": {"equals": {"resource-id": "product"}},
             "guards": [{"selector": {"equals": {"text": "query"}}, "count": 1}]},
            {"name": "finish", "action": {"action": "done"}}]}

    def observation(self, child='', outer='[0,100][1080,2000]', root_height='2274'):
        return {"width": 1080, "height": 2400,
                "xml": f'<hierarchy height="{root_height}"><node text="query"/>'
                       f'<node bounds="{outer}"><node resource-id="results" '
                       'scrollable="true" bounds="[0,100][1080,2274]">'
                       f'{child}</node></node></hierarchy>'}

    def test_visible_target_yields_one_counted_wait_not_a_skipped_step(self):
        agent = ReferenceAgent(self.plan())
        obs = self.observation('<node resource-id="product" bounds="[20,200][900,500]"/>')
        self.assertEqual(agent.decide(obs, "", []), {"action": "wait", "seconds": .1})
        self.assertEqual(agent.index, 1)
        self.assertEqual(agent.decide(obs, "", []), {"action": "done"})
        self.assertEqual(agent.index, 2)

    def test_absent_or_parent_clipped_target_yields_one_clipped_swipe(self):
        for child in ('', '<node resource-id="product" bounds="[20,1950][900,2150]"/>',
                      '<node resource-id="product" bounds="[20,200][900,500]" displayed="false"/>'):
            agent = ReferenceAgent(self.plan())
            result = agent.decide(self.observation(child), "", [])
            self.assertEqual(result, {"action": "swipe", "duration_ms": 500,
                                      "coords": [540, 1525, 540, 575]})
            self.assertEqual(agent.index, 1)

    def test_query_guard_runs_before_even_a_visible_target(self):
        obs = self.observation('<node resource-id="product" bounds="[20,200][900,500]"/>')
        obs['xml'] = obs['xml'].replace('text="query"', 'text="other"')
        agent = ReferenceAgent(self.plan())
        with self.assertRaisesRegex(ValueError, 'guard'):
            agent.decide(obs, "", [])
        self.assertEqual(agent.index, 0)

    def test_ambiguous_and_invalid_bounds_fail_without_consuming_step(self):
        node = '<node resource-id="product" bounds="[20,200][900,500]"/>'
        for child in (node + node, node.replace('[20,200][900,500]', 'invalid'),
                      node.replace('[20,200][900,500]', '[20,200][20,200]')):
            agent = ReferenceAgent(self.plan())
            with self.assertRaises(ValueError):
                agent.decide(self.observation(child), "", [])
            self.assertEqual(agent.index, 0)

    def test_hierarchy_dimensions_are_part_of_visibility(self):
        obs = self.observation('<node resource-id="product" bounds="[20,900][900,1200]"/>',
                               root_height='1000')
        result = ReferenceAgent(self.plan()).decide(obs, "", [])
        self.assertEqual(result['coords'], [540, 775, 540, 325])
        with self.assertRaises(ValueError):
            ReferenceAgent(self.plan()).decide(self.observation(root_height='invalid'), "", [])

    def test_option_requires_guarded_swipe_and_valid_selector(self):
        for mutation in ('guards', 'action', 'selector'):
            plan = self.plan()
            step = plan['steps'][0]
            if mutation == 'guards':
                step['guards'] = []
            elif mutation == 'action':
                step['action'] = {'action': 'tap'}
                del step['direction']
            else:
                step['wait_if_visible'] = {'equals': {}}
            with self.assertRaises(ValueError):
                validate_plan(plan)

    def test_old_swipe_semantics_without_opt_in_remain_unchanged(self):
        plan = self.plan()
        del plan['steps'][0]['wait_if_visible']
        result = ReferenceAgent(plan).decide(self.observation(), "", [])
        self.assertEqual(result['coords'], [540, 1731, 540, 643])

    def test_four_visibility_checks_are_four_decisions_and_still_bounded(self):
        plan = self.plan()
        step = plan['steps'][0]
        plan['steps'] = [dict(deepcopy(step), name=f'reveal_{i}') for i in range(4)] + [plan['steps'][-1]]
        agent = ReferenceAgent(plan)
        hidden = self.observation()
        visible = self.observation('<node resource-id="product" bounds="[20,200][900,500]"/>')
        actions = [agent.decide(obs, "", [])['action'] for obs in (hidden, hidden, visible, visible, visible)]
        self.assertEqual(actions, ['swipe', 'swipe', 'wait', 'wait', 'done'])
        self.assertEqual(agent.index, 5)
        with self.assertRaisesRegex(ValueError, 'exhausted'):
            agent.decide(visible, "", [])

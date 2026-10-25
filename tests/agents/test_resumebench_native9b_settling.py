"""New native adapters must leave host settling to the existing Runner."""
import unittest

from resumebench.agents.ui_venus import map_ui_venus_action
from resumebench.agents.openmobile import map_openmobile_action
from resumebench.agents.mai_gym import map_mai_gym_action
from tests.core import test_resumebench_runner as fakes


def mapped_clicks():
    return {
        'ui_venus': map_ui_venus_action(
            {'name': 'Click', 'arguments': {'point': [500, 500]}, 'thought': ''}, (1080, 2400)),
        'openmobile': map_openmobile_action(
            {'name': 'mobile_use', 'arguments': {'action': 'click', 'coordinate': [500, 500]}},
            (1080, 2400)),
        'mai_gym': map_mai_gym_action(
            {'name': 'mobile_use', 'arguments': {'action_type': 'click', 'coordinate': [500, 500]}},
            (1080, 2400)),
    }


class NativeSettlingTests(unittest.TestCase):
    setUp = fakes.RunnerTests.setUp
    run_case = fakes.RunnerTests.run_case

    def test_mapping_does_not_override_runner_settling(self):
        for name, action in mapped_clicks().items():
            with self.subTest(agent=name):
                self.assertNotIn('wait_seconds', action)

    def test_runner_applies_its_configured_settling_once(self):
        for name, action in mapped_clicks().items():
            with self.subTest(agent=name):
                device = fakes.FakeDevice('start', ['goal'])
                agent = fakes.FakeAgent([action, {'action': 'done'}])
                result = self.run_case(device=device, agent=agent, settle_seconds=0.125,
                                       checker=fakes.FakeChecker({('task_target', 'goal'): 'true'}))
                self.assertTrue(result['task_success'])
                self.assertEqual(len(device.actions), 1)
                self.assertEqual(device.actions[0]['wait_seconds'], 0.125)
                self.assertEqual(sum(result['counts']['decisions'].values()), 2)

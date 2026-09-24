"""Public reference recovery from the measured acceptance-v3 Home Toast."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from resumebench.agents.reference import ReferenceAgent, validate_plan
from scripts.translate.configuration import round2_reference

FIXTURES = Path(__file__).parent / 'fixtures'


def observation(name):
    return {'xml': (FIXTURES / name).read_text(), 'width': 1080, 'height': 2400}


class ResumeNavigationTests(unittest.TestCase):
    def setUp(self):
        self.plan = round2_reference(2108, 'takeover')
        self.agent = ReferenceAgent(self.plan)
        self.agent.index = 3  # Initial Saved/target, takeover, explicit back completed.
        self.toast = observation('round2-resume-home-toast.xml')
        self.ready = observation('round2-resume-home-ready.xml')

    def test_measured_home_toast_emits_one_budgeted_wait_then_saved_click(self):
        self.assertEqual(self.agent.decide(self.toast, '', []), {'action': 'wait', 'seconds': 3})
        self.assertEqual(self.agent.index, 4)
        action = self.agent.decide(self.ready, '', [])
        self.assertEqual(action['action'], 'tap')
        self.assertEqual(self.agent.index, 5)

    def test_persistent_system_toast_blocks_click_without_advancing(self):
        self.agent.decide(self.toast, '', [])
        with self.assertRaisesRegex(ValueError, 'Reference page guard failed'):
            self.agent.decide(self.toast, '', [])
        self.assertEqual(self.agent.index, 4)

    def test_wait_refuses_other_language_or_phrase_detail(self):
        for file in ('round2-home-after-lost-navigation.xml', 'round2-target-detail.xml'):
            with self.subTest(file=file), self.assertRaisesRegex(ValueError, 'Reference page guard failed'):
                self.agent.decide(observation(file), '', [])
            self.assertEqual(self.agent.index, 3)

    def test_wait_uses_only_public_observation_and_ignores_private_lookalikes(self):
        dirty = deepcopy(self.toast)
        dirty['translate_snapshot'] = {'clipboard': {'text': 'not available to reference'}}
        self.assertEqual(self.agent.decide(dirty, '', [{'user_takeover': 'should not be consulted'}]),
                         {'action': 'wait', 'seconds': 3})

    def test_eight_decisions_including_wait_and_done_only_change_takeover_copy(self):
        validate_plan(self.plan)
        self.assertEqual(len(self.plan['steps']), 8)
        self.assertEqual([s['action']['action'] for s in self.plan['steps']],
                         ['tap', 'tap', 'back', 'wait', 'tap', 'tap', 'tap', 'done'])
        for task, mode, decisions in ((2108, 'no_takeover', 4), (2109, 'no_takeover', 4), (2109, 'takeover', 3)):
            self.assertEqual(len(round2_reference(task, mode)['steps']), decisions)

    def test_registered_reference_matches_generator(self):
        path = Path(__file__).parents[3] / 'scripts/translate/reference/2108-takeover.json'
        self.assertEqual(json.loads(path.read_text()), self.plan)


if __name__ == '__main__':
    unittest.main()

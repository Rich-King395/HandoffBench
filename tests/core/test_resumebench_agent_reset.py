"""Stateful Agent context resets at task boundaries, never at a takeover."""
from collections import deque
import unittest
from tests.core import test_resumebench_runner as fakes


class StatefulAgent(fakes.FakeAgent):
    def __init__(self, actions):
        super().__init__(actions)
        self.resets = 0
        self.own_context = ['previous task']

    def reset(self):
        self.resets += 1
        self.own_context.clear()

    def decide(self, observation, goal, history):
        decision = super().decide(observation, goal, history)
        self.own_context.append(decision['action'])
        return decision


class AgentResetTests(unittest.TestCase):
    setUp = fakes.RunnerTests.setUp
    run_case = fakes.RunnerTests.run_case

    def test_reused_agent_is_reset_for_each_task_even_when_goal_is_identical(self):
        agent = StatefulAgent([{'action': 'done'}])
        for expected in (1, 2):
            agent.actions = deque([{'action': 'done'}])
            result = self.run_case(agent=agent, device=fakes.FakeDevice(), checker=fakes.FakeChecker({('task_target', 'start'): 'true'}))
            self.assertTrue(result['task_success'])
            self.assertEqual(agent.resets, expected)
            self.assertEqual(agent.own_context, ['done'])

    def test_takeover_preserves_native_prefix_history_without_extra_reset(self):
        agent = StatefulAgent([{'action': 'back'}, {'action': 'done'}])
        device = fakes.FakeDevice('start', ['entry', 'handoff'])
        result = self.run_case(agent=agent, device=device, mode='takeover', checker=fakes.FakeChecker(fakes.RunnerTests.successful_takeover_checks()))
        self.assertTrue(result['task_success'])
        self.assertEqual(result['takeover_status'], 'VALID')
        self.assertEqual(agent.resets, 1)
        self.assertEqual(agent.own_context, ['back', 'done'])
        self.assertEqual(len(agent.requests[-1]['history']), 1)


if __name__ == '__main__':
    unittest.main()

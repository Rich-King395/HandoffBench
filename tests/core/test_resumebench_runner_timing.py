"""Elapsed control time excludes evaluator and synchronous user-flow work."""
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

from resumebench.core.runner import run_task
from tests.core.test_resumebench_runner import FakeAgent, FakeChecker, FakeDevice


class RunnerTimingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.clock = 0.0
        self.task = {"id": 157, "app": "timing-fixture", "description": "Finish the task.", "rule_key": "goal",
                     "environment": {"width": 1080, "height": 2400},
                     "preparation": {"initial_check": "home", "instructions": "Start at home."}}
        self.scenario = {"id": "fixture", "task_id": 157, "entry_check": "entry", "resume_checks": ["preserved"],
                         "prefix_max_decisions": 10, "resume_max_decisions": 10}

    def advance(self, seconds):
        self.clock += seconds

    def run_measured(self, decisions, *, takeover=False, preflight_error=False):
        owner = self

        class Device(FakeDevice):
            def preflight(self, task):
                owner.advance(7)
                if preflight_error:
                    raise RuntimeError("fixture preflight failed")
                return super().preflight(task)

            def capture(self, directory, deadline=None):
                owner.advance(2 if "observations" in Path(directory).parts else 11)
                return super().capture(directory, deadline)

            def execute(self, action, deadline=None):
                owner.advance(6)
                return super().execute(action, deadline)

        class Agent(FakeAgent):
            def decide(self, *args):
                owner.advance(4)
                return super().decide(*args)

        class Checker(FakeChecker):
            def check(self, name, state):
                owner.advance(3)
                return super().check(name, state)

        device = Device(transitions=["entry"])
        checker = Checker({("home", "start"): "true", ("entry", "entry"): "true",
                           ("goal", "entry"): "true", ("goal", "handoff"): "true",
                           ("preserved", "handoff"): "true"})

        def user_flow(**kwargs):
            owner.advance(17)
            device.state = "handoff"
            return {"status": "VALID", "actions": [{"completed": True}]}

        args = {"scenario": self.scenario, "flow": {"after_check": "handoff"}} if takeover else {}
        with patch("resumebench.core.runner.time", SimpleNamespace(monotonic=lambda: self.clock)), \
             patch("resumebench.core.runner.execute_takeover", side_effect=user_flow):
            return run_task(task=self.task, mode="takeover" if takeover else "no_takeover", device=device,
                            agent=Agent(decisions), checker=checker, run_dir=Path(self.temp.name) / "run",
                            settle_seconds=0, preflight=True, **args)

    def test_agent_time_excludes_initial_and_terminal_checks(self):
        result = self.run_measured([{"action": "tap", "coords": [1, 1]}, {"action": "done"}])
        self.assertEqual(result["termination_reason"], "agent_done")
        self.assertEqual(result["timings"]["agent_seconds"], 18)
        self.assertEqual(result["timings"]["takeover_seconds"], 0)
        self.assertEqual(result["seconds"], 53)
        self.assertEqual(result["timings"]["run_seconds"], result["seconds"])

    def test_user_flow_and_entry_check_times_are_separate(self):
        result = self.run_measured([{"action": "tap", "coords": [1, 1]}, {"action": "done"}], takeover=True)
        self.assertEqual(result["termination_reason"], "agent_done")
        self.assertEqual(result["takeover_status"], "VALID")
        self.assertEqual(result["timings"]["agent_seconds"], 18)
        self.assertEqual(result["timings"]["takeover_seconds"], 17)
        self.assertEqual(result["seconds"], 101)

    def test_failed_model_request_is_still_timed(self):
        result = self.run_measured([RuntimeError("fixture model failure")])
        self.assertEqual(result["termination_reason"], "agent_error")
        self.assertEqual(result["timings"]["agent_seconds"], 6)
        self.assertEqual(result["seconds"], 27)

    def test_preflight_failure_does_not_claim_agent_time(self):
        result = self.run_measured([], preflight_error=True)
        self.assertEqual(result["termination_reason"], "preflight_error")
        self.assertEqual(result["timings"]["agent_seconds"], 0)
        self.assertEqual(result["seconds"], 7)

    def test_declared_failure_excludes_terminal_evaluation(self):
        result = self.run_measured([{"action": "fail"}])
        self.assertEqual(result["termination_reason"], "agent_failed")
        self.assertEqual(result["timings"]["agent_seconds"], 6)
        self.assertEqual(result["seconds"], 41)


if __name__ == "__main__":
    unittest.main()

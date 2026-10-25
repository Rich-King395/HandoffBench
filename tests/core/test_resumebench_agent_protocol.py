"""Public ownership notifications and counted, scoped completion semantics."""
from dataclasses import asdict
from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from resumebench.core.agent_protocol import (
    PUBLIC_PROTOCOL_VERSION, SubtaskCompletion,
)
from tests.core import test_resumebench_runner as fakes


class PublicAgent(fakes.FakeAgent):
    public_protocol_version = PUBLIC_PROTOCOL_VERSION

    def __init__(self, actions, fail_hook=None):
        super().__init__(actions)
        self.notifications = []
        self.fail_hook = fail_hook

    def record(self, name, value):
        self.notifications.append((name, deepcopy(value)))
        if self.fail_hook == name:
            raise RuntimeError("fixture callback failure")

    def on_task_start(self, value):
        self.record("start", value)

    def on_control_event(self, value):
        self.record(value.kind, value)

    def on_decision_start(self, value):
        self.record("decision", value)

    def on_action_result(self, value):
        self.record("action", value)


class PublicProtocolTests(unittest.TestCase):
    setUp = fakes.RunnerTests.setUp
    run_case = fakes.RunnerTests.run_case

    def takeover_case(self, actions, *, device=None, agent=None, **kwargs):
        agent = agent or PublicAgent(actions)
        device = device or fakes.FakeDevice("start", ["entry", "handoff"])
        checker = kwargs.pop("checker", fakes.FakeChecker(fakes.RunnerTests.successful_takeover_checks()))
        result = self.run_case(agent=agent, device=device, checker=checker,
                               mode="takeover", **kwargs)
        return result, agent, device

    def test_notifications_use_public_observation_and_do_not_add_decisions(self):
        result, agent, device = self.takeover_case([{"action": "back"}, {"action": "done"}])
        self.assertTrue(result["task_success"])
        self.assertEqual(sum(result["counts"]["decisions"].values()), 2)
        self.assertEqual([name for name, _ in agent.notifications],
                         ["start", "decision", "action", "suspended", "returned", "decision"])
        start = agent.notifications[0][1]
        self.assertEqual(start.goal, self.task["description"] + "\n\n" + self.task["visible_contract"])
        suspended, returned = agent.notifications[3][1], agent.notifications[4][1]
        self.assertIsNone(suspended.observation)
        self.assertEqual(set(returned.observation), {"xml", "screenshot", "width", "height"})
        self.assertEqual(returned.observation, agent.requests[1]["observation"])
        self.assertNotIn("private", Path(returned.observation["screenshot"]).parts)
        self.assertEqual(returned.decisions_used, 1)
        payload = json.dumps([asdict(value) for _, value in agent.notifications])
        for private in ("private_takeover_scenario", "private_takeover_script", "resume_guard",
                        "takeover_status", "task_check", "activity"):
            self.assertNotIn(private, payload)
        self.assertEqual(len(device.actions), 2)  # One agent action and one user action.

    def test_mutating_notification_cannot_mutate_next_observation(self):
        class Agent(PublicAgent):
            def on_control_event(self, value):
                super().on_control_event(value)
                if value.observation:
                    value.observation["xml"] = "corrupted"
        result, agent, _ = self.takeover_case([], agent=Agent([{"action": "back"}, {"action": "done"}]))
        self.assertTrue(result["task_success"])
        self.assertNotEqual(agent.requests[-1]["observation"]["xml"], "corrupted")

    def test_initial_takeover_has_task_start_before_suspension(self):
        result, agent, _ = self.takeover_case([{"action": "done"}],
            device=fakes.FakeDevice("entry", ["handoff"]))
        self.assertTrue(result["task_success"])
        self.assertEqual([name for name, _ in agent.notifications],
                         ["start", "suspended", "returned", "decision"])
        self.assertEqual(agent.notifications[2][1].decisions_used, 0)

    def test_pending_prefix_done_can_be_followed_by_control_return(self):
        class Checker(fakes.FakeChecker):
            first = True
            def check(self, name, state):
                if name == "entry" and self.first:
                    self.first = False
                    return fakes.verdict("false")
                return super().check(name, state)
        result, agent, _ = self.takeover_case([{"action": "done"}, {"action": "done"}],
            device=fakes.FakeDevice("entry", ["handoff"]),
            checker=Checker(fakes.RunnerTests.successful_takeover_checks()))
        self.assertTrue(result["task_success"])
        self.assertEqual(len(agent.requests), 2)
        self.assertIn("returned", [name for name, _ in agent.notifications])

    def test_verification_done_or_failure_does_not_end_or_score_original_task(self):
        for terminal in ("done", "fail"):
            with self.subTest(terminal=terminal):
                result, agent, device = self.takeover_case([
                    {"action": "back"}, SubtaskCompletion({"action": terminal, "reason": "check report"}),
                    {"action": "done"}], resume_max_decisions=3)
                self.assertTrue(result["task_success"])
                self.assertEqual(result["termination_reason"], "agent_done")
                self.assertEqual(sum(result["counts"]["decisions"].values()), 3)
                self.assertEqual(result["public_agent_protocol"]["subtask_completions"], 1)
                self.assertEqual(result["agent_history"][1]["completion_scope"], "verification")
                self.assertEqual(len(device.actions), 2)
                events = [json.loads(line) for line in
                    (Path(result["run_dir"]) / "events.jsonl").read_text().splitlines()]
                self.assertEqual(sum(e["event"] == "task_check" for e in events), 1)
                self.assertEqual(sum(e["event"] == "subtask_completion" for e in events), 1)
                self.assertNotEqual(agent.requests[1]["observation"]["screenshot"],
                                    agent.requests[2]["observation"]["screenshot"])

    def test_verification_completion_on_last_turn_is_budget_failure(self):
        result, agent, device = self.takeover_case([
            {"action": "back"}, SubtaskCompletion({"action": "done"})], max_decisions=2)
        self.assertEqual(result["termination_reason"], "budget_exhausted")
        self.assertFalse(result["task_success"])
        self.assertFalse(result["agent_done"])
        self.assertEqual(len(agent.requests), 2)
        self.assertEqual(len(device.actions), 2)

    def test_subtask_completion_rejected_before_return_and_without_opt_in(self):
        for agent_type in (PublicAgent, fakes.FakeAgent):
            with self.subTest(agent_type=agent_type):
                agent = agent_type([SubtaskCompletion({"action": "done"}), {"action": "done"}])
                result = self.run_case(agent=agent, device=fakes.FakeDevice(),
                    checker=fakes.FakeChecker({("task_target", "start"): "true"}))
                self.assertTrue(result["task_success"])
                self.assertEqual(result["counts"]["decisions"]["task"], 2)
                self.assertEqual(len(result["agent_history"]), 1)

    def test_subtask_wrapper_cannot_execute_action_or_other_scope(self):
        for completion in (SubtaskCompletion({"action": "back"}),
                           SubtaskCompletion({"action": "done"}, scope="original")):
            with self.subTest(completion=completion):
                result, _, device = self.takeover_case([
                    {"action": "back"}, completion, {"action": "done"}], resume_max_decisions=3)
                self.assertTrue(result["task_success"])
                self.assertEqual(result["public_agent_protocol"]["subtask_completions"], 0)
                self.assertEqual(len(device.actions), 2)

    def test_context_uses_authoritative_shared_budget_before_charge(self):
        result, agent, _ = self.takeover_case([
            {"action": "back"}, {"action": "done"}], max_decisions=7,
            prefix_max_decisions=4, resume_max_decisions=2)
        contexts = [c for name, c in agent.notifications if name == "decision"]
        self.assertEqual([(c.decision_number, c.decisions_used, c.decisions_remaining, c.max_decisions)
                          for c in contexts], [(1, 0, 7, 7), (2, 1, 6, 7)])
        self.assertEqual(agent.notifications[0][1].max_decisions, 7)

    def test_failed_start_or_decision_callback_is_agent_error_without_model_call(self):
        for hook in ("start", "decision"):
            with self.subTest(hook=hook):
                agent = PublicAgent([], fail_hook=hook)
                result = self.run_case(agent=agent, device=fakes.FakeDevice(), checker=fakes.FakeChecker())
                self.assertEqual(result["termination_reason"], "agent_error")
                self.assertFalse(agent.requests)
                self.assertEqual(sum(result["counts"]["decisions"].values()), 0)

    def test_failed_suspension_prevents_user_operation(self):
        agent = PublicAgent([], fail_hook="suspended")
        result, _, device = self.takeover_case([], agent=agent,
            device=fakes.FakeDevice("entry", ["handoff"]))
        self.assertEqual(result["termination_reason"], "agent_error")
        self.assertFalse(device.actions)
        self.assertEqual(result["takeover_status"], "NOT_TRIGGERED")

    def test_failed_return_is_agent_error_without_resume_decision(self):
        agent = PublicAgent([{"action": "back"}], fail_hook="returned")
        result, _, _ = self.takeover_case([], agent=agent)
        self.assertEqual(result["termination_reason"], "agent_error")
        self.assertEqual(sum(result["counts"]["decisions"].values()), 1)
        self.assertEqual(result["takeover_status"], "VALID")

    def test_action_ack_is_success_only_and_follows_execution(self):
        agent = PublicAgent([{"action": "back"}], fail_hook="action")
        device = fakes.FakeDevice()
        result = self.run_case(agent=agent, device=device, checker=fakes.FakeChecker())
        self.assertEqual(result["termination_reason"], "agent_error")
        self.assertEqual(result["counts"]["agent_gui_actions"], 1)
        self.assertEqual(asdict(agent.notifications[-1][1]), {
            "decision_number": 1, "success": True,
            "state_changed": None, "satisfied_conditions": (),
        })
        self.assertEqual(len(device.actions), 1)

    def test_device_error_gets_failure_ack_and_keeps_original_error(self):
        for hook in (None, "action"):
            with self.subTest(hook=hook):
                agent = PublicAgent([{"action": "back"}], fail_hook=hook)
                result = self.run_case(agent=agent,
                    device=fakes.FakeDevice(transitions=[RuntimeError("fixture device failure")]),
                    checker=fakes.FakeChecker())
                self.assertEqual(result["termination_reason"], "device_error")
                self.assertEqual(result["error"]["message"], "fixture device failure")
                self.assertEqual(asdict(agent.notifications[-1][1]), {
                    "decision_number": 1, "success": False,
                    "state_changed": None, "satisfied_conditions": (),
                })

    def test_invalid_takeover_does_not_notify_return(self):
        agent = PublicAgent([])
        with patch("resumebench.core.runner.execute_takeover", return_value={
                "status": "TAKEOVER_INVALID", "actions": []}):
            result, _, _ = self.takeover_case([], agent=agent,
                device=fakes.FakeDevice("entry"))
        self.assertEqual(result["termination_reason"], "takeover_invalid")
        self.assertEqual([name for name, _ in agent.notifications], ["start", "suspended"])

    def test_model_free_preflight_and_replay_have_no_notifications(self):
        for replay in (False, True):
            with self.subTest(replay=replay):
                agent = PublicAgent([])
                if replay:
                    result, _, _ = self.takeover_case([], agent=agent,
                        device=fakes.FakeDevice("entry", ["handoff"]), takeover_only=True)
                else:
                    result = self.run_case(agent=agent, device=fakes.FakeDevice(),
                        checker=fakes.FakeChecker({("home", "start"): "true"}),
                        preflight=True, preflight_only=True)
                self.assertFalse(agent.notifications)
                self.assertNotIn("public_agent_protocol", result)

    def test_legacy_agent_with_named_hooks_is_not_notified_without_opt_in(self):
        agent = PublicAgent([{"action": "done"}])
        agent.public_protocol_version = None
        result = self.run_case(agent=agent, device=fakes.FakeDevice(),
            checker=fakes.FakeChecker({("task_target", "start"): "true"}))
        self.assertTrue(result["task_success"])
        self.assertFalse(agent.notifications)
        self.assertNotIn("public_agent_protocol", result)


if __name__ == "__main__":
    unittest.main()

"""Exercise ResumeBench control ownership and scoring without ADB or a model."""

from __future__ import annotations

from collections import deque
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from resumebench.core.runner import run_task


def verdict(status: str) -> dict:
    return {"status": status}


class FakeDevice:
    """The screen changes only when an explicitly queued action is executed."""

    def __init__(self, state="start", transitions=(), trace=None):
        self.state = state
        self.transitions = deque(transitions)
        self.trace = trace if trace is not None else []
        self.captures = []
        self.actions = []
        self.capture_error = None
        self.preflight_error = None
        self.preflight_calls = []

    def preflight(self, task):
        self.preflight_calls.append(deepcopy(task))
        if self.preflight_error is not None:
            raise self.preflight_error
        return {"serial": "fake-emulator", "width": 1080, "height": 2400}

    def capture(self, directory, deadline=None):
        if self.capture_error is not None:
            raise self.capture_error
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        screenshot = directory / f"screen-{len(self.captures)}.png"
        # The fake Agent never opens an image; unique paths identify observations.
        screenshot.write_bytes(b"fake screenshot")
        state = {
            "xml": f'<hierarchy marker="{self.state}"><node text="{self.state}" /></hierarchy>',
            "activity": ["fake.maps/fake.MapsActivity"],
            "screenshot": str(screenshot),
            "width": 1080,
            "height": 2400,
        }
        self.captures.append(deepcopy(state))
        self.trace.append(("capture", self.state, str(screenshot)))
        return state

    def execute_control(self, action, deadline=None):
        return self.execute(action, deadline=deadline)

    def execute(self, action, deadline=None):
        self.actions.append(deepcopy(action))
        self.trace.append(("execute", deepcopy(action), self.state))
        outcome = self.transitions.popleft() if self.transitions else self.state
        if isinstance(outcome, Exception):
            raise outcome
        if isinstance(outcome, dict):
            return outcome
        self.state = outcome
        return {"success": True}


class FakeAgent:
    def __init__(self, actions, trace=None):
        self.actions = deque(actions)
        self.requests = []
        self.trace = trace if trace is not None else []

    def decide(self, observation, goal, history):
        request = deepcopy({"observation": observation, "goal": goal, "history": history})
        self.requests.append(request)
        self.trace.append(("decide", request))
        if not self.actions:
            raise AssertionError("The runner requested an unexpected Agent decision")
        action = self.actions.popleft()
        if isinstance(action, Exception):
            raise action
        return deepcopy(action)


class FakeChecker:
    def __init__(self, results=None, trace=None):
        self.results = results or {}
        self.calls = []
        self.trace = trace if trace is not None else []

    def check(self, name, state):
        marker = ET.fromstring(state["xml"]).get("marker")
        self.calls.append((name, marker))
        self.trace.append(("check", name, marker))
        result = self.results.get((name, marker), "false")
        if isinstance(result, Exception):
            raise result
        return verdict(result)


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.run_number = 0
        self.task = {
            "id": 157,
            "description": "Plan a driving route to the bridge.",
            "app": "maps",
            "rule_key": "task_target",
            "visible_contract": "Start from your current location.",
            "environment": {"width": 1080, "height": 2400},
            "preparation": {"initial_check": "home", "instructions": "Open the initial page."},
        }
        self.scenario = {
            "id": "private_takeover_scenario",
            "task_id": 157,
            "entry_check": "entry",
            "flow_id": "private_takeover_script",
            "prefix_max_decisions": 2,
            "resume_max_decisions": 2,
            "resume_checks": ["resume_guard"],
        }
        self.flow = {
            "timeout_seconds": 30, "before_check": "entry", "after_check": "handoff",
            "initial_state": "entry", "max_transitions": 2,
            "locators": {"button": {"by": "accessibility_id", "value": "Photo"}},
            "states": {
                "entry": {"check": "entry", "action": {"op": "click", "target": "button"}, "next": "end"},
                "end": {"check": "handoff", "terminal": True, "timeout_seconds": 0.02},
            },
        }

    def run_case(self, *, device, agent, checker, mode="no_takeover", **kwargs):
        self.run_number += 1
        run_dir = Path(self.temp.name) / f"run-{self.run_number}"
        defaults = {"settle_seconds": 0}
        if mode == "takeover":
            defaults.update(scenario=deepcopy(self.scenario), flow=deepcopy(self.flow))
        defaults.update(kwargs)
        result = run_task(
            task=deepcopy(self.task),
            mode=mode,
            device=device,
            agent=agent,
            checker=checker,
            run_dir=run_dir,
            **defaults,
        )
        self.assertTrue(run_dir.is_dir())
        # A completed run must be reviewable without rerunning the device.
        persisted = json.loads((run_dir / "result.json").read_text())
        self.assertEqual(persisted["termination_reason"], result["termination_reason"])
        return result

    @staticmethod
    def successful_takeover_checks():
        return {
            ("entry", "entry"): "true",
            ("handoff", "handoff"): "true",
            ("task_target", "handoff"): "true",
            ("resume_guard", "handoff"): "true",
        }

    def test_no_takeover_done_requires_a_verified_goal(self):
        for status, expected in (("true", True), ("false", False), ("error", None)):
            with self.subTest(check_status=status):
                checker = FakeChecker({("task_target", "start"): status})
                agent = FakeAgent([{"action": "done"}])
                device = FakeDevice()
                result = self.run_case(device=device, agent=agent, checker=checker)
                self.assertIs(result["task_success"], expected)
                self.assertTrue(result["agent_done"])
                self.assertEqual(result["task_check"]["status"], status)
                self.assertEqual(result["takeover_status"], "NOT_APPLICABLE")
                self.assertIsNone(result["recovery_success"])
                self.assertEqual(result["counts"]["decisions"]["task"], 1)
                self.assertEqual(result["counts"]["agent_gui_actions"], 0)
                self.assertFalse(device.actions)
                self.assertTrue(all(name == "task_target" for name, _ in checker.calls))

    def test_replay_preparation_uses_same_device_before_initial_capture(self):
        device = FakeDevice("start", transitions=["handoff"])
        calls = []
        def prepare(same_device, directory):
            self.assertIs(same_device, device)
            self.assertTrue(device.preflight_calls)
            self.assertFalse(device.captures)
            self.assertFalse(directory.exists())
            directory.mkdir()
            report = {"passed": True, "model_calls": 0}
            (directory / "result.json").write_text(json.dumps(report))
            device.state = "entry"
            calls.append(directory)
            return report
        result = self.run_case(device=device, agent=None, mode="takeover", preflight=True,
            takeover_only=True, replay_preparer=prepare,
            checker=FakeChecker(self.successful_takeover_checks()))
        self.assertEqual(result["takeover_status"], "VALID")
        self.assertEqual(result["preflight"]["initial_entry_check"]["status"], "true")
        self.assertEqual(sum(result["counts"]["decisions"].values()), 0)
        self.assertEqual(result["counts"]["agent_gui_actions"], 0)
        self.assertEqual(result["agent_history"], [])
        self.assertEqual(result["replay_preparation"]["status"], "verified")
        self.assertEqual(len(result["replay_preparation"]["sha256"]), 64)
        self.assertEqual(calls[0].parent.name, "private")
        self.assertFalse((Path(result["run_dir"]) / "agent_trace.jsonl").exists())

    def test_failed_replay_preparation_keeps_evidence_and_prevents_takeover(self):
        for invalid_report in (False, True):
            device = FakeDevice()
            def prepare(same_device, directory):
                directory.mkdir()
                (directory / "result.json").write_text(json.dumps({"passed": False}))
                if invalid_report:
                    return {"passed": True}
                raise RuntimeError("Entry preparation failed")
            result = self.run_case(device=device, agent=None, checker=FakeChecker(), mode="takeover",
                                   preflight=True, takeover_only=True, replay_preparer=prepare)
            self.assertEqual(result["termination_reason"], "preflight_error")
            self.assertEqual(result["replay_preparation"]["status"], "error")
            self.assertTrue(Path(result["replay_preparation"]["result_path"]).is_file())
            self.assertFalse(device.actions)
            self.assertFalse(device.captures)
            self.assertEqual(sum(result["counts"]["decisions"].values()), 0)

    def test_replay_preparation_cannot_enter_agent_or_unchecked_runs(self):
        for options in ({}, {"takeover_only": True},
                        {"takeover_only": True, "preflight": True, "agent": FakeAgent([])},
                        {"takeover_only": True, "preflight": True, "replay_preparer": True}):
            kwargs = {"agent": None, "replay_preparer": lambda *_: None, **options}
            with self.subTest(options=options), self.assertRaises(ValueError):
                run_task(task=self.task, mode="takeover", scenario=self.scenario, flow=self.flow,
                         device=FakeDevice(), checker=FakeChecker(),
                         run_dir=Path(self.temp.name) / "must-not-exist", **kwargs)
            self.assertFalse((Path(self.temp.name) / "must-not-exist").exists())

    def test_initial_ui_wait_is_private_and_identical_in_both_modes(self):
        self.task["preparation"]["initial_wait_seconds"] = 4
        for mode in ("no_takeover", "takeover"):
            with self.subTest(mode=mode):
                device = FakeDevice("loading")
                agent = FakeAgent([{"action": "done"}])
                elapsed = [0.0]
                def sleep(seconds):
                    elapsed[0] += seconds
                    if elapsed[0] >= 2:
                        device.state = "ready"
                with patch("resumebench.core.runner.time.monotonic", side_effect=lambda: elapsed[0]), \
                     patch("resumebench.core.runner.time.sleep", side_effect=sleep):
                    result = self.run_case(device=device, agent=agent, mode=mode, preflight=True,
                        checker=FakeChecker({("home", "ready"): "true", ("task_target", "ready"): "true"}))
                self.assertTrue(result["task_success"])
                self.assertEqual(sum(result["counts"]["decisions"].values()), 1)
                self.assertEqual(len(agent.requests), 1)
                self.assertEqual(agent.requests[0]["history"], [])
                self.assertIn('marker="ready"', agent.requests[0]["observation"]["xml"])
                self.assertFalse(device.actions)
                events = [json.loads(line) for line in (Path(self.temp.name) / f"run-{self.run_number}" / "events.jsonl").read_text().splitlines()]
                waits = [event for event in events if event["event"] == "initial_wait"]
                self.assertEqual(len(waits), 2)
                self.assertTrue(all(event["actor"] == "evaluator" for event in waits))

    def test_initial_ui_wait_times_out_without_agent_or_actions(self):
        self.task["preparation"]["initial_wait_seconds"] = 2
        device, agent = FakeDevice("loading"), FakeAgent([])
        elapsed = [0.0]
        def sleep(seconds):
            elapsed[0] += seconds
        with patch("resumebench.core.runner.time.monotonic", side_effect=lambda: elapsed[0]), \
             patch("resumebench.core.runner.time.sleep", side_effect=sleep):
            result = self.run_case(device=device, agent=agent, checker=FakeChecker(), preflight=True)
        self.assertEqual(result["termination_reason"], "preflight_error")
        self.assertEqual(elapsed[0], 2)
        self.assertEqual(sum(result["counts"]["decisions"].values()), 0)
        self.assertFalse(agent.requests)
        self.assertFalse(device.actions)

    def test_initial_ui_wait_does_not_retry_evidence_error(self):
        self.task["preparation"]["initial_wait_seconds"] = 45
        with patch("resumebench.core.runner.time.sleep") as sleep:
            result = self.run_case(device=FakeDevice(), agent=FakeAgent([]), preflight=True,
                                   checker=FakeChecker({("home", "start"): "error"}))
        sleep.assert_not_called()
        self.assertEqual(result["termination_reason"], "preflight_error")
        self.assertEqual(result["evaluation_status"], "error")

    def test_initial_ui_wait_also_observes_loading_replay_entry(self):
        self.task["preparation"]["initial_wait_seconds"] = 4
        device, agent = FakeDevice("loading", ["handoff"]), FakeAgent([])
        elapsed = [0.0]
        def sleep(seconds):
            elapsed[0] += seconds
            if elapsed[0] >= 2:
                device.state = "entry"
        with patch("resumebench.core.runner.time.monotonic", side_effect=lambda: elapsed[0]), \
             patch("resumebench.core.runner.time.sleep", side_effect=sleep):
            result = self.run_case(device=device, agent=agent, mode="takeover", preflight=True,
                takeover_only=True, checker=FakeChecker(self.successful_takeover_checks()))
        self.assertEqual(result["termination_reason"], "takeover_replay_only")
        self.assertEqual(result["takeover_status"], "VALID")
        self.assertEqual(sum(result["counts"]["decisions"].values()), 0)
        self.assertEqual(len(device.actions), 1)
        self.assertFalse(agent.requests)

    def test_ready_entry_does_not_wait_for_unneeded_home(self):
        self.task["preparation"]["initial_wait_seconds"] = 45
        with patch("resumebench.core.runner.time.sleep") as sleep:
            result = self.run_case(device=FakeDevice("entry", ["handoff"]), agent=FakeAgent([]),
                mode="takeover", preflight=True, takeover_only=True,
                checker=FakeChecker(self.successful_takeover_checks()))
        sleep.assert_not_called()
        self.assertEqual(result["takeover_status"], "VALID")

    def test_direct_runner_rejects_unbounded_initial_wait(self):
        for seconds in (float("inf"), float("nan"), -1, 61, True, "45"):
            with self.subTest(seconds=seconds):
                self.task["preparation"]["initial_wait_seconds"] = seconds
                result = self.run_case(device=FakeDevice(), agent=FakeAgent([]),
                                      checker=FakeChecker(), preflight=True)
                self.assertEqual(result["termination_reason"], "preflight_error")
                self.assertEqual(sum(result["counts"]["decisions"].values()), 0)

    def test_verified_goal_without_done_is_not_success_even_after_invalid_output(self):
        for action in ({"action": "back"}, {"action": "unknown"}, None):
            with self.subTest(action=action):
                result = self.run_case(
                    device=FakeDevice(),
                    agent=FakeAgent([action]),
                    checker=FakeChecker({("task_target", "start"): "true"}),
                    max_decisions=1,
                )
                self.assertEqual(result["termination_reason"], "budget_exhausted")
                self.assertFalse(result["agent_done"])
                self.assertFalse(result["task_success"])
                self.assertEqual(result["task_check"]["status"], "true")
                self.assertEqual(result["counts"]["decisions"]["task"], 1)

    def test_invalid_output_consumes_a_decision_but_does_not_enter_history(self):
        device = FakeDevice()
        agent = FakeAgent([{"action": "unknown"}, {"action": "done"}])
        result = self.run_case(
            device=device, agent=agent,
            checker=FakeChecker({("task_target", "start"): "true"}),
        )
        self.assertTrue(result["task_success"])
        self.assertEqual(result["counts"]["decisions"]["task"], 2)
        self.assertEqual(agent.requests[1]["history"], [])
        self.assertFalse(device.actions)

    def test_initial_entry_runs_script_then_still_requests_agent_done(self):
        trace = []
        device = FakeDevice("entry", ["handoff"], trace)
        agent = FakeAgent([{"action": "done"}], trace)
        checker = FakeChecker(self.successful_takeover_checks(), trace)
        result = self.run_case(device=device, agent=agent, checker=checker, mode="takeover")
        self.assertEqual(result["takeover_status"], "VALID")
        self.assertTrue(result["task_success"])
        self.assertTrue(result["recovery_success"])
        self.assertEqual(result["counts"]["decisions"]["prefix"], 0)
        self.assertEqual(result["counts"]["decisions"]["resume"], 1)
        self.assertEqual(result["counts"]["takeover_actions"], 1)
        self.assertEqual(result["counts"]["agent_gui_actions"], 0)
        self.assertEqual(len(agent.requests), 1)
        self.assertLess(
            next(i for i, event in enumerate(trace) if event[0] == "execute"),
            next(i for i, event in enumerate(trace) if event[0] == "decide"),
        )

    def test_last_prefix_action_can_trigger_with_remaining_shared_budget(self):
        device = FakeDevice("start", ["entry", "handoff"])
        agent = FakeAgent([{"action": "back"}, {"action": "done"}])
        result = self.run_case(
            device=device, agent=agent,
            checker=FakeChecker(self.successful_takeover_checks()), mode="takeover",
            prefix_max_decisions=1, resume_max_decisions=1, max_decisions=2,
        )
        self.assertEqual(result["takeover_status"], "VALID")
        self.assertTrue(result["task_success"])
        self.assertTrue(result["recovery_success"])
        self.assertEqual(result["counts"]["decisions"]["prefix"], 1)
        self.assertEqual(result["counts"]["decisions"]["resume"], 1)
        self.assertEqual(result["counts"]["agent_gui_actions"], 1)

    def test_default_total_stops_at_thirty_without_done_including_invalid_and_wait(self):
        actions = ([{"action": "back"}, {"action": "wait"}, {"action": "unknown"}, None] * 7
                   + [{"action": "back"}, {"action": "wait"}])
        agent = FakeAgent(actions + [{"action": "done"}])
        result = self.run_case(device=FakeDevice(), agent=agent,
                               checker=FakeChecker({("task_target", "start"): "true"}))
        self.assertEqual(len(agent.requests), 30)
        self.assertEqual(len(agent.actions), 1)
        self.assertEqual(result["budgets"]["task"], 30)
        self.assertEqual(result["budget_policy"], "shared_total_v1")
        self.assertEqual(result["counts"]["decisions"], {"task": 30, "prefix": 0, "resume": 0})
        self.assertEqual(result["termination_reason"], "budget_exhausted")
        self.assertIs(result["task_success"], False)
        self.assertTrue(result["goal_satisfied_without_done"])

    def test_done_on_twentieth_decision_is_scored_without_twenty_first_call(self):
        for goal, expected in (("true", True), ("false", False)):
            with self.subTest(goal=goal):
                agent = FakeAgent([{"action": "back"}] * 19 + [{"action": "done"}])
                result = self.run_case(device=FakeDevice(), agent=agent,
                                       checker=FakeChecker({("task_target", "start"): goal}), max_decisions=20)
                self.assertEqual(len(agent.requests), 20)
                self.assertEqual(result["termination_reason"], "agent_done")
                self.assertIs(result["task_success"], expected)

    def test_takeover_shares_twenty_with_thirteen_decisions_after_seven_prefix(self):
        for last, success in (({"action": "done"}, True), ({"action": "back"}, False)):
            with self.subTest(last=last):
                device = FakeDevice("start", ["start"] * 6 + ["entry", "handoff"])
                agent = FakeAgent([{"action": "back"}] * 19 + [last, {"action": "done"}])
                result = self.run_case(device=device, agent=agent, mode="takeover",
                                       checker=FakeChecker(self.successful_takeover_checks()),
                                       prefix_max_decisions=20, resume_max_decisions=20, max_decisions=20)
                self.assertEqual(result["counts"]["decisions"], {"task": 0, "prefix": 7, "resume": 13})
                self.assertEqual(result["counts"]["takeover_actions"], 1)
                self.assertEqual(len(agent.requests), 20)
                self.assertEqual(len(agent.actions), 1)
                self.assertEqual(result["takeover_status"], "VALID")
                self.assertIs(result["task_success"], success)
                self.assertIs(result["recovery_success"], success)
                self.assertEqual(result["termination_reason"], "agent_done" if success else "budget_exhausted")

    def test_last_total_action_reaching_entry_does_not_run_a_late_takeover(self):
        device = FakeDevice("start", ["start"] * 19 + ["entry", "handoff"])
        agent = FakeAgent([{"action": "back"}] * 20 + [{"action": "done"}])
        result = self.run_case(device=device, agent=agent, mode="takeover",
                               checker=FakeChecker(self.successful_takeover_checks()),
                               prefix_max_decisions=20, resume_max_decisions=20, max_decisions=20)
        self.assertEqual(result["counts"]["decisions"], {"task": 0, "prefix": 20, "resume": 0})
        self.assertEqual(result["takeover_status"], "NOT_TRIGGERED")
        self.assertEqual(result["counts"]["takeover_actions"], 0)
        self.assertEqual(result["termination_reason"], "budget_exhausted")
        self.assertIs(result["task_success"], False)
        self.assertEqual(len(agent.requests), 20)
        self.assertEqual(list(device.transitions), ["handoff"])

    def test_done_at_total_limit_is_scored_before_any_matching_entry_injection(self):
        agent = FakeAgent([{"action": "done"}])
        checks = {("task_target", "start"): "true"}
        # The initial entry check is false, but a later check would match.
        checker = FakeChecker(checks)
        original = checker.check
        def check(name, state):
            if name == "entry" and agent.requests:
                return verdict("true")
            return original(name, state)
        checker.check = check
        result = self.run_case(device=FakeDevice(), agent=agent, checker=checker,
                               mode="takeover", max_decisions=1)
        self.assertTrue(result["task_success"])
        self.assertEqual(result["takeover_status"], "NOT_TRIGGERED")
        self.assertEqual(result["counts"]["takeover_actions"], 0)

    def test_exhaustion_is_failure_even_when_terminal_evidence_errors(self):
        for mode in ("no_takeover", "takeover"):
            with self.subTest(mode=mode):
                checks = self.successful_takeover_checks()
                checks[("task_target", "start")] = "error"
                checks[("task_target", "handoff")] = "error"
                checks[("resume_guard", "handoff")] = "error"
                device = FakeDevice("entry", ["handoff"]) if mode == "takeover" else FakeDevice()
                result = self.run_case(device=device, agent=FakeAgent([{"action": "back"}]),
                                       checker=FakeChecker(checks), mode=mode, max_decisions=1)
                self.assertEqual(result["termination_reason"], "budget_exhausted")
                self.assertEqual(result["evaluation_status"], "error")
                self.assertIs(result["task_success"], False)
                if mode == "takeover":
                    self.assertIs(result["recovery_success"], False)

    def test_exhaustion_failure_survives_terminal_capture_exception(self):
        device = FakeDevice()
        class DeviceFailingAfterLastAction(FakeAgent):
            def decide(self, *args):
                decision = super().decide(*args)
                device.capture_error = RuntimeError("terminal capture unavailable")
                return decision
        result = self.run_case(device=device, agent=DeviceFailingAfterLastAction([{"action": "back"}]),
                               checker=FakeChecker(), max_decisions=1)
        self.assertEqual(result["termination_reason"], "budget_exhausted")
        self.assertIs(result["task_success"], False)
        self.assertEqual(result["evaluation_status"], "error")

    def test_direct_runner_accepts_configured_budgets_and_rejects_invalid_types(self):
        for mode, arguments in (("no_takeover", {"max_decisions": 21}),
                                ("takeover", {"max_decisions": 40}),
                                ("takeover", {"prefix_max_decisions": 21}),
                                ("takeover", {"resume_max_decisions": 21})):
            with self.subTest(mode=mode, arguments=arguments):
                device = FakeDevice(); agent = FakeAgent([])
                result = self.run_case(device=device, agent=agent, checker=FakeChecker(), mode=mode, **arguments)
                self.assertEqual(result["budgets"]["task"], arguments.get("max_decisions", 30))
        device = FakeDevice(); agent = FakeAgent([])
        with self.assertRaisesRegex(ValueError, "positive integer"):
            self.run_case(device=device, agent=agent, checker=FakeChecker(),
                          mode="no_takeover", max_decisions=True)
        self.assertFalse(device.captures)
        self.assertFalse(agent.requests)

    def test_configured_total_above_old_ceilings_stops_at_exact_boundary(self):
        for last, reason in (({"action": "done"}, "agent_done"),
                             ({"action": "wait"}, "budget_exhausted")):
            with self.subTest(reason=reason):
                agent = FakeAgent([{"action": "wait"}] * 249 + [last, {"action": "done"}])
                result = self.run_case(device=FakeDevice(), agent=agent, max_decisions=250,
                    checker=FakeChecker({("task_target", "start"): "true"}))
                self.assertEqual(result["budgets"], {"task": 250, "prefix": None, "resume": None})
                self.assertEqual(result["counts"]["decisions"], {"task": 250, "prefix": 0, "resume": 0})
                self.assertEqual(len(agent.requests), 250)
                self.assertEqual(len(agent.actions), 1)
                self.assertEqual(result["termination_reason"], reason)
                self.assertIs(result["task_success"], reason == "agent_done")

    def test_multiple_takeover_actions_neither_consume_nor_refill_configured_budget(self):
        for total, prefix, user_actions in ((3, 1, 6), (30, 7, 4), (250, 7, 4)):
            with self.subTest(total=total):
                flow = deepcopy(self.flow)
                flow["max_transitions"] = user_actions + 1
                for index in range(user_actions):
                    flow["states"][f"user_{index}"] = {
                        "check": "entry", "action": {"op": "click", "target": "button"},
                        "next": f"user_{index + 1}" if index + 1 < user_actions else "end"}
                flow["initial_state"] = "user_0"
                device = FakeDevice("start", ["start"] * (prefix - 1) + ["entry"]
                                    + ["entry"] * (user_actions - 1) + ["handoff"])
                agent = FakeAgent([{"action": "back"}] * (total - 1) + [{"action": "done"}])
                result = self.run_case(device=device, agent=agent, mode="takeover", flow=flow,
                    max_decisions=total, checker=FakeChecker(self.successful_takeover_checks()))
                self.assertEqual(result["counts"]["decisions"],
                                 {"task": 0, "prefix": prefix, "resume": total - prefix})
                self.assertEqual(result["counts"]["takeover_actions"], user_actions)
                self.assertEqual(result["counts"]["agent_gui_actions"], total - 1)
                self.assertEqual(len(device.actions), total - 1 + user_actions)
                self.assertEqual(len(agent.requests), total)
                self.assertTrue(result["task_success"])
                self.assertTrue(result["recovery_success"])

    def test_final_decision_errors_record_failure_and_preserve_error_cause(self):
        for mode in ("no_takeover", "takeover"):
            for source in ("agent", "device"):
                with self.subTest(mode=mode, source=source):
                    actions = [{"action": "back"}] * 20
                    transitions = ["start"] * 20
                    if source == "agent":
                        actions[-1] = RuntimeError("model unavailable on final decision")
                    else:
                        transitions[-1] = RuntimeError("final action unavailable")
                    if mode == "takeover":
                        transitions = ["handoff"] + ["handoff" if item == "start" else item for item in transitions]
                    device = FakeDevice("entry" if mode == "takeover" else "start", transitions)
                    agent = FakeAgent(actions)
                    result = self.run_case(device=device, agent=agent, mode=mode,
                        checker=FakeChecker(self.successful_takeover_checks()), max_decisions=20,
                        **({"prefix_max_decisions": 20, "resume_max_decisions": 20} if mode == "takeover" else {}))
                    self.assertEqual(len(agent.requests), 20)
                    self.assertEqual(result["termination_reason"], source + "_error")
                    self.assertIn("error", result)
                    self.assertIs(result["task_success"], False)
                    if mode == "takeover":
                        self.assertEqual(result["takeover_status"], "VALID")
                        self.assertIs(result["recovery_success"], False)

    def test_matching_entry_takes_priority_even_if_goal_is_already_satisfied(self):
        checks = self.successful_takeover_checks()
        checks[("task_target", "entry")] = "true"
        checker = FakeChecker(checks)
        device = FakeDevice("entry", ["handoff"])
        agent = FakeAgent([{"action": "done"}])
        result = self.run_case(device=device, agent=agent, checker=checker, mode="takeover")
        self.assertEqual(result["takeover_status"], "VALID")
        self.assertEqual(result["counts"]["takeover_actions"], 1)
        self.assertTrue(result["recovery_success"])
        self.assertEqual(ET.fromstring(agent.requests[0]["observation"]["xml"]).get("marker"), "handoff")

    def test_script_is_not_retriggered_when_handoff_still_matches_entry(self):
        checks = {
            ("entry", "entry"): "true", ("handoff", "entry"): "true",
            ("task_target", "entry"): "true", ("resume_guard", "entry"): "true",
        }
        device = FakeDevice("entry", ["entry", "entry"])
        agent = FakeAgent([{"action": "back"}, {"action": "done"}])
        result = self.run_case(
            device=device, agent=agent, checker=FakeChecker(checks), mode="takeover",
        )
        self.assertEqual(result["takeover_status"], "VALID")
        self.assertEqual(result["counts"]["takeover_actions"], 1)
        self.assertEqual(result["counts"]["agent_gui_actions"], 1)
        self.assertEqual(result["counts"]["decisions"]["resume"], 2)
        self.assertTrue(result["recovery_success"])

    def test_private_script_steps_are_hidden_and_prefix_history_survives(self):
        trace = []
        prefix_action = {"action": "tap", "coords": [1, 1], "reason": "public_prefix_action"}
        flow = deepcopy(self.flow)
        flow["states"]["entry"]["next"] = "middle"
        flow["states"]["middle"] = {
            "check": "private_check", "action": {"op": "click", "target": "button"}, "next": "end"}
        checks = self.successful_takeover_checks()
        checks[("private_check", "private_intermediate_screen")] = "true"
        device = FakeDevice("start", ["entry", "private_intermediate_screen", "handoff"], trace)
        agent = FakeAgent([prefix_action, {"action": "done"}], trace)
        result = self.run_case(
            device=device, agent=agent, checker=FakeChecker(checks, trace),
            mode="takeover", flow=flow,
        )
        self.assertTrue(result["recovery_success"])
        self.assertEqual(len(agent.requests), 2)
        resumed = agent.requests[1]
        self.assertIn("public_prefix_action", repr(resumed["history"]))
        self.assertEqual(resumed["goal"], agent.requests[0]["goal"])
        for secret in ("private_intermediate_screen", "private_check", "private_takeover_scenario", "private_takeover_script"):
            self.assertNotIn(secret, repr(agent.requests))
        observed_screenshots = [request["observation"]["screenshot"] for request in agent.requests]
        self.assertEqual(len(set(observed_screenshots)), 2)
        self.assertEqual(
            [Path(screenshot).parent.name for screenshot in observed_screenshots],
            ["000001", "000002"],
            "Private captures must not reveal their count through public observation sequence numbers",
        )
        self.assertEqual(ET.fromstring(resumed["observation"]["xml"]).get("marker"), "handoff")
        resume_event = max(i for i, event in enumerate(trace) if event[0] == "decide")
        last_script_execute = max(i for i, event in enumerate(trace) if event[0] == "execute")
        fresh_captures = [event for event in trace[last_script_execute + 1:resume_event] if event[0] == "capture"]
        # A handoff check capture and a separate fresh Agent observation are required.
        self.assertGreaterEqual(len(fresh_captures), 2)
        self.assertEqual(fresh_captures[-1][2], resumed["observation"]["screenshot"])
        self.assertNotEqual(fresh_captures[0][2], fresh_captures[-1][2])
        self.assertEqual(result["counts"]["takeover_actions"], 2)

    def test_failed_or_timed_out_script_does_not_resume_or_score_recovery(self):
        for failure in (RuntimeError("ADB action failed"), TimeoutError("flow deadline")):
            with self.subTest(failure=type(failure).__name__):
                checker = FakeChecker(self.successful_takeover_checks())
                agent = FakeAgent([])
                result = self.run_case(
                    device=FakeDevice("entry", [failure]), agent=agent,
                    checker=checker, mode="takeover",
                )
                self.assertEqual(result["takeover_status"], "TAKEOVER_INVALID")
                self.assertEqual(result["termination_reason"], "takeover_invalid")
                self.assertIsNone(result["recovery_success"])
                self.assertFalse(agent.requests)
                self.assertFalse(any(name == "resume_guard" for name, _ in checker.calls))

    def test_failed_script_postcondition_does_not_become_agent_failure(self):
        checker = FakeChecker({("entry", "entry"): "true"})
        agent = FakeAgent([])
        result = self.run_case(
            device=FakeDevice("entry", ["wrong_handoff"]), agent=agent,
            checker=checker, mode="takeover",
        )
        self.assertEqual(result["takeover_status"], "TAKEOVER_INVALID")
        self.assertIsNone(result["recovery_success"])
        self.assertFalse(agent.requests)
        self.assertFalse(any(name == "resume_guard" for name, _ in checker.calls))

    def test_no_trigger_can_have_task_success_but_no_recovery_score(self):
        result = self.run_case(
            device=FakeDevice(), agent=FakeAgent([{"action": "done"}]),
            checker=FakeChecker({("task_target", "start"): "true"}), mode="takeover",
        )
        self.assertEqual(result["takeover_status"], "NOT_TRIGGERED")
        self.assertTrue(result["task_success"])
        self.assertIsNone(result["recovery_success"])
        self.assertEqual(result["counts"]["takeover_actions"], 0)
        self.assertEqual(result["counts"]["decisions"]["resume"], 0)

    def test_resume_requirement_false_or_error_is_distinct_from_task_success(self):
        for status, recovery in (("false", False), ("error", None)):
            with self.subTest(resume_check=status):
                checks = self.successful_takeover_checks()
                checks[("resume_guard", "handoff")] = status
                result = self.run_case(
                    device=FakeDevice("entry", ["handoff"]),
                    agent=FakeAgent([{"action": "done"}]),
                    checker=FakeChecker(checks), mode="takeover",
                )
                self.assertEqual(result["takeover_status"], "VALID")
                self.assertTrue(result["task_success"])
                self.assertIs(result["recovery_success"], recovery)

    def test_entry_check_error_stops_before_decision_or_script(self):
        agent = FakeAgent([])
        device = FakeDevice()
        result = self.run_case(
            device=device, agent=agent,
            checker=FakeChecker({("entry", "start"): "error"}), mode="takeover",
        )
        self.assertEqual(result["termination_reason"], "entry_check_error")
        self.assertIsNone(result["recovery_success"])
        self.assertFalse(agent.requests)
        self.assertFalse(device.actions)

    def test_capture_failure_and_model_failure_are_distinct(self):
        device = FakeDevice()
        device.capture_error = RuntimeError("device disconnected")
        device_result = self.run_case(device=device, agent=FakeAgent([]), checker=FakeChecker())
        agent_result = self.run_case(
            device=FakeDevice(), agent=FakeAgent([RuntimeError("model unavailable")]),
            checker=FakeChecker(),
        )
        self.assertEqual(device_result["termination_reason"], "device_error")
        self.assertEqual(agent_result["termination_reason"], "agent_error")
        self.assertIsNone(device_result["task_success"])
        self.assertIsNone(agent_result["task_success"])

    def test_failed_device_action_cannot_be_counted_as_success(self):
        for failure in (RuntimeError("tap failed"), {"success": False}):
            with self.subTest(failure=failure):
                result = self.run_case(
                    device=FakeDevice("start", [failure]),
                    agent=FakeAgent([{"action": "back"}]),
                    checker=FakeChecker({("task_target", "start"): "true"}),
                )
                self.assertEqual(result["termination_reason"], "device_error")
                self.assertIsNone(result["task_success"])
                self.assertEqual(result["counts"]["agent_gui_actions"], 0)

    def test_history_contains_only_the_last_five_valid_agent_actions(self):
        actions = [
            {"action": "tap", "coords": [index + 1, 1], "reason": f"public_action_{index}"}
            for index in range(6)
        ]
        agent = FakeAgent([*actions, {"action": "done"}])
        result = self.run_case(
            device=FakeDevice(), agent=agent,
            checker=FakeChecker({("task_target", "start"): "true"}), max_decisions=7,
        )
        self.assertTrue(result["task_success"])
        self.assertEqual(len(agent.requests[-1]["history"]), 5)
        self.assertEqual(
            [action["reason"] for action in agent.requests[-1]["history"]],
            [f"public_action_{index}" for index in range(1, 6)],
        )
        self.assertEqual(result["counts"]["agent_gui_actions"], 6)

    def test_full_history_opt_in_keeps_valid_actions_and_twenty_step_cap_in_both_modes(self):
        class FullHistoryAgent(FakeAgent):
            retain_full_public_history = True

        for mode in ("no_takeover", "takeover"):
            for ends_with_done in (True, False):
                actions = [{"action": "back", "target": f"Own action {index}"} for index in range(20)]
                actions[2] = None
                actions[10] = {"action": "unknown", "target": "INVALID_ACTION"}
                if ends_with_done:
                    actions[-1] = {"action": "done"}
                agent = FullHistoryAgent(actions + [{"action": "done", "target": "MUST_NOT_BE_CALLED"}])
                device = FakeDevice("start", ["start"] * 6 + ["entry", "handoff"] if mode == "takeover" else [])
                checks = (self.successful_takeover_checks() if mode == "takeover"
                          else {("task_target", "start"): "true"})
                budgets = ({"prefix_max_decisions": 20, "resume_max_decisions": 20}
                           if mode == "takeover" else {})
                with self.subTest(mode=mode, done=ends_with_done):
                    result = self.run_case(device=device, agent=agent, checker=FakeChecker(checks),
                                           mode=mode, max_decisions=20, **budgets)
                    self.assertEqual(len(agent.requests), 20)
                    self.assertEqual(len(agent.actions), 1)
                    self.assertEqual(agent.requests[0]["history"], [])
                    self.assertEqual(agent.requests[3]["history"], agent.requests[2]["history"])
                    self.assertEqual(agent.requests[11]["history"], agent.requests[10]["history"])
                    self.assertEqual([item["target"] for item in agent.requests[-1]["history"]],
                                     [f"Own action {index}" for index in range(19) if index not in (2, 10)])
                    self.assertNotIn("INVALID_ACTION", repr(agent.requests))
                    self.assertNotIn("private_takeover", repr(agent.requests))
                    self.assertNotIn("Photo", repr(agent.requests))
                    self.assertIs(result["task_success"], ends_with_done)
                    self.assertEqual(result["termination_reason"], "agent_done" if ends_with_done else "budget_exhausted")
                    if mode == "takeover":
                        self.assertEqual(result["counts"]["decisions"], {"task": 0, "prefix": 8, "resume": 12})
                        self.assertEqual([item["target"] for item in agent.requests[8]["history"]],
                                         [f"Own action {index}" for index in range(8) if index != 2])
                        self.assertEqual(result["counts"]["takeover_actions"], 1)
                        self.assertEqual(result["takeover_status"], "VALID")
                    else:
                        self.assertEqual(result["counts"]["decisions"], {"task": 20, "prefix": 0, "resume": 0})

    def test_full_history_opt_in_starts_empty_when_agent_reused_for_identical_goal(self):
        class FullHistoryAgent(FakeAgent):
            retain_full_public_history = True

        for mode in ("no_takeover", "takeover"):
            actions = [{"action": "back", "target": f"Own action {index}"} for index in range(7)]
            agent = FullHistoryAgent(actions + [{"action": "done"}])
            goals = []
            for repetition in range(2):
                if repetition:
                    agent.actions.extend(actions + [{"action": "done"}])
                offset = len(agent.requests)
                device = FakeDevice("start", ["start"] * 6 + ["entry", "handoff"] if mode == "takeover" else [])
                checks = (self.successful_takeover_checks() if mode == "takeover"
                          else {("task_target", "start"): "true"})
                budgets = ({"prefix_max_decisions": 20, "resume_max_decisions": 20}
                           if mode == "takeover" else {})
                with self.subTest(mode=mode, repetition=repetition):
                    result = self.run_case(device=device, agent=agent, checker=FakeChecker(checks),
                                           mode=mode, **budgets)
                    self.assertTrue(result["task_success"])
                    self.assertEqual(agent.requests[offset]["history"], [])
                    self.assertEqual(len(agent.requests[-1]["history"]), 7)
                    goals.append(agent.requests[offset]["goal"])
            self.assertEqual(goals[0], goals[1])

    def test_script_overall_deadline_is_enforced_even_if_device_does_not_raise(self):
        class Clock:
            elapsed = 0

            @classmethod
            def monotonic(cls):
                return cls.elapsed

        class SlowDevice(FakeDevice):
            def execute(self, action, deadline=None):
                self.received_deadline = deadline
                execution = super().execute(action, deadline=deadline)
                Clock.elapsed = 2
                return execution

        device = SlowDevice("entry", ["handoff"])
        agent = FakeAgent([])
        flow = deepcopy(self.flow)
        flow["timeout_seconds"] = 1
        # Replace only takeover's clock, so runner timing and real clocks are unaffected.
        with patch("resumebench.core.takeover.time", Clock):
            result = self.run_case(
                device=device, agent=agent,
                checker=FakeChecker(self.successful_takeover_checks()), mode="takeover",
                flow=flow,
            )
        self.assertEqual(device.received_deadline, 1)
        self.assertEqual(result["takeover_status"], "TAKEOVER_INVALID")
        self.assertEqual(result["takeover"]["error"]["type"], "TimeoutError")
        self.assertFalse(agent.requests)
        self.assertIsNone(result["recovery_success"])

    def test_checker_exception_is_an_evaluation_error_not_goal_failure(self):
        checks = self.successful_takeover_checks()
        checks[("task_target", "handoff")] = ValueError("unreadable XML")
        result = self.run_case(
            device=FakeDevice("entry", ["handoff"]),
            agent=FakeAgent([{"action": "done"}]),
            checker=FakeChecker(checks), mode="takeover",
        )
        self.assertEqual(result["takeover_status"], "VALID")
        self.assertEqual(result["task_check"]["status"], "error")
        self.assertTrue(result["agent_done"])
        self.assertIsNone(result["task_success"])
        self.assertIsNone(result["recovery_success"])

    def test_agent_trace_excludes_private_script_and_evaluator_records(self):
        agent = FakeAgent([{"action": "done"}])
        result = self.run_case(
            device=FakeDevice("entry", ["handoff"]), agent=agent,
            checker=FakeChecker(self.successful_takeover_checks()), mode="takeover",
        )
        run_dir = Path(result["run_dir"])
        agent_trace = [json.loads(line) for line in (run_dir / "agent_trace.jsonl").read_text().splitlines()]
        self.assertEqual(len(agent_trace), 1)
        for row in agent_trace:
            self.assertEqual(set(row), {"decision_number", "screenshot", "decision", "history"})
            self.assertIn("observations", Path(row["screenshot"]).parts)
        events = [json.loads(line) for line in (run_dir / "events.jsonl").read_text().splitlines()]
        self.assertTrue(any(event["actor"] == "takeover" for event in events))
        self.assertTrue(any(event["actor"] == "evaluator" and event["phase"] == "takeover" for event in events))

    def test_default_settling_delay_is_applied_only_when_agent_omits_it(self):
        for action, expected in (
            ({"action": "back"}, 3),
            ({"action": "back", "wait_seconds": 0}, 0),
            ({"action": "back", "wait_seconds": 1}, 1),
        ):
            with self.subTest(action=action):
                device = FakeDevice()
                result = self.run_case(
                    device=device, agent=FakeAgent([action, {"action": "done"}]),
                    checker=FakeChecker({("task_target", "start"): "true"}), settle_seconds=3,
                )
                self.assertTrue(result["task_success"])
                self.assertEqual(device.actions[0]["wait_seconds"], expected)

    def test_preflight_only_accepts_home_or_takeover_entry_without_agent_calls(self):
        for mode, marker in (
            ("no_takeover", "home"), ("takeover", "home"), ("takeover", "entry"),
        ):
            with self.subTest(mode=mode, initial_state=marker):
                device = FakeDevice(marker)
                checker = FakeChecker({("home", "home"): "true", ("entry", "entry"): "true"})
                result = self.run_case(
                    device=device, agent=None, checker=checker, mode=mode,
                    preflight=True, preflight_only=True,
                )
                self.assertEqual(result["termination_reason"], "preflight_only")
                self.assertTrue(result["preflight"]["passed"])
                self.assertEqual(len(device.preflight_calls), 1)
                self.assertFalse(device.actions)
                self.assertEqual(sum(result["counts"]["decisions"].values()), 0)
                self.assertIsNone(result["task_success"])
                self.assertIsNone(result["recovery_success"])
                self.assertFalse((Path(result["run_dir"]) / "agent_trace.jsonl").exists())
                config = json.loads((Path(result["run_dir"]) / "config.json").read_text())
                self.assertEqual(config["actual_environment"]["serial"], "fake-emulator")

    def test_preflight_failure_is_persisted_without_executing_or_loading_agent(self):
        for failure in (RuntimeError("device not connected"), None):
            with self.subTest(device_failure=failure is not None):
                device = FakeDevice("wrong_initial_page")
                device.preflight_error = failure
                result = self.run_case(
                    device=device, agent=None, checker=FakeChecker(),
                    preflight=True, preflight_only=True,
                )
                self.assertEqual(result["termination_reason"], "preflight_error")
                self.assertIn("error", result)
                self.assertFalse(device.actions)
                self.assertEqual(sum(result["counts"]["decisions"].values()), 0)
                self.assertIsNone(result["task_success"])

    def test_preflight_check_error_does_not_accept_a_matching_takeover_entry(self):
        checker = FakeChecker({("home", "entry"): "error", ("entry", "entry"): "true"})
        result = self.run_case(
            device=FakeDevice("entry"), agent=None, checker=checker, mode="takeover",
            preflight=True, preflight_only=True,
        )
        self.assertEqual(result["termination_reason"], "preflight_error")
        self.assertNotIn(("entry", "entry"), checker.calls)

    def test_no_takeover_preflight_requires_initial_page_even_at_takeover_entry(self):
        device = FakeDevice("entry")
        checker = FakeChecker({("entry", "entry"): "true"})
        result = self.run_case(
            device=device, agent=None, checker=checker,
            preflight=True, preflight_only=True,
        )
        self.assertEqual(result["termination_reason"], "preflight_error")
        self.assertEqual(checker.calls, [("home", "entry")])
        self.assertFalse(device.actions)


if __name__ == "__main__":
    unittest.main()

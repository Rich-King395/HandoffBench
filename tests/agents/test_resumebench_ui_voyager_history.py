"""Native UI-Voyager memory and task boundaries, using no service or device."""
from copy import deepcopy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from resumebench.agents.ui_voyager import UIVoyagerAgent, native_action_description
from resumebench.models import api_method_ui_voyager as api
from tests.agents.test_resumebench_ui_voyager import completion
from tests.core import test_resumebench_runner as runner_fakes


def native_reply(description, action="system_button", **arguments):
    if action == "system_button":
        arguments.setdefault("button", "Back")
    return completion(action, **arguments).replace("Tap the requested control.", description)


class NativeHistoryFormatTests(unittest.TestCase):
    def test_description_golden_matches_pinned_upstream_priority_and_fallback(self):
        # Golden cases from QwenAgent at 67b65e2be093753ecaa2964f48739339b870813e.
        # Keep these independent of the optional upstream runtime checkout.
        cases = [
            ("<action>Tagged action</action><conclusion>Conclusion</conclusion>\nAction: Plain", "Tagged action"),
            ("<action></action><conclusion>Conclusion</conclusion>\nAction: Plain", "Conclusion"),
            ("<action>\nOpen settings\nthen back\n</action>", "Open settings\nthen back"),
            ("<action>Unclosed first line\nSecond line", "Unclosed first line"),
            ("<conclusion>\nFinish\n</conclusion>", "Finish"),
            ("Thought: reason\nAction: First line\nSecond line", "First line"),
            ("Action:   ", "Action:   "),
            ("Thought only " + "x" * 220, ("Thought only " + "x" * 220)[:200]),
            ("", ""),
        ]
        for response, expected in cases:
            with self.subTest(response=response):
                self.assertEqual(native_action_description(response), expected)

    def test_cleaning_golden_preserves_native_text_not_json(self):
        cases = [
            (r'"Tap\n the\r Search\t field"', "Tap the Search field"),
            (" '  Type\n hello\r\t world  ' ", "Type hello world"),
            (r"C:\folder\file", "C:folderfile"),
            ("' unmatched", "' unmatched"),
            ('""', ""),
            ("中文\u2003摘要", "中文 摘要"),
            ("", ""),
        ]
        for source, expected in cases:
            with self.subTest(source=source):
                self.assertEqual(api._clean_action_text(source), expected)

    def test_window_uses_thirty_actions_and_absolute_numbers(self):
        for count in (0, 1, 5, 30, 31, 45):
            with self.subTest(count=count):
                history = [f"Own action {index}." for index in range(1, count + 1)]
                before = list(history)
                prompt = api._prompt("Public goal", history)
                steps = [line for line in prompt.splitlines() if line.startswith("Step")]
                expected = [f"Step{index}: Own action {index}."
                            for index in range(max(1, count - 29), count + 1)]
                self.assertEqual(steps, expected)
                self.assertEqual(history, before)
                self.assertEqual("Task progress (" in prompt, bool(count))

    def test_prompt_rejects_old_json_or_other_non_native_history(self):
        for history in ([{"action": "tap", "target": "untrusted"}], [None], "text", ("text",)):
            with self.subTest(history=history), self.assertRaises(ValueError):
                api._prompt("Goal", history)


class NativeHistoryAgentTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.screenshot = self.directory / "screenshot.png"
        Image.new("RGB", (100, 200), "white").save(self.screenshot)
        self.observation = {"screenshot": str(self.screenshot), "width": 100, "height": 200,
                            "xml": "PRIVATE_XML", "takeover": "PRIVATE_TAKEOVER"}
        self.agent = UIVoyagerAgent()
        self.agent._configuration = api.UIVoyagerConfiguration()
        self.requests = []
        self.response = native_reply("Own action.")
        context = patch.object(api, "request_action", side_effect=self.request)
        context.start()
        self.addCleanup(context.stop)

    def request(self, image_path, goal, width, height, **kwargs):
        self.requests.append({"goal": goal, "history": deepcopy(kwargs["history"]),
                              "prompt": api._prompt(goal, kwargs["history"])})
        return self.response

    def test_own_history_outlives_runner_five_action_window_and_isolated_inputs(self):
        public_history = []
        for index in range(1, 34):
            self.response = native_reply(f"Own action {index}.")
            action = self.agent.decide(self.observation, "Public goal", public_history)
            public_history.append(dict(action, target="UNTRUSTED_TARGET", xml="PRIVATE_XML",
                                       takeover="PRIVATE_TAKEOVER", check="PRIVATE_CHECK"))
            public_history = public_history[-5:]
        last = self.requests[-1]
        self.assertEqual(last["history"], [f"Own action {index}." for index in range(1, 33)])
        steps = [line for line in last["prompt"].splitlines() if line.startswith("Step")]
        self.assertEqual(steps, [f"Step{index}: Own action {index}." for index in range(3, 33)])
        for marker in ("UNTRUSTED_TARGET", "PRIVATE_XML", "PRIVATE_TAKEOVER", "PRIVATE_CHECK"):
            self.assertNotIn(marker, json.dumps(self.requests))
        audit = json.loads((self.directory / "ui_voyager_coordinates.json").read_text())
        self.assertEqual(audit["history_start_step"], 3)
        self.assertEqual(audit["history_total_actions"], 32)
        self.assertEqual(len(audit["native_history"]), 30)
        self.assertEqual(self.agent.descriptor["history_limit"], 30)
        self.assertNotIn("history_limit", self.agent.descriptor["upstream_differences"])

    def test_invalid_output_never_enters_history_or_consumes_valid_action_number(self):
        self.response = native_reply("First valid action.")
        first = self.agent.decide(self.observation, "Goal", [])
        for raw in (None, "Action: Bogus", native_reply("Rejected action.", "click", coordinate=[1000, 0])):
            self.response = raw
            self.assertIsNone(self.agent.decide(self.observation, "Goal", [first]))
            self.assertEqual(self.requests[-1]["history"], ["First valid action."])
        self.response = native_reply("Second valid action.")
        second = self.agent.decide(self.observation, "Goal", [first])
        self.agent.decide(self.observation, "Goal", [first, second])
        self.assertIn("Step2: Second valid action.", self.requests[-1]["prompt"])
        self.assertNotIn("Step3:", self.requests[-1]["prompt"])

    def test_bare_valid_call_uses_native_raw_response_fallback(self):
        self.response = '<tool_call>{"name":"mobile_use","arguments":{"action":"system_button","button":"Back"}}</tool_call>'
        bare = self.response
        first = self.agent.decide(self.observation, "Goal", [])
        self.response = native_reply("Next action.")
        self.agent.decide(self.observation, "Goal", [first])
        self.assertEqual(self.requests[-1]["history"], [bare[:200]])
        self.assertIn("Step1: " + bare, self.requests[-1]["prompt"])

    def test_task_reset_empty_public_history_and_changed_goal_clear_native_memory(self):
        configuration = self.agent._configuration
        for boundary in ("reset", "empty_history", "changed_goal"):
            with self.subTest(boundary=boundary):
                self.agent.reset()
                self.response = native_reply("Previous task only.")
                first = self.agent.decide(self.observation, "Same goal", [])
                history, goal = [first], "Same goal"
                if boundary == "reset":
                    self.agent.reset()
                elif boundary == "empty_history":
                    history = []
                else:
                    goal = "New goal"
                self.response = native_reply("Fresh task action.")
                self.agent.decide(self.observation, goal, history)
                self.assertEqual(self.requests[-1]["history"], [])
                self.assertNotIn("Previous task only.", self.requests[-1]["prompt"])
                self.assertIs(self.agent._configuration, configuration)


class FakePNGDevice(runner_fakes.FakeDevice):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        png = io.BytesIO()
        Image.new("RGB", (1080, 2400), "white").save(png, format="PNG")
        self.png = png.getvalue()

    def capture(self, *args, **kwargs):
        observation = super().capture(*args, **kwargs)
        Path(observation["screenshot"]).write_bytes(self.png)
        return observation


class NativeHistoryRunnerTests(unittest.TestCase):
    setUp = runner_fakes.RunnerTests.setUp
    run_case = runner_fakes.RunnerTests.run_case

    def test_takeover_keeps_prefix_history_and_next_task_resets_same_goal(self):
        agent = UIVoyagerAgent()
        agent._configuration = api.UIVoyagerConfiguration()
        with patch.object(api, "request_action", side_effect=[native_reply("Prefix own action."),
                native_reply("Finish resumed task.", "terminate", status="success"),
                native_reply("Finish fresh task.", "terminate", status="success")]) as request:
            result = self.run_case(agent=agent, device=FakePNGDevice("start", ["entry", "handoff"]),
                mode="takeover", checker=runner_fakes.FakeChecker(
                    runner_fakes.RunnerTests.successful_takeover_checks()))
            self.assertTrue(result["task_success"])
            self.assertEqual(result["takeover_status"], "VALID")
            self.assertEqual(request.call_args_list[0].kwargs["history"], [])
            self.assertEqual(request.call_args_list[1].kwargs["history"], ["Prefix own action."])
            self.assertEqual(result["counts"]["decisions"], {"task": 0, "prefix": 1, "resume": 1})
            result = self.run_case(agent=agent, device=FakePNGDevice(), checker=runner_fakes.FakeChecker(
                {("task_target", "start"): "true"}))
            self.assertTrue(result["task_success"])
            self.assertEqual(request.call_args_list[2].kwargs["history"], [])

    def test_native_memory_does_not_raise_shared_twenty_decision_budget(self):
        for mode in ("no_takeover", "takeover"):
            with self.subTest(mode=mode):
                agent = UIVoyagerAgent()
                agent._configuration = api.UIVoyagerConfiguration()
                device = (FakePNGDevice("start", ["entry", "handoff"])
                          if mode == "takeover" else FakePNGDevice())
                # An invalid completion consumes one decision but no history step.
                replies = [None] + [native_reply(f"Own action {index}.") for index in range(1, 21)]
                with patch.object(api, "request_action", side_effect=replies) as request:
                    result = self.run_case(agent=agent, device=device, mode=mode,
                        max_decisions=20,
                        checker=runner_fakes.FakeChecker(runner_fakes.RunnerTests.successful_takeover_checks()),
                        **({"prefix_max_decisions": 20, "resume_max_decisions": 20}
                           if mode == "takeover" else {}))
                self.assertEqual(result["termination_reason"], "budget_exhausted")
                self.assertEqual(sum(result["counts"]["decisions"].values()), 20)
                self.assertEqual(request.call_count, 20)
                self.assertEqual(result["counts"]["agent_gui_actions"], 19)
                self.assertEqual(len(result["agent_history"]), 5)
                self.assertEqual(len(request.call_args_list[-1].kwargs["history"]), 18)
                if mode == "takeover":
                    self.assertEqual(result["takeover_status"], "VALID")
                    self.assertEqual(result["counts"]["takeover_actions"], 1)


if __name__ == "__main__":
    unittest.main()

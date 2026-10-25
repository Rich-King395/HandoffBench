"""Native GUI-Owl answer termination stays subject to independent scoring."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from resumebench.agents.gui_owl import GUIOwlAgent, map_mobile_use_action, parse_tool_call
from resumebench.models import api_method_gui_owl as api
from tests.agents.test_resumebench_gui_owl_compatibility import FakePNGDevice, native_reply
from tests.core import test_resumebench_runner as runner_fakes


def answer(text="Done. The requested changes are complete."):
    return native_reply("Finish the task and answer the user.", "answer", text=text)


class GUIOwlAnswerMappingTests(unittest.TestCase):
    def test_native_answer_is_done_and_retains_verbatim_text(self):
        # Upstream text is a string without a minLength; no local content or
        # claimed-success heuristic should change the terminal action.
        for text in ("Done.", "", " \n\t", "Unable to finish.",
                     "完成。\n<tool_call> is literal answer text."):
            with self.subTest(text=text):
                call, _ = parse_tool_call(answer(text))
                self.assertEqual(map_mobile_use_action(call, (1080, 2400)),
                                 {"action": "done", "coords": [], "reason": text})

    def test_answer_requires_exact_schema_and_string_text(self):
        arguments = [{"action": "answer"}]
        arguments.extend({"action": "answer", "text": value}
                         for value in (None, False, 1, [], {}))
        arguments.append({"action": "answer", "text": "Done.", "status": "success"})
        for value in arguments:
            with self.subTest(arguments=value), self.assertRaises(ValueError):
                map_mobile_use_action({"name": "mobile_use", "arguments": value}, (1080, 2400))


class GUIOwlAnswerRunnerTests(unittest.TestCase):
    run_case = runner_fakes.RunnerTests.run_case

    def setUp(self):
        runner_fakes.RunnerTests.setUp(self)
        self.flow["states"]["end"]["timeout_seconds"] = 2

    @staticmethod
    def agent():
        agent = GUIOwlAgent()
        agent._configuration = api.GUIOwlConfiguration()
        return agent

    def test_answer_stops_once_but_never_substitutes_for_goal_evaluation(self):
        for status, success in (("true", True), ("false", False), ("error", None)):
            with self.subTest(status=status):
                device = FakePNGDevice()
                checker = runner_fakes.FakeChecker({("task_target", "start"): status})
                agent = self.agent()
                raw = answer("Success! All goals are complete.")
                with patch.object(api, "request_action", return_value=raw) as request:
                    result = self.run_case(device=device, agent=agent, checker=checker)
                self.assertEqual(request.call_count, 1)
                self.assertEqual(result["termination_reason"], "agent_done")
                self.assertTrue(result["agent_done"])
                self.assertIs(result["task_success"], success)
                self.assertEqual(result["task_check"]["status"], status)
                self.assertEqual(result["evaluation_status"], "error" if status == "error" else "ok")
                self.assertIn(("task_target", "start"), checker.calls)
                self.assertEqual(result["counts"]["decisions"], {"task": 1, "prefix": 0, "resume": 0})
                self.assertEqual(result["counts"]["agent_gui_actions"], 0)
                self.assertEqual(device.actions, [])
                self.assertEqual(agent._context[-1]["output"], raw)
                audits = list(Path(result["run_dir"]).glob("observations/*/gui_owl_coordinates.json"))
                self.assertEqual(len(audits), 1)
                audit = json.loads(audits[0].read_text())
                self.assertTrue(audit["validation"]["valid"])
                self.assertEqual(audit["raw_response"]["arguments"]["action"], "answer")
                self.assertEqual(audit["mapped_decision"]["reason"], "Success! All goals are complete.")

    def test_answer_after_takeover_preserves_own_history_and_requires_recovery_check(self):
        prefix = native_reply("Open the next control.")
        raw = answer()
        device = FakePNGDevice("start", ["entry", "handoff"])
        checker = runner_fakes.FakeChecker(runner_fakes.RunnerTests.successful_takeover_checks())
        agent = self.agent()
        with patch.object(api, "request_action", side_effect=[prefix, raw]) as request:
            result = self.run_case(device=device, agent=agent, checker=checker, mode="takeover")
        self.assertEqual(request.call_count, 2)
        self.assertEqual(result["termination_reason"], "agent_done")
        self.assertEqual(result["takeover_status"], "VALID")
        self.assertTrue(result["task_success"])
        self.assertTrue(result["recovery_success"])
        self.assertIn(("resume_guard", "handoff"), checker.calls)
        self.assertEqual(result["counts"]["decisions"], {"task": 0, "prefix": 1, "resume": 1})
        self.assertEqual(result["counts"]["agent_gui_actions"], 1)
        self.assertEqual(result["counts"]["takeover_actions"], 1)
        self.assertEqual(len(device.actions), 2)
        resumed = request.call_args_list[1]
        self.assertEqual([item["output"] for item in resumed.kwargs["history"]], [prefix])
        self.assertNotEqual(resumed.kwargs["history"][0]["image"].url,
                            resumed.kwargs["current_image"].url)
        messages = api.build_messages(resumed.kwargs["current_image"], resumed.args[1],
                                      resumed.kwargs["history"])
        self.assertNotIn("private_takeover", json.dumps(messages))
        self.assertNotIn("resume_guard", json.dumps(messages))
        self.assertEqual([item["output"] for item in agent._context], [prefix, raw])

    def test_answer_cannot_override_a_false_or_unavailable_recovery_check(self):
        for status, recovery in (("false", False), ("error", None)):
            with self.subTest(resume_check=status):
                checks = runner_fakes.RunnerTests.successful_takeover_checks()
                checks[("resume_guard", "handoff")] = status
                checker = runner_fakes.FakeChecker(checks)
                device = FakePNGDevice("entry", ["handoff"])
                with patch.object(api, "request_action", return_value=answer("Recovery succeeded.")) as request:
                    result = self.run_case(device=device, agent=self.agent(), checker=checker, mode="takeover")
                self.assertEqual(request.call_count, 1)
                self.assertEqual(result["takeover_status"], "VALID")
                self.assertTrue(result["task_success"])
                self.assertIs(result["recovery_success"], recovery)
                self.assertEqual(result["resume_check"]["status"], status)
                self.assertEqual(result["counts"]["agent_gui_actions"], 0)
                self.assertEqual(result["counts"]["takeover_actions"], 1)
                self.assertEqual(result["evaluation_status"], "error" if status == "error" else "ok")

    def test_early_answer_does_not_force_takeover_or_invent_recovery_score(self):
        device = FakePNGDevice()
        checker = runner_fakes.FakeChecker({("task_target", "start"): "true"})
        with patch.object(api, "request_action", return_value=answer()) as request:
            result = self.run_case(device=device, agent=self.agent(), checker=checker, mode="takeover")
        self.assertEqual(request.call_count, 1)
        self.assertTrue(result["task_success"])
        self.assertEqual(result["takeover_status"], "NOT_TRIGGERED")
        self.assertIsNone(result["recovery_success"])
        self.assertEqual(result["counts"]["decisions"], {"task": 0, "prefix": 1, "resume": 0})
        self.assertEqual(result["counts"]["takeover_actions"], 0)
        self.assertFalse(device.actions)
        self.assertNotIn(("resume_guard", "start"), checker.calls)

    def test_answer_at_twentieth_decision_is_accepted_but_never_requests_a_twenty_first(self):
        for mode in ("no_takeover", "takeover"):
            for finish_in_budget in (True, False):
                with self.subTest(mode=mode, finish_in_budget=finish_in_budget):
                    replies = [native_reply(f"Own action {index}.") for index in range(20)]
                    if finish_in_budget:
                        replies[-1] = answer()
                    replies.append(answer("This twenty-first response must not be requested."))
                    device = (FakePNGDevice("start", ["entry", "handoff"])
                              if mode == "takeover" else FakePNGDevice())
                    checks = (runner_fakes.RunnerTests.successful_takeover_checks() if mode == "takeover"
                              else {("task_target", "start"): "true"})
                    options = {"prefix_max_decisions": 20, "resume_max_decisions": 20} if mode == "takeover" else {}
                    with patch.object(api, "request_action", side_effect=replies) as request:
                        result = self.run_case(device=device, agent=self.agent(), mode=mode,
                            max_decisions=20,
                            checker=runner_fakes.FakeChecker(checks), **options)
                    self.assertEqual(request.call_count, 20)
                    self.assertEqual(sum(result["counts"]["decisions"].values()), 20)
                    self.assertEqual(result["termination_reason"],
                                     "agent_done" if finish_in_budget else "budget_exhausted")
                    self.assertIs(result["task_success"], finish_in_budget)
                    self.assertEqual(result["counts"]["agent_gui_actions"], 19 if finish_in_budget else 20)
                    self.assertEqual([item["output"] for item in request.call_args_list[-1].kwargs["history"]],
                                     replies[:19])
                    if mode == "takeover":
                        self.assertEqual(result["takeover_status"], "VALID")
                        self.assertIs(result["recovery_success"], finish_in_budget)
                        self.assertEqual(result["counts"]["takeover_actions"], 1)

    def test_terminate_failure_remains_failure_even_when_goal_check_is_true(self):
        for mode in ("no_takeover", "takeover"):
            with self.subTest(mode=mode):
                device = FakePNGDevice("entry", ["handoff"]) if mode == "takeover" else FakePNGDevice()
                checks = (runner_fakes.RunnerTests.successful_takeover_checks() if mode == "takeover"
                          else {("task_target", "start"): "true"})
                raw = native_reply("Cannot finish this task.", "terminate", status="failure")
                with patch.object(api, "request_action", return_value=raw) as request:
                    result = self.run_case(device=device, agent=self.agent(), mode=mode,
                                          checker=runner_fakes.FakeChecker(checks))
                self.assertEqual(request.call_count, 1)
                self.assertEqual(result["termination_reason"], "agent_failed")
                self.assertEqual(result["task_check"]["status"], "true")
                self.assertFalse(result["task_success"])
                self.assertFalse(result["agent_done"])
                self.assertEqual(result["counts"]["agent_gui_actions"], 0)
                if mode == "takeover":
                    self.assertFalse(result["recovery_success"])


if __name__ == "__main__":
    unittest.main()

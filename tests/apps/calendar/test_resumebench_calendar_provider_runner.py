"""Evaluator-only Calendar evidence scheduling and error semantics, offline."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from resumebench.evaluation.checks import Checker
from resumebench.core.runner import run_task
from tests.core.test_resumebench_runner import FakeAgent, FakeChecker, FakeDevice
from tests.apps.calendar.test_resumebench_calendar_provider_checks import PACKAGE, config, snapshot


class CalendarDevice(FakeDevice):
    adb_path = "fake-adb"
    serial = "fake-calendar-device"

    def capture(self, directory, deadline=None):
        state = super().capture(directory, deadline)
        state["activity"] = [PACKAGE + "/.Main"]
        state["xml"] = state["xml"].replace('<node ', '<node package="' + PACKAGE + '" ')
        return state


class ProviderRunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.task = {"id": 2003, "description": "Create a calendar event.", "visible_contract": "Preserve user edits.",
                     "app": PACKAGE, "rule_key": "goal", "environment": {"width": 1080, "height": 2400},
                     "preparation": {"initial_check": "home", "instructions": "Prepare the initial view."}}
        self.scenario = {"id": "private_scenario", "task_id": 2003, "entry_check": "entry", "flow_id": "private_flow",
                         "prefix_max_decisions": 3, "resume_max_decisions": 3, "resume_checks": ["recovery"]}
        self.flow = {"timeout_seconds": 30, "before_check": "entry", "after_check": "handoff",
                     "initial_state": "entry", "max_transitions": 2,
                     "locators": {"button": {"by": "id", "value": "public_button"}},
                     "states": {"entry": {"check": "entry", "action": {"op": "click", "target": "button"}, "next": "end"},
                                "end": {"check": "handoff", "terminal": True}}}

    def run_case(self, device, agent, **kwargs):
        defaults = {"task": deepcopy(self.task), "mode": "no_takeover", "device": device, "agent": agent,
                    "checker": Checker(config()), "run_dir": Path(self.temp.name) / "run",
                    "max_decisions": 3, "settle_seconds": 0}
        defaults.update(kwargs)
        return run_task(**defaults)

    def test_initial_and_terminal_only_and_goal_recovery_share_one_snapshot(self):
        device = CalendarDevice(transitions=["entry", "handoff"])
        agent = FakeAgent([{"action": "tap", "coords": [1, 2]}, {"action": "done"}])
        queried_states = []

        def read(adb, serial, *, deadline):
            self.assertEqual((adb, serial), (device.adb_path, device.serial))
            self.assertIsInstance(deadline, float)
            queried_states.append(device.state)
            return snapshot([]) if device.state == "start" else snapshot()

        with patch("resumebench.evaluation.apps.calendar_provider.read_calendar_snapshot", side_effect=read) as reader:
            result = self.run_case(device, agent, mode="takeover", scenario=self.scenario,
                                   flow=self.flow, preflight=True)
        self.assertEqual(reader.call_count, 2)
        self.assertEqual(queried_states, ["start", "handoff"])
        self.assertTrue(result["task_success"])
        self.assertTrue(result["recovery_success"])
        self.assertEqual(result["takeover_status"], "VALID")
        self.assertEqual(len(agent.requests), 2)
        for request in agent.requests:
            self.assertNotIn("calendar_provider", request["observation"])
            self.assertNotIn("Private user note", json.dumps(request))
        directory = Path(result["run_dir"])
        saved = list(directory.glob("private/*/calendar_provider.json"))
        self.assertEqual(len(saved), 2)
        self.assertFalse(list(directory.glob("observations/*/calendar_provider.json")))
        events = [json.loads(line) for line in (directory / "events.jsonl").read_text().splitlines()]
        evidence = [event for event in events if event["event"] == "verification_evidence"]
        self.assertEqual([event["phase"] for event in evidence], ["preflight", "resume"])
        self.assertTrue(all(event["actor"] == "evaluator" for event in evidence))
        for event in evidence:
            stored = json.loads((directory / event["data"]["path"]).read_text())
            self.assertEqual(stored["status"], "ok")

    def test_provider_read_error_is_unknown_score_and_persisted_not_device_error(self):
        with patch("resumebench.evaluation.apps.calendar_provider.read_calendar_snapshot",
                   return_value={"status": "error", "reason": "permission_denied", "operations": []}):
            result = self.run_case(CalendarDevice(), FakeAgent([{"action": "done"}]))
        self.assertEqual(result["termination_reason"], "agent_done")
        self.assertEqual(result["evaluation_status"], "error")
        self.assertEqual(result["task_check"]["status"], "error")
        self.assertIsNone(result["task_success"])
        self.assertIsNone(result["recovery_success"])
        saved = next(Path(result["run_dir"]).glob("private/*/calendar_provider.json"))
        self.assertEqual(json.loads(saved.read_text())["reason"], "permission_denied")

    def test_reader_exception_is_private_error_evidence(self):
        with patch("resumebench.evaluation.apps.calendar_provider.read_calendar_snapshot", side_effect=RuntimeError("private internal error")):
            result = self.run_case(CalendarDevice(), FakeAgent([{"action": "done"}]))
        self.assertEqual(result["evaluation_status"], "error")
        self.assertEqual(result["termination_reason"], "agent_done")
        saved = next(Path(result["run_dir"]).glob("private/*/calendar_provider.json"))
        evidence = json.loads(saved.read_text())
        self.assertEqual(evidence["error_type"], "RuntimeError")
        self.assertNotIn("private internal error", json.dumps(evidence))

    def test_failed_initial_provider_prevents_agent_calls(self):
        agent = FakeAgent([])
        with patch("resumebench.evaluation.apps.calendar_provider.read_calendar_snapshot", return_value={"status": "error"}) as reader:
            result = self.run_case(CalendarDevice(), agent, preflight=True)
        self.assertEqual(reader.call_count, 1)
        self.assertEqual(agent.requests, [])
        self.assertEqual(result["termination_reason"], "preflight_error")
        self.assertEqual(result["preflight"]["initial_check"]["status"], "error")
        self.assertEqual(result["evaluation_status"], "error")
        self.assertIsNone(result["task_success"])

    def test_preflight_only_reads_one_snapshot_without_agent(self):
        with patch("resumebench.evaluation.apps.calendar_provider.read_calendar_snapshot", return_value=snapshot([])) as reader:
            result = self.run_case(CalendarDevice(), None, preflight=True, preflight_only=True)
        self.assertEqual(reader.call_count, 1)
        self.assertEqual(result["termination_reason"], "preflight_only")
        self.assertTrue(result["preflight"]["passed"])

    def test_entry_fallback_cannot_bypass_existing_provider_event(self):
        with patch("resumebench.evaluation.apps.calendar_provider.read_calendar_snapshot", return_value=snapshot()) as reader:
            result = self.run_case(CalendarDevice(state="entry"), None, mode="takeover",
                                   scenario=self.scenario, flow=self.flow, preflight=True, preflight_only=True)
        self.assertEqual(reader.call_count, 1)
        self.assertEqual(result["preflight"]["initial_entry_check"]["status"], "true")
        self.assertEqual(result["preflight"]["initial_check"]["provider_status"], "false")
        self.assertFalse(result["preflight"]["passed"])
        self.assertEqual(result["termination_reason"], "preflight_error")

    def test_entry_fallback_accepts_an_empty_provider_without_second_snapshot(self):
        with patch("resumebench.evaluation.apps.calendar_provider.read_calendar_snapshot", return_value=snapshot([])) as reader:
            result = self.run_case(CalendarDevice(state="entry"), None, mode="takeover",
                                   scenario=self.scenario, flow=self.flow, preflight=True, preflight_only=True)
        self.assertEqual(reader.call_count, 1)
        self.assertEqual(result["preflight"]["initial_check"]["status"], "false")
        self.assertEqual(result["preflight"]["initial_check"]["provider_status"], "true")
        self.assertTrue(result["preflight"]["passed"])
        self.assertEqual(result["termination_reason"], "preflight_only")

    def test_entry_fallback_rejects_provider_error_and_missing_provider_status(self):
        class MissingStatusChecker(Checker):
            def check(self, name, state):
                verdict = super().check(name, state)
                verdict.pop("provider_status", None)
                return verdict

        with patch("resumebench.evaluation.apps.calendar_provider.read_calendar_snapshot", return_value=snapshot([])) as reader:
            result = self.run_case(CalendarDevice(state="entry"), None, mode="takeover",
                                   scenario=self.scenario, flow=self.flow, checker=MissingStatusChecker(config()),
                                   preflight=True, preflight_only=True)
        self.assertEqual(reader.call_count, 1)
        self.assertFalse(result["preflight"]["passed"])
        self.assertEqual(result["termination_reason"], "preflight_error")

    def test_entry_fallback_rejects_failed_provider_read(self):
        with patch("resumebench.evaluation.apps.calendar_provider.read_calendar_snapshot", return_value={"status": "error"}) as reader:
            result = self.run_case(CalendarDevice(state="entry"), None, mode="takeover",
                                   scenario=self.scenario, flow=self.flow, preflight=True, preflight_only=True)
        self.assertEqual(reader.call_count, 1)
        self.assertFalse(result["preflight"]["passed"])
        self.assertEqual(result["preflight"]["initial_check"]["provider_status"], "error")
        self.assertEqual(result["termination_reason"], "preflight_error")

    def test_legacy_checker_without_requirements_never_reads_provider(self):
        checker = FakeChecker({("home", "start"): "true", ("goal", "start"): "true"})
        with patch("resumebench.evaluation.apps.calendar_provider.read_calendar_snapshot") as reader:
            result = self.run_case(CalendarDevice(), FakeAgent([{"action": "done"}]), checker=checker, preflight=True)
        reader.assert_not_called()
        self.assertTrue(result["task_success"])
        self.assertFalse(list(Path(result["run_dir"]).glob("private/*/calendar_provider.json")))


if __name__ == "__main__":
    unittest.main()

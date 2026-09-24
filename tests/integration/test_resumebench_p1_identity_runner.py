"""Calendar edit identity and private initial evidence, entirely offline."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from resumebench.evaluation.checks import Checker, CheckConfigError
from resumebench.core.runner import run_task
from scripts.calendar.calendar_reschedule_fixture import DESCRIPTION, ORIGINAL, TARGET, TITLE
from tests.apps.calendar.test_resumebench_calendar_provider_checks import config, snapshot
from tests.apps.calendar.test_resumebench_calendar_provider_runner import CalendarDevice
from tests.core.test_resumebench_runner import FakeAgent


def event_snapshot(*, final=False):
    result = snapshot()
    expected = TARGET if final else ORIGINAL
    result["events"][0].update(title=TITLE, description=DESCRIPTION,
                               dtstart=expected.start_ms, dtend=expected.end_ms)
    result["operations"] = [{"private_provenance": "private-initial-id-canary"}]
    return result


def identity_config():
    result = config()
    result["version"] = 4
    expected = {"title": TITLE, "description": DESCRIPTION, "start_ms": TARGET.start_ms,
                "end_ms": TARGET.end_ms, "timezone": "Asia/Shanghai", "all_day": False,
                "recurring": False, "count": 1}
    result["checks"]["goal"].update(event=deepcopy(expected), preserve_initial_identity=True)
    result["checks"]["recovery"] = deepcopy(result["checks"]["goal"])
    result["checks"]["home"].update(expectation="event", event={**expected,
        "start_ms": ORIGINAL.start_ms, "end_ms": ORIGINAL.end_ms})
    return result


class IdentityCheckerTests(unittest.TestCase):
    def evaluate(self, initial, final=None):
        state = {"calendar_provider": event_snapshot(final=True) if final is None else final}
        if initial is not None:
            state["initial_calendar_provider"] = initial
        return Checker(identity_config()).check("goal", state)

    def test_same_original_record_with_new_times_passes(self):
        result = self.evaluate(event_snapshot())
        self.assertEqual(result["status"], "true")
        condition = next(item for item in result["conditions"] if item["name"] == "same_initial_calendar_and_event")
        self.assertEqual(condition["status"], "true")

    def test_identical_goal_fields_recreated_with_new_event_id_fail(self):
        final = event_snapshot(final=True)
        final["events"][0]["_id"] += 100
        self.assertEqual(self.evaluate(event_snapshot(), final)["status"], "false")

    def test_same_event_number_inside_recreated_calendar_fails(self):
        final = event_snapshot(final=True)
        final["calendars"][0]["_id"] = 9
        final["events"][0]["calendar_id"] = 9
        self.assertEqual(self.evaluate(event_snapshot(), final)["status"], "false")

    def test_valid_identity_does_not_replace_task_field_checks(self):
        for field, value in (("dtend", ORIGINAL.end_ms), ("description", "Removed planning checklist"),
                             ("title", "Wrong event"), ("allDay", 1)):
            final = event_snapshot(final=True)
            final["events"][0][field] = value
            with self.subTest(field=field):
                self.assertEqual(self.evaluate(event_snapshot(), final)["status"], "false")

    def test_missing_failed_wrong_authority_and_malformed_initial_are_errors(self):
        for initial in (None, {}, {"status": "error"}, {"status": "ok", "source_authority": "content://other"}):
            with self.subTest(initial=initial):
                self.assertEqual(self.evaluate(initial)["status"], "error")
        changes = [lambda data: data.update(event_count=2),
                   lambda data: data["events"][0].pop("dtstart"),
                   lambda data: data["events"][0].update(_id=True),
                   lambda data: data["events"][0].update(calendar_id=None),
                   lambda data: data["events"][0].update(deleted=None),
                   lambda data: data["calendars"][0].update(account_name="someone_else"),
                   lambda data: data.update(events=[], event_count=0),
                   lambda data: (data["events"].append({**data["events"][0], "_id": 8}), data.update(event_count=2))]
        for change in changes:
            initial = event_snapshot()
            change(initial)
            with self.subTest(initial=initial):
                self.assertEqual(self.evaluate(initial)["status"], "error")

    def test_orphan_extra_initial_row_is_malformed_instead_of_ignored(self):
        for malformed in ({"calendar_id": 99}, {"calendar_id": None}, {"deleted": 2}):
            initial = event_snapshot()
            initial["events"].append({**initial["events"][0], "_id": 99, **malformed})
            initial["event_count"] = 2
            with self.subTest(malformed=malformed):
                self.assertEqual(self.evaluate(initial)["status"], "error")

    def test_old_version_rejects_flag_and_v4_requires_true_event_rule(self):
        old = identity_config()
        old["version"] = 3
        with self.assertRaises(CheckConfigError):
            Checker(old)
        for value in (False, 1, "true", None):
            invalid = identity_config()
            invalid["checks"]["goal"]["preserve_initial_identity"] = value
            with self.subTest(value=value), self.assertRaises(CheckConfigError):
                Checker(invalid)
        invalid = identity_config()
        invalid["checks"]["goal"].update(expectation="empty")
        invalid["checks"]["goal"].pop("event")
        with self.assertRaises(CheckConfigError):
            Checker(invalid)


class RecordingChecker(Checker):
    def __init__(self):
        super().__init__(identity_config())
        self.seen = []

    def check(self, name, state):
        self.seen.append((name, deepcopy(state)))
        return super().check(name, state)


class InitialEvidenceRunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.run_count = 0
        self.task = {"id": 2006, "description": "Reschedule the existing planning meeting to 15:00–16:00.",
                     "visible_contract": "Keep the title and notes.", "app": "com.google.android.calendar",
                     "rule_key": "goal", "environment": {"width": 1080, "height": 2400},
                     "preparation": {"initial_check": "home", "instructions": "Prepare the original meeting."}}
        self.scenario = {"id": "private_scenario", "task_id": 2006, "entry_check": "entry", "flow_id": "private_flow",
                         "prefix_max_decisions": 3, "resume_max_decisions": 3, "resume_checks": ["recovery"]}
        self.flow = {"timeout_seconds": 30, "before_check": "entry", "after_check": "handoff",
                     "initial_state": "entry", "max_transitions": 2,
                     "locators": {"button": {"by": "id", "value": "public_button"}},
                     "states": {"entry": {"check": "entry", "action": {"op": "click", "target": "button"}, "next": "end"},
                                "end": {"check": "handoff", "terminal": True}}}

    def run_case(self, device, agent, checker=None, **kwargs):
        self.run_count += 1
        options = {"task": self.task, "mode": "no_takeover", "device": device, "agent": agent,
                   "checker": checker or RecordingChecker(), "run_dir": Path(self.temp.name) / str(self.run_count),
                   "max_decisions": 3, "settle_seconds": 0, "preflight": True}
        options.update(kwargs)
        return run_task(**options)

    def test_binding_is_private_and_only_initial_terminal_snapshots_are_collected(self):
        device = CalendarDevice(transitions=["entry", "handoff"])
        agent = FakeAgent([{"action": "tap", "coords": [1, 2]}, {"action": "done"}])
        checker = RecordingChecker()
        with patch("resumebench.evaluation.apps.calendar_provider.read_calendar_snapshot",
                   side_effect=[event_snapshot(), event_snapshot(final=True)]) as reader:
            result = self.run_case(device, agent, checker, mode="takeover", scenario=self.scenario, flow=self.flow)
        self.assertEqual(reader.call_count, 2)
        self.assertTrue(result["task_success"])
        self.assertTrue(result["recovery_success"])
        self.assertEqual(result["takeover_status"], "VALID")
        self.assertEqual(len(agent.requests), 2)
        for request in agent.requests:
            serialized = json.dumps(request)
            for forbidden in ("calendar_provider", "private-initial-id-canary", "initial_evidence", "private_flow"):
                self.assertNotIn(forbidden, serialized)
        terminal_states = []
        for name, state in checker.seen:
            if name in ("entry", "handoff"):
                self.assertNotIn("calendar_provider", state)
                self.assertNotIn("initial_calendar_provider", state)
            if name in ("goal", "recovery"):
                terminal_states.append(state)
                self.assertEqual(state["initial_calendar_provider"]["events"][0]["dtstart"], ORIGINAL.start_ms)
                self.assertEqual(state["calendar_provider"]["events"][0]["dtstart"], TARGET.start_ms)
        self.assertEqual(len(terminal_states), 2)
        self.assertEqual(terminal_states[0]["calendar_provider"], terminal_states[1]["calendar_provider"])
        directory = Path(result["run_dir"])
        self.assertEqual(len(list(directory.glob("private/*/calendar_provider.json"))), 2)
        self.assertFalse(list(directory.glob("observations/*/*provider*")))
        agent_trace = (directory / "agent_trace.jsonl").read_text()
        self.assertNotIn("private-initial-id-canary", agent_trace)
        self.assertNotIn("initial_calendar_provider", agent_trace)

    def test_runner_fails_recreated_record_despite_matching_goal_values(self):
        final = event_snapshot(final=True)
        final["events"][0]["_id"] = 999
        with patch("resumebench.evaluation.apps.calendar_provider.read_calendar_snapshot", side_effect=[event_snapshot(), final]):
            result = self.run_case(CalendarDevice(), FakeAgent([{"action": "done"}]))
        self.assertEqual(result["termination_reason"], "agent_done")
        self.assertEqual(result["evaluation_status"], "ok")
        self.assertFalse(result["task_success"])

    def test_without_preflight_there_is_no_implicit_initial_identity(self):
        with patch("resumebench.evaluation.apps.calendar_provider.read_calendar_snapshot", return_value=event_snapshot(final=True)) as reader:
            result = self.run_case(CalendarDevice(), FakeAgent([{"action": "done"}]), preflight=False)
        self.assertEqual(reader.call_count, 1)
        self.assertEqual(result["termination_reason"], "agent_done")
        self.assertEqual(result["evaluation_status"], "error")
        self.assertIsNone(result["task_success"])
        self.assertIn("initial_calendar_identity", result["task_check"]["reason"])

    def test_failed_initial_evidence_stops_before_any_agent_decision(self):
        agent = FakeAgent([])
        with patch("resumebench.evaluation.apps.calendar_provider.read_calendar_snapshot", return_value={"status": "error"}) as reader:
            result = self.run_case(CalendarDevice(), agent)
        self.assertEqual(reader.call_count, 1)
        self.assertEqual(agent.requests, [])
        self.assertEqual(result["termination_reason"], "preflight_error")
        self.assertIsNone(result["task_success"])

    def test_mutating_reader_object_after_preflight_does_not_rebind_identity(self):
        initial = event_snapshot()
        device = CalendarDevice()

        def read(*args, **kwargs):
            if len(agent.requests) == 0:
                return initial
            initial["events"][0]["_id"] = 999  # Reader-owned object reused/mutated later.
            final = event_snapshot(final=True)
            final["events"][0]["_id"] = 999
            return final

        agent = FakeAgent([{"action": "done"}])
        with patch("resumebench.evaluation.apps.calendar_provider.read_calendar_snapshot", side_effect=read):
            result = self.run_case(device, agent)
        self.assertFalse(result["task_success"])

    def test_entry_started_preflight_fallback_does_not_pass_private_binding_to_ui_checks(self):
        checker = RecordingChecker()
        with patch("resumebench.evaluation.apps.calendar_provider.read_calendar_snapshot", return_value=event_snapshot()):
            result = self.run_case(CalendarDevice(state="entry"), None, checker, mode="takeover",
                                   scenario=self.scenario, flow=self.flow, preflight_only=True)
        self.assertEqual(result["termination_reason"], "preflight_only")
        for name, state in checker.seen:
            if name == "entry":
                self.assertNotIn("calendar_provider", state)
                self.assertNotIn("initial_calendar_provider", state)


if __name__ == "__main__":
    unittest.main()

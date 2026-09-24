"""A user's saved note is authorized only by a completed valid takeover."""
from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest

from resumebench.core.runner import run_task
from resumebench.core.user_effects import UserEffectConfigError, validate_user_effects
from tests.core.test_resumebench_runner import FakeAgent, FakeChecker, FakeDevice


NOTE = "Private saved user note"


def contract():
    goal = {"source": "android_calendar", "package": "fake.calendar", "expectation": "event_transition",
            "initial_events": {"A": {"title": "Cancelled event"}, "B": {"title": "Kept event"}},
            "transitions": {"A": {"state": "deleted", "deleted_form": "absent_or_tombstone"},
                "B": {"state": "kept", "description": {"policy": "initial_or_valid_takeover",
                    "effect_id": "note", "allowed_value": NOTE}}}}
    resume = deepcopy(goal)
    resume["transitions"]["B"]["description"] = {"kind": "exact", "value": NOTE}
    rules = {"goal": goal, "resume": resume, "handoff": {"package": "fake.calendar", "conditions": [
        {"name": "saved_title", "equals": {"text": "Kept event"}, "exactly": 1},
        {"name": "saved_note", "equals": {"text": NOTE}, "exactly": 1}]}}
    task = {"id": 2010, "app": "fake.calendar", "rule_key": "goal", "description": "Delete the cancelled event.",
            "visible_contract": "Preserve the other event and any saved user edits.",
            "environment": {"width": 1080, "height": 2400},
            "preparation": {"initial_check": "home", "instructions": "Prepare both events."}}
    scenario = {"id": "private_scenario", "task_id": 2010, "flow_id": "private_flow",
        "entry_check": "entry", "prefix_max_decisions": 2, "resume_max_decisions": 2,
        "resume_checks": ["resume"], "user_effects": {"note": {"source": "android_calendar", "target": "B",
            "field": "description", "value": NOTE, "evidence_check": "handoff"}}}
    flow = {"timeout_seconds": 1, "before_check": "entry", "after_check": "handoff",
        "initial_state": "entry", "max_transitions": 1,
        "locators": {"save": {"by": "accessibility_id", "value": "Save"}},
        "states": {"entry": {"check": "entry", "action": {"op": "click", "target": "save"}, "next": "end"},
                   "end": {"check": "handoff", "terminal": True, "timeout_seconds": 0.01}}}
    return task, scenario, flow, rules


class EffectChecker(FakeChecker):
    def __init__(self, rules):
        super().__init__({("entry", "entry"): "true", ("handoff", "handoff"): "true",
            ("goal", "handoff"): "true", ("resume", "handoff"): "true", ("goal", "start"): "true"})
        self.config = {"version": 5, "checks": rules}
        self.states = []

    def check(self, name, state):
        self.states.append((name, deepcopy(state)))
        return super().check(name, state)


class UserEffectsTests(unittest.TestCase):
    def setUp(self):
        self.task, self.scenario, self.flow, self.rules = contract()
        self.checker = EffectChecker(self.rules)

    def validate(self):
        return validate_user_effects(self.scenario, self.task, self.flow, self.checker)

    def test_normalized_copy_contains_only_authorized_value(self):
        effect = self.validate()
        self.assertEqual(effect, {"note": {"source": "android_calendar", "target": "B",
                                           "field": "description", "value": NOTE}})
        effect["note"]["value"] = "changed"
        self.assertEqual(self.scenario["user_effects"]["note"]["value"], NOTE)

    def test_unknown_scope_values_and_missing_proof_rejected(self):
        for key, value in (("source", "android_contacts"), ("target", "A"), ("field", "deleted"),
                           ("value", "different"), ("evidence_check", "entry"), ("field", "_id")):
            with self.subTest(key=key, value=value):
                saved = deepcopy(self.scenario)
                self.scenario["user_effects"]["note"][key] = value
                with self.assertRaises(UserEffectConfigError): self.validate()
                self.scenario = saved

    def test_optional_or_absent_note_is_not_valid_handoff_proof(self):
        original = deepcopy(self.rules["handoff"])
        for condition in ({"name": "note_absent", "equals": {"text": NOTE}, "exactly": 0},
                          {"name": "optional", "any_of": [{"name": "note", "equals": {"text": NOTE}},
                                                           {"name": "else", "equals": {"text": "unrelated"}}]}):
            self.rules["handoff"]["conditions"][-1] = condition
            with self.assertRaises(UserEffectConfigError): self.validate()
            self.rules["handoff"] = deepcopy(original)

    def test_resume_cannot_relax_identity_or_note_requirements(self):
        self.rules["resume"]["initial_events"]["B"]["title"] = "Different object"
        with self.assertRaises(UserEffectConfigError): self.validate()

    def test_empty_effects_and_duplicate_target_rejected(self):
        self.scenario["user_effects"] = {}
        with self.assertRaises(UserEffectConfigError): self.validate()

    def run_episode(self, *, mode="takeover", state="entry", transitions=("handoff",), replay=False):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / "run"
        device = FakeDevice(state=state, transitions=transitions)
        agent = FakeAgent([{"action": "done", "coords": []}]) if not replay else None
        options = {"scenario": self.scenario, "flow": self.flow} if mode == "takeover" else {}
        result = run_task(task=self.task, mode=mode, device=device, agent=agent, checker=self.checker,
                          run_dir=path, max_decisions=2, settle_seconds=0, takeover_only=replay, **options)
        events = [json.loads(line) for line in (path / "events.jsonl").read_text().splitlines()]
        return result, agent, events

    def test_valid_flow_activates_private_effect_only_for_terminal_checks(self):
        result, agent, events = self.run_episode()
        self.assertTrue(result["recovery_success"])
        expected = self.validate()
        for name, state in self.checker.states:
            if name in ("goal", "resume"):
                self.assertEqual(state["active_user_effects"], expected)
            else:
                self.assertNotIn("active_user_effects", state)
        self.assertNotIn(NOTE, json.dumps(agent.requests))
        self.assertNotIn("active_user_effects", json.dumps(agent.requests))
        self.assertEqual(len([e for e in events if e["event"] == "user_effects_activated"]), 1)

    def test_normal_and_not_triggered_have_no_effect_authorization(self):
        for mode in ("no_takeover", "takeover"):
            with self.subTest(mode=mode):
                self.checker = EffectChecker(self.rules)
                result, _, events = self.run_episode(mode=mode, state="start", transitions=())
                self.assertTrue(result["task_success"])
                terminal = [s for name, s in self.checker.states if name == "goal"]
                self.assertEqual(terminal[0]["active_user_effects"], {})
                self.assertFalse(any(e["event"] == "user_effects_activated" for e in events))

    def test_partial_failed_flow_never_activates_effects(self):
        result, agent, events = self.run_episode(transitions=(RuntimeError("save failed"),))
        self.assertEqual(result["takeover_status"], "TAKEOVER_INVALID")
        self.assertFalse(agent.requests)
        self.assertFalse(any(e["event"] == "user_effects_activated" for e in events))

    def test_replay_is_not_an_agent_or_recovery_success(self):
        result, _, events = self.run_episode(replay=True)
        self.assertEqual(result["takeover_status"], "VALID")
        self.assertIsNone(result["task_success"])
        self.assertIsNone(result["recovery_success"])
        self.assertFalse(any(e["actor"] == "agent" for e in events))


if __name__ == "__main__":
    unittest.main()

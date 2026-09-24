"""Versioned multi-object checks and effect declarations cross real loaders."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from resumebench.evaluation.checks import Checker, CheckConfigError
from resumebench.core.config import ConfigError, load_suite, _ui_check_reference
from tests.apps.calendar.test_resumebench_calendar_transition_checks import (
    NOTE, SPECS, goal_rule, initial_rule, original_snapshot, final_state, effect,
)
from tests.apps.contacts.test_resumebench_contacts_set import rule as contacts_rule, snapshot as contacts_snapshot


class V5CheckerTests(unittest.TestCase):
    def test_version_gate_and_private_evidence_dispatch(self):
        rules = {"calendar_initial": initial_rule(), "calendar_goal": goal_rule(),
                 "contacts_initial": contacts_rule(goal=False), "contacts_goal": contacts_rule()}
        with self.assertRaises(CheckConfigError): Checker({"version": 4, "checks": rules})
        checker = Checker({"version": 5, "checks": rules})
        self.assertEqual(checker.required_evidence(rules), {"android_calendar", "android_contacts"})
        for name in rules:
            with self.subTest(name=name), self.assertRaises(ConfigError):
                _ui_check_reference(name, checker, "takeover entry")
        self.assertEqual(checker.check("calendar_initial", {"calendar_provider": original_snapshot()})["status"], "true")
        self.assertEqual(checker.check("calendar_goal", final_state(note=NOTE, effects=effect()))["status"], "true")
        self.assertEqual(checker.check("calendar_goal", final_state(note=NOTE))["status"], "false")
        self.assertEqual(checker.check("contacts_goal", {"contacts_provider": contacts_snapshot(alex_starred=1),
            "initial_contacts_provider": contacts_snapshot()})["status"], "true")
        self.assertEqual(checker.check("contacts_goal", {"contacts_provider": contacts_snapshot(alex_starred=1)})["status"], "error")

    def test_missing_private_state_cannot_be_replaced_by_ui(self):
        checker = Checker({"version": 5, "checks": {"goal": goal_rule()}})
        result = checker.check("goal", {"xml": "<hierarchy><node text='Done'/></hierarchy>",
                                        "active_user_effects": effect()})
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["provider_status"], "error")


class V5SuiteEffectTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        package = "com.google.android.calendar"
        def ui(conditions):
            return {"activity": package + "/.AllInOneActivity", "package": package, "conditions": conditions}
        self.rules = {"initial": initial_rule(), "goal": goal_rule(), "resume": goal_rule(),
            "entry": ui([{"name": "entry", "equals": {"text": SPECS["A"]["title"]}}]),
            "handoff": ui([{"name": "B", "equals": {"text": SPECS["B"]["title"]}, "exactly": 1},
                           {"name": "note", "equals": {"text": NOTE}, "exactly": 1}])}
        self.rules["resume"]["transitions"]["B"]["description"] = {"kind": "exact", "value": NOTE}
        self.task = {"id": 2010, "description": "Delete the cancelled event.", "app": package,
                     "rule_key": "goal", "visible_contract": "Keep the other event and user edits.",
                     "environment": {"width": 1080, "height": 2400},
                     "preparation": {"initial_check": "initial", "instructions": "Prepare two local events."}}
        self.scenario = {"id": "note", "entry_id": "entry", "flow_id": "note", "prefix_max_decisions": 20,
            "resume_max_decisions": 20, "resume_checks": ["resume"], "user_effects": {"calendar_review_note": {
                **effect()["calendar_review_note"], "evidence_check": "handoff"}}}
        self.flow = {"timeout_seconds": 30, "before_check": "entry", "after_check": "handoff",
            "initial_state": "entry", "max_transitions": 1, "states": {
                "entry": {"check": "entry", "action": {"op": "click", "target": "save"}, "next": "handoff"},
                "handoff": {"check": "handoff", "terminal": True}}}

    def load(self, mode="takeover"):
        files = {"tasks.json": {"version": 1, "checks_file": "checks.json", "tasks": [self.task]},
            "checks.json": {"version": 5, "checks": self.rules},
            "locators.json": {"version": 1, "locators": {"save": {"by": "accessibility_id", "value": "Save"}}},
            "flows.json": {"version": 2, "locators_file": "locators.json", "flows": {"note": self.flow}},
            "scenarios.yaml": {"version": 2, "flows_file": "flows.json", "entries": {
                "entry": {"task_id": 2010, "check": "entry"}}, "scenarios": [self.scenario]}}
        for name, value in files.items(): (self.path / name).write_text(json.dumps(value))
        return load_suite(self.path / "tasks.json", mode=mode,
                          **({"scenario_id": "note"} if mode == "takeover" else {}))

    def test_both_modes_use_same_task_and_goal(self):
        normal, takeover = self.load("no_takeover"), self.load()
        self.assertEqual(normal["tasks"], takeover["tasks"])
        self.assertEqual(normal["checks"].config, takeover["checks"].config)
        self.assertIsNone(normal["scenario"])
        self.assertIn("user_effects", takeover["scenario"])

    def test_invalid_scope_rejected_before_device_or_model(self):
        for field, value in (("target", "A"), ("field", "dtstart"), ("evidence_check", "entry")):
            with self.subTest(field=field):
                original = deepcopy(self.scenario)
                self.scenario["user_effects"]["calendar_review_note"][field] = value
                with self.assertRaises(ConfigError): self.load()
                self.scenario = original

    def test_resume_note_and_handoff_proof_cannot_be_omitted(self):
        self.rules["handoff"]["conditions"].pop()
        with self.assertRaises(ConfigError): self.load()

    def test_initial_calendar_binding_mismatch_rejected_in_both_modes(self):
        self.rules["initial"]["events"]["B"]["title"] = "Another original event"
        for mode in ("no_takeover", "takeover"):
            with self.subTest(mode=mode), self.assertRaisesRegex(ConfigError, "exact initial"):
                self.load(mode)

    def test_initial_contact_binding_mismatch_rejected_without_scenarios(self):
        self.rules = {"initial": contacts_rule(goal=False), "goal": contacts_rule()}
        self.task["app"] = "com.android.contacts"
        self.rules["initial"]["contacts"]["alex"]["phone"] = "2025550100"
        with self.assertRaisesRegex(ConfigError, "exact initial contacts"):
            self.load("no_takeover")


if __name__ == "__main__":
    unittest.main()

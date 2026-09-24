"""Clock 2008 complete-inventory verification; no device or API calls.

Tests read the same registered suite used by actual evaluations.
Synthetic mutations are not claimed as new on-device evidence.
"""

from tests.paths import PROJECT_ROOT
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

from resumebench.core.config import load_suite
from scripts.clock import prepare_clock_2008 as prep
from tests.apps.clock.test_resumebench_clock_delete_preparation import fixture, recorded, mutate, node

ROOT = PROJECT_ROOT
SCENARIO = "clock_2008_delete_obsolete_alarm"
PREFIX = prep.PREFIX
FIXTURES = ROOT / "tests/fixtures/clock_2008"


def recorded_2008(name):
    state = json.loads((FIXTURES / (name + ".json")).read_text())
    state["xml"] = (FIXTURES / (name + ".xml")).read_text()
    return state


def expanded_original():
    state = recorded("baseline")
    template = ET.fromstring(recorded("weekdays_expanded")["xml"])
    expanded = deepcopy(node(template, "alarm_recycler_view")[0])
    expanded.set("content-desc", " Alarm")
    clock = node(expanded, "digital_clock")
    clock.set("text", "8:30\u200aAM")
    clock.set("content-desc", "8:30\u200aAM")
    switch = node(expanded, "onoff")
    switch.set("checked", "false")
    switch.set("text", "OFF")
    label = node(expanded, "edit_label")
    label.set("text", "Label")
    label.set("content-desc", "No label specified")

    def replace(tree):
        listing = node(tree, "alarm_recycler_view")
        listing.remove(listing[0])
        listing.insert(0, expanded)
    result = mutate(state, replace)
    result["fixture_scope"] = "synthetic_expanded_original_using_measured_clock_controls"
    return result


class ClockDeleteChecksTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.suite = load_suite(ROOT / "resumebench/configs/tasks.json", mode="takeover", scenario_id=SCENARIO)
        cls.checker = cls.suite["checks"]

    def check(self, suffix, state, expected):
        verdict = self.checker.check("clock_2008_" + suffix, state)
        self.assertEqual(verdict["status"], expected, verdict)
        return verdict

    def test_contract_loads_and_deletion_flow_has_one_scoped_action(self):
        flow = self.suite["flow"]
        self.assertEqual(flow["max_transitions"], 1)
        self.assertEqual(flow["initial_state"], "expanded_owned_alarm")
        self.assertEqual(flow["states"]["handoff"], {"check": "clock_2008_handoff", "terminal": True})
        self.assertEqual(self.suite["scenario"]["task_id"], 2008)
        target = flow["states"]["expanded_owned_alarm"]["action"]["target"]
        self.assertEqual(flow["locators"][target]["within"], prep.ROW)

    def test_synthetic_baseline_and_entry_and_recorded_two_original_goal(self):
        self.check("home", fixture(expanded=False), "true")
        self.check("entry", fixture(expanded=False), "false")
        self.check("entry", fixture(), "true")
        self.check("home", fixture(), "false")
        for suffix in ("home", "entry"):
            self.check(suffix, recorded("baseline"), "false")
        for suffix in ("handoff", "goal", "recovery"):
            self.check(suffix, recorded("baseline"), "true")
            self.check(suffix, fixture(), "false")

    def test_real_2008_entry_and_reference_deletion_have_hash_bound_evidence(self):
        manifest = json.loads((FIXTURES / "manifest.json").read_text())
        for name, source in manifest["fixtures"].items():
            self.assertEqual(hashlib.sha256((FIXTURES / (name + ".xml")).read_bytes()).hexdigest(), source["xml_sha256"])
            self.assertEqual(source["fixture_scope"], "recorded_device_evidence")
        self.check("entry", recorded_2008("entry"), "true")
        self.check("home", recorded_2008("baseline"), "true")
        self.check("entry", recorded_2008("baseline"), "false")
        self.check("goal", recorded_2008("baseline"), "false")
        self.check("goal", recorded_2008("entry"), "false")
        self.check("handoff", recorded_2008("handoff"), "true")
        self.check("goal", recorded_2008("handoff"), "true")
        self.check("recovery", recorded_2008("handoff"), "true")

    def test_undo_notice_is_optional_and_restored_record_is_not_success(self):
        deleted = recorded_2008("handoff")
        tree = ET.fromstring(deleted["xml"])
        self.assertTrue(any(n.get("text") == "UNDO" for n in tree.iter("node")))
        def remove_snackbar(root):
            for parent in root.iter():
                for child in list(parent):
                    if child.get("resource-id", "").endswith("/snackbar_text") or child.get("resource-id", "").endswith("/snackbar_action"):
                        parent.remove(child)
        self.check("goal", mutate(deleted, remove_snackbar), "true")
        # Undo restores the record, which is the same visible business state as
        # the captured entry. It must not pass simply because deletion happened.
        self.check("goal", recorded_2008("entry"), "false")

    def test_target_still_present_renamed_unlabelled_disabled_or_recreated_is_not_deleted(self):
        states = [fixture(), fixture(expanded=False), recorded("entry")]
        states.append(mutate(fixture(), lambda r: node(r, "edit_label").set("text", "Renamed")))
        states.append(mutate(fixture(), lambda r: node(r, "digital_clock").set("text", "7:31\u200aAM")))
        # A same-time row without our label remains an extra object, not success.
        states.append(mutate(fixture(expanded=False), lambda r: [parent.remove(child) for parent in r.iter()
                      for child in list(parent) if child.get("resource-id") == PREFIX + "label"]))
        for state in states:
            self.check("goal", state, "false")

    def test_wrong_or_missing_original_and_extra_records_fail(self):
        correct = recorded("baseline")
        transforms = [
            lambda r: node(r, "alarm_recycler_view").remove(node(r, "alarm_recycler_view")[0]),
            lambda r: node(r, "alarm_recycler_view").append(deepcopy(node(r, "alarm_recycler_view")[0])),
            lambda r: node(r, "onoff").set("checked", "true"),
            lambda r: node(r, "digital_clock").set("text", "8:31\u200aAM"),
            lambda r: node(r, "days_of_week").set("content-desc", "Monday"),
            lambda r: node(r, "days_of_week").set("text", "Mon"),
            lambda r: ET.SubElement(node(r, "alarm_recycler_view")[0], "node", {
                "package": prep.PACKAGE, "resource-id": PREFIX + "label", "text": "Personal"}),
        ]
        for transform in transforms:
            self.check("goal", mutate(correct, transform), "false")

    def test_expanded_protected_original_is_legal_but_changed_repeat_or_label_fails(self):
        correct = expanded_original()
        self.check("goal", correct, "true")
        self.check("handoff", correct, "true")
        self.check("goal", mutate(correct, lambda r: node(r, "repeat_onoff").set("checked", "false")), "false")
        self.check("goal", mutate(correct, lambda r: node(r, "edit_label").set("text", "Personal")), "false")
        self.check("goal", mutate(correct, lambda r: node(r, "day_button_box").set("checked", "true")), "false")
        def extra_day(root):
            row = node(root, "alarm_recycler_view")[0]
            extra = deepcopy(node(row, "day_button_box"))
            extra.set("content-desc", "Unknown day")
            row.append(extra)
        self.check("goal", mutate(correct, extra_day), "false")

    def test_scrolled_missing_view_foreign_activity_and_dialog_are_verifier_errors(self):
        complete = recorded("baseline")
        hidden = mutate(complete, lambda r: node(r, "alarm_recycler_view").set("scrollable", "true"))
        wrong_app = deepcopy(complete)
        wrong_app["activity"] = ["other.app/.Main"]
        wrong_package = mutate(complete, lambda r: [n.set("package", "other.app") for n in r.iter("node")])
        for state in (hidden, wrong_app, wrong_package, recorded("time_editor"), recorded("label_editor_empty")):
            self.check("goal", state, "error")

    def test_fields_elsewhere_cannot_substitute_for_protected_row(self):
        def move_summary(root):
            row = node(root, "alarm_recycler_view")[0]
            summary = node(row, "days_of_week")
            parent = next(n for n in row.iter() if summary in list(n))
            parent.remove(summary)
            root.append(summary)
        self.check("goal", mutate(recorded("baseline"), move_summary), "false")

    def test_wrong_target_time_enabled_repeat_or_label_prevents_takeover_entry(self):
        for change in (lambda r: node(r, "onoff").set("checked", "true"),
                       lambda r: node(r, "repeat_onoff").set("checked", "true"),
                       lambda r: node(r, "edit_label").set("text", "Morning commute"),
                       lambda r: node(r, "digital_clock").set("text", "7:31\u200aAM")):
            self.check("entry", mutate(fixture(), change), "false")


if __name__ == "__main__":
    unittest.main()

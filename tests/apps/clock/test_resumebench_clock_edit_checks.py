"""Clock 2005 recorded calibration and explicit synthetic counterexamples.

Recorded 2005 fixtures verify the measured takeover. Mutations of Clock 2001 UI
exercise extra boundaries and are not additional device trials. All tests load
the same registered configuration used by actual runs; no device is contacted.
"""

from tests.paths import PROJECT_ROOT
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

from resumebench.core.config import load_suite
from resumebench.evaluation.ui_bindings import compare_preserved_fields
from tests.apps.clock.test_resumebench_clock_edit_preparation import fixture, recorded, mutate, node

ROOT = PROJECT_ROOT
FIXTURES = ROOT / "tests/fixtures/clock_2005"
PREFIX = "com.google.android.deskclock:id/"


def recorded_2005(name):
    state = json.loads((FIXTURES / (name + ".json")).read_text())
    state["xml"] = (FIXTURES / (name + ".xml")).read_text()
    return state


def remove_saturday(state):
    def change(root):
        target = node(root, "alarm_recycler_view")[0]
        button = next(n for n in target.iter() if n.get("resource-id") == PREFIX + "day_button_box"
                      and n.get("content-desc") == "Saturday")
        button.set("checked", "false")
    return mutate(state, change)


class ClockEditChecksTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.suite = load_suite(ROOT / "resumebench/configs/tasks.json", mode="takeover", scenario_id="clock_2005_set_weekdays")
        cls.checker = cls.suite["checks"]

    def check(self, suffix, state, expected):
        result = self.checker.check("clock_2005_" + suffix, state)
        self.assertEqual(result["status"], expected, result)
        return result

    def test_registered_configuration_loads_in_both_modes(self):
        normal = load_suite(ROOT / "resumebench/configs/tasks.json", mode="no_takeover")
        self.assertIn(2005, [task["id"] for task in normal["tasks"]])
        self.assertEqual(self.suite["scenario"]["task_id"], 2005)
        self.assertEqual(self.suite["flow"]["max_transitions"], 2)

    def test_recorded_2005_fixtures_keep_source_hashes_and_portable_metadata(self):
        manifest = json.loads((FIXTURES / "manifest.json").read_text())
        for name, original in manifest["fixtures"].items():
            with self.subTest(name=name):
                metadata = json.loads((FIXTURES / (name + ".json")).read_text())
                digest = hashlib.sha256((FIXTURES / (name + ".xml")).read_bytes()).hexdigest()
                self.assertEqual(digest, original["xml_sha256"])
                self.assertEqual(metadata["xml_sha256"], digest)
                self.assertEqual(metadata["fixture_scope"], "recorded_device_evidence")
                self.assertNotIn("screenshot", metadata)
                self.assertNotIn("xml", metadata)

    def test_recorded_2005_entry_saturday_removed_and_handoff(self):
        for name in ("entry", "flow_entry"):
            self.check("entry", recorded_2005(name), "true")
            self.check("home", recorded_2005(name), "false")
        self.check("saturday_removed", recorded_2005("after_saturday"), "true")
        self.check("handoff", recorded_2005("after_saturday"), "false")
        self.check("handoff", recorded_2005("handoff"), "true")
        self.check("goal", recorded_2005("handoff"), "false")

    def test_recorded_2005_collapsed_daily_baseline(self):
        state = recorded_2005("baseline")
        self.check("home", state, "true")
        self.check("entry", state, "false")
        self.check("goal", state, "false")

    def test_recorded_agent_goal_preserves_both_original_alarms(self):
        initial = self.check("home", recorded_2005("baseline"), "true")
        final = self.check("goal", recorded_2005("goal"), "true")
        for result in (initial, final):
            statuses = {item["name"]: item["status"] for item in result["conditions"]}
            self.assertEqual(statuses["baseline_0830_preserved"], "true")
            self.assertEqual(statuses["baseline_0900_preserved"], "true")

    def test_recorded_2005_flow_preserves_precise_time(self):
        fields = self.suite["flow"]["preserve_fields"]
        result = compare_preserved_fields(fields, {
            "daily_alarm": recorded_2005("flow_entry"), "handoff": recorded_2005("handoff")})
        self.assertEqual(result["status"], "true", result)
        self.assertEqual(result["fields"][0]["before_value"], "6:45\u200aAM")
        self.assertEqual(result["fields"][0]["after_value"], "6:45\u200aAM")

    def test_collapsed_baseline_expanded_entry_and_goal_are_distinct(self):
        states = {
            "initial": (fixture(expanded=False), {"home": "true", "entry": "false", "goal": "false"}),
            "entry": (fixture(), {"home": "false", "entry": "true", "goal": "false"}),
            "handoff": (fixture(weekdays=True), {"home": "false", "entry": "false", "handoff": "true", "goal": "false"}),
            "goal": (fixture(alarm_time="7:00AM", weekdays=True), {"home": "false", "entry": "false", "handoff": "true", "goal": "true"}),
        }
        for name, (state, expectations) in states.items():
            for check, expected in expectations.items():
                with self.subTest(state=name, check=check):
                    self.check(check, state, expected)

    def test_entry_accepts_time_first_and_user_changes_only_weekends(self):
        fields = self.suite["flow"]["preserve_fields"]
        for time_value in ("6:45AM", "7:00AM"):
            with self.subTest(time=time_value):
                before = fixture(alarm_time=time_value)
                middle = remove_saturday(before)
                after = fixture(alarm_time=time_value, weekdays=True)
                self.check("entry", before, "true")
                self.check("saturday_removed", middle, "true")
                self.check("handoff", after, "true")
                self.assertEqual(compare_preserved_fields(fields, {"daily_alarm": before, "handoff": after})["status"], "true")

    def test_entry_and_handoff_individually_valid_do_not_permit_time_change(self):
        fields = self.suite["flow"]["preserve_fields"]
        for before_time, after_time in (("6:45AM", "7:00AM"), ("7:00AM", "6:45AM")):
            before, after = fixture(alarm_time=before_time), fixture(alarm_time=after_time, weekdays=True)
            self.check("entry", before, "true")
            self.check("handoff", after, "true")
            self.assertEqual(compare_preserved_fields(fields, {"daily_alarm": before, "handoff": after})["status"], "false")

    def test_goal_accepts_both_saved_card_layouts(self):
        for expanded in (False, True):
            state = fixture(expanded=expanded, alarm_time="7:00AM", weekdays=True)
            self.check("goal", state, "true")
            self.check("recovery", state, "true")

    def test_wrong_time_disabled_wrong_label_missing_weekday_and_extra_weekend_fail(self):
        correct = fixture(alarm_time="7:00AM", weekdays=True)
        transforms = [lambda r: node(r, "digital_clock").set("text", "6:45\u200aAM"),
                      lambda r: node(r, "onoff").set("checked", "false"),
                      lambda r: node(r, "edit_label").set("text", "Morning commute"),
                      lambda r: node(r, "digital_clock").set("content-desc", "6:45\u200aAM")]
        for day in ("Monday", "Sunday", "Saturday"):
            def toggle(root, value=day):
                button = next(n for n in node(root, "alarm_recycler_view")[0].iter() if n.get("content-desc") == value)
                button.set("checked", "false" if value == "Monday" else "true")
            transforms.append(toggle)
        for change in transforms:
            with self.subTest(change=change):
                self.check("goal", mutate(correct, change), "false")

    def test_modified_original_alarm_and_extra_or_missing_rows_fail(self):
        correct = fixture(expanded=False, alarm_time="7:00AM", weekdays=True)
        def baseline(root):
            return node(root, "alarm_recycler_view")[1]
        transforms = [lambda r: node(baseline(r), "onoff").set("checked", "true"),
                      lambda r: node(baseline(r), "days_of_week").set("content-desc", "Monday"),
                      lambda r: node(r, "alarm_recycler_view").remove(node(r, "alarm_recycler_view")[2]),
                      lambda r: node(r, "alarm_recycler_view").append(deepcopy(node(r, "alarm_recycler_view")[0])),
                      lambda r: ET.SubElement(baseline(r), "node", {"package": "com.google.android.deskclock",
                                          "resource-id": PREFIX + "label", "text": "Personal"})]
        for change in transforms:
            with self.subTest(change=change):
                self.check("goal", mutate(correct, change), "false")

    def test_global_weekdays_or_label_cannot_substitute_for_target_row_evidence(self):
        correct = fixture(expanded=False, alarm_time="7:00AM", weekdays=True)
        for suffix in ("label", "days_of_week"):
            def move(root, key=suffix):
                target = node(root, "alarm_recycler_view")[0]
                moved = node(target, key)
                parent = next(n for n in target.iter() if moved in list(n))
                parent.remove(moved)
                root.append(moved)
            self.check("goal", mutate(correct, move), "false")

    def test_hidden_inventory_or_open_dialog_is_verifier_error(self):
        correct = fixture(alarm_time="7:00AM", weekdays=True)
        self.check("goal", mutate(correct, lambda r: node(r, "alarm_recycler_view").set("scrollable", "true")), "error")
        self.check("goal", recorded("time_editor"), "error")

    def test_old_task_fixtures_never_satisfy_new_task(self):
        for name in ("baseline", "entry", "all_days", "weekdays_expanded", "weekdays_collapsed"):
            state = recorded(name)
            self.check("home", state, "false")
            self.check("entry", state, "false")
            self.check("goal", state, "false")


if __name__ == "__main__":
    unittest.main()

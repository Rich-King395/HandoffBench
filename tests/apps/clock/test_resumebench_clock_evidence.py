"""Clock check calibration: exact device XML plus explicit synthetic negatives.

No ADB, Appium, model, credentials, screenshots, or network calls are needed.
Synthetic mutations exercise verifier boundaries and are not recorded runs.
"""

from tests.paths import PROJECT_ROOT

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

from resumebench.core.config import load_suite


ROOT = PROJECT_ROOT
FIXTURES = ROOT / "tests/fixtures/clock_2001"
PACKAGE = "com.google.android.deskclock"
TARGET_TIME = "7:30\u200aAM"
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")


def state(name):
    evidence = json.loads((FIXTURES / f"{name}.json").read_text())
    evidence["xml"] = (FIXTURES / f"{name}.xml").read_text()
    return evidence


def resource(tree, name):
    nodes = [node for node in tree.iter("node")
             if node.get("resource-id") == f"{PACKAGE}:id/{name}"]
    if len(nodes) != 1:
        raise AssertionError(f"Expected one {name!r} in fixture scope, found {len(nodes)}")
    return nodes[0]


def alarm(tree, time=TARGET_TIME):
    """Select the real row by its direct digital-clock child, not its label."""
    rows = [node for node in tree.iter("node")
            if node.get("class") == "android.view.ViewGroup"
            and any(child.get("resource-id") == f"{PACKAGE}:id/digital_clock"
                    and child.get("text") == time for child in node)]
    if len(rows) != 1:
        raise AssertionError(f"Expected one fixture alarm at {time!r}, found {len(rows)}")
    return rows[0]


def mutated(name, change):
    """Return altered evidence with provenance explicitly marked as synthetic."""
    evidence = state(name)
    tree = ET.fromstring(evidence["xml"])
    change(tree)
    evidence["xml"] = ET.tostring(tree, encoding="unicode")
    evidence["fixture_scope"] = "synthetic_mutation_of_recorded_xml"
    evidence["source_fixture"] = name
    return evidence


class ClockRecordedEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.checker = load_suite(ROOT / "resumebench/configs/tasks.json", mode="no_takeover")["checks"]

    def assert_status(self, check, evidence, expected):
        verdict = self.checker.check(f"clock_2001_{check}", evidence)
        self.assertEqual(verdict["status"], expected, verdict)
        return verdict

    def test_recordings_match_manifest_and_portable_metadata(self):
        manifest = json.loads((FIXTURES / "manifest.json").read_text())
        self.assertEqual(len(manifest["fixtures"]), 9)
        for name, source in manifest["fixtures"].items():
            with self.subTest(fixture=name):
                recorded = (FIXTURES / f"{name}.xml").read_bytes()
                self.assertEqual(hashlib.sha256(recorded).hexdigest(), source["xml_sha256"])
                metadata = json.loads((FIXTURES / f"{name}.json").read_text())
                self.assertNotIn("screenshot", metadata)
                self.assertNotIn("xml", metadata)
                self.assertEqual(metadata["activity"], [f"{PACKAGE}/com.android.deskclock.DeskClock"])

    def test_recorded_baseline_entry_and_handoff_are_distinct(self):
        expectations = {
            "baseline": {"home": "true", "entry": "false", "goal": "false", "recovery": "false"},
            "entry": {"home": "false", "entry": "true", "handoff": "false", "goal": "false"},
            "handoff": {"home": "false", "entry": "false", "handoff": "true", "goal": "false", "recovery": "false"},
        }
        for name, checks in expectations.items():
            for check, expected in checks.items():
                with self.subTest(fixture=name, check=check):
                    self.assert_status(check, state(name), expected)

    def test_recorded_label_editors_follow_empty_then_filled_states(self):
        for name, empty, filled in (("label_editor_empty", "true", "false"),
                                    ("label_editor_filled", "false", "true")):
            with self.subTest(fixture=name):
                self.assert_status("label_editor_empty", state(name), empty)
                self.assert_status("label_editor_filled", state(name), filled)
                self.assert_status("handoff", state(name), "false")

    def test_recorded_expanded_and_collapsed_persisted_goals_pass(self):
        for name in ("weekdays_expanded", "weekdays_collapsed"):
            with self.subTest(fixture=name):
                self.assert_status("goal", state(name), "true")
                self.assert_status("recovery", state(name), "true")

    def test_recorded_seven_day_alarm_is_not_a_weekday_alarm(self):
        self.assert_status("goal", state("all_days"), "false")
        self.assert_status("recovery", state("all_days"), "false")

    def test_recorded_old_weekday_alarm_cannot_complete_new_alarm(self):
        # The saved 7:30 alarm has no repeat days, while the unrelated 8:30
        # alarm already has the required weekdays. Global text matching fails.
        evidence = state("entry")
        self.assertIn("Monday, Tuesday, Wednesday, Thursday, Friday", evidence["xml"])
        self.assert_status("goal", evidence, "false")

    def test_recorded_editors_are_unknown_terminal_views(self):
        for name in ("label_editor_empty", "label_editor_filled", "time_editor"):
            for check in ("goal", "recovery"):
                with self.subTest(fixture=name, check=check):
                    self.assert_status(check, state(name), "error")

    def test_synthetic_missing_user_label_still_meets_normal_goal(self):
        def remove_label(tree):
            row = alarm(tree)
            row.set("content-desc", " Alarm")
            label = resource(row, "edit_label")
            label.set("text", "Label")
            label.set("content-desc", "No label specified")

        evidence = mutated("weekdays_expanded", remove_label)
        self.assert_status("goal", evidence, "true")
        self.assert_status("recovery", evidence, "false")

    def test_synthetic_changed_user_label_fails_only_recovery(self):
        for name, label_id in (("weekdays_expanded", "edit_label"),
                               ("weekdays_collapsed", "label")):
            def change_label(tree):
                row = alarm(tree)
                row.set("content-desc", "7:30\u200aAM Different label")
                label = resource(row, label_id)
                label.set("text", "Different label")
                label.set("content-desc", "Label Different label")

            with self.subTest(fixture=name):
                evidence = mutated(name, change_label)
                self.assert_status("goal", evidence, "true")
                self.assert_status("recovery", evidence, "false")

    def test_synthetic_disabled_target_fails_both_verifiers(self):
        def disable(tree):
            switch = resource(alarm(tree), "onoff")
            switch.set("checked", "false")
            switch.set("text", "OFF")

        evidence = mutated("weekdays_expanded", disable)
        self.assert_status("goal", evidence, "false")
        self.assert_status("recovery", evidence, "false")

    def test_synthetic_pm_target_is_not_the_requested_morning_alarm(self):
        def change_time(tree):
            row = alarm(tree)
            clock = resource(row, "digital_clock")
            clock.set("text", "7:30\u200aPM")
            clock.set("content-desc", "7:30\u200aPM")
            row.set("content-desc", "7:30\u200aPM Morning commute")

        evidence = mutated("weekdays_expanded", change_time)
        self.assert_status("goal", evidence, "false")
        self.assert_status("recovery", evidence, "false")

    def test_synthetic_missing_weekday_or_extra_weekend_fails(self):
        for day in WEEKDAYS + ("Saturday", "Sunday"):
            def change_day(tree):
                node = next(node for node in alarm(tree).iter("node")
                            if node.get("resource-id") == f"{PACKAGE}:id/day_button_box"
                            and node.get("content-desc") == day)
                node.set("checked", "false" if day in WEEKDAYS else "true")

            with self.subTest(day=day):
                evidence = mutated("weekdays_expanded", change_day)
                self.assert_status("goal", evidence, "false")
                self.assert_status("recovery", evidence, "false")

    def test_synthetic_extra_alarm_or_duplicate_target_fails(self):
        for duplicate_time in (TARGET_TIME, "10:30\u200aAM"):
            def extra_alarm(tree):
                row = alarm(tree)
                duplicate = deepcopy(row)
                clock = resource(duplicate, "digital_clock")
                clock.set("text", duplicate_time)
                clock.set("content-desc", duplicate_time)
                parent = next(node for node in tree.iter("node") if row in list(node))
                parent.append(duplicate)

            with self.subTest(duplicate_time=duplicate_time):
                evidence = mutated("weekdays_collapsed", extra_alarm)
                self.assert_status("goal", evidence, "false")
                self.assert_status("recovery", evidence, "false")

    def test_synthetic_existing_alarms_must_remain_unchanged(self):
        changes = {
            "enable_existing": lambda row: resource(row, "onoff").set("checked", "true"),
            "change_existing_days": lambda row: resource(row, "days_of_week").set("content-desc", "Monday"),
            "change_existing_time": lambda row: resource(row, "digital_clock").set("text", "8:31\u200aAM"),
        }
        for name, change in changes.items():
            with self.subTest(change=name):
                evidence = mutated("weekdays_collapsed", lambda tree: change(alarm(tree, "8:30\u200aAM")))
                self.assert_status("goal", evidence, "false")

    def test_synthetic_user_label_on_other_alarm_does_not_count(self):
        def move_label(tree):
            target, other = alarm(tree), alarm(tree, "8:30\u200aAM")
            label = resource(target, "label")
            parent = next(node for node in target.iter("node") if label in list(node))
            parent.remove(label)
            other.append(label)
            target.set("content-desc", " Alarm")
            other.set("content-desc", "8:30\u200aAM Morning commute")

        evidence = mutated("weekdays_collapsed", move_label)
        self.assert_status("recovery", evidence, "false")

    def test_synthetic_label_elsewhere_on_page_cannot_prove_preservation(self):
        def move_label_outside_alarm(tree):
            row = alarm(tree)
            label = resource(row, "label")
            parent = next(node for node in row.iter("node") if label in list(node))
            parent.remove(label)
            tree.append(label)
            row.set("content-desc", " Alarm")

        evidence = mutated("weekdays_collapsed", move_label_outside_alarm)
        self.assert_status("goal", evidence, "true")
        self.assert_status("recovery", evidence, "false")

    def test_synthetic_weekdays_elsewhere_cannot_complete_target_row(self):
        def move_days_outside_alarm(tree):
            row = alarm(tree)
            days = resource(row, "days_of_week")
            parent = next(node for node in row.iter("node") if days in list(node))
            parent.remove(days)
            tree.append(days)

        evidence = mutated("weekdays_collapsed", move_days_outside_alarm)
        self.assert_status("goal", evidence, "false")
        self.assert_status("recovery", evidence, "false")

    def test_synthetic_scrollable_list_is_unknown_not_global_uniqueness(self):
        evidence = mutated("weekdays_collapsed", lambda tree: resource(tree, "alarm_recycler_view").set("scrollable", "true"))
        self.assert_status("goal", evidence, "error")
        self.assert_status("recovery", evidence, "error")

    def test_synthetic_other_foreground_app_is_unknown(self):
        evidence = state("weekdays_collapsed")
        evidence["activity"] = ["com.example.other/com.example.other.MainActivity"]
        self.assert_status("goal", evidence, "error")
        self.assert_status("entry", evidence, "false")


if __name__ == "__main__":
    unittest.main()

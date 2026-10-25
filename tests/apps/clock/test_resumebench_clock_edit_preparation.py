"""Clock 2005 preparation safety checks using recorded 2001 UI and mutations.

Mutated records are synthetic counterexamples, not task 2005 device calibration.
No emulator, Appium connection, model, network, or credentials are needed.
"""

from tests.paths import PROJECT_ROOT
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
import xml.etree.ElementTree as ET

from scripts.clock import prepare_clock_2005 as preparation

ROOT = PROJECT_ROOT
FIXTURES = ROOT / "tests/fixtures/clock_2001"
PREFIX = preparation.PREFIX


def recorded(name):
    state = json.loads((FIXTURES / (name + ".json")).read_text())
    state["xml"] = (FIXTURES / (name + ".xml")).read_text()
    return state


def mutate(state, change):
    state = deepcopy(state)
    root = ET.fromstring(state["xml"])
    change(root)
    state["xml"] = ET.tostring(root, encoding="unicode")
    return state


def node(root, suffix):
    return next(n for n in root.iter() if n.get("resource-id") == PREFIX + suffix)


def fixture(*, expanded=True, alarm_time="6:45AM", weekdays=False):
    source = "weekdays_expanded" if expanded and weekdays else (
        "all_days" if expanded else "weekdays_collapsed")
    state = recorded(source)

    def change(root):
        row = node(root, "alarm_recycler_view")[0]
        displayed_time = alarm_time.replace("AM", "\u200aAM")
        clock = node(row, "digital_clock")
        clock.set("text", displayed_time)
        clock.set("content-desc", displayed_time)
        label = node(row, "edit_label" if expanded else "label")
        label.set("text", preparation.LABEL)
        label.set("content-desc", "Label " + preparation.LABEL)
        if not expanded and not weekdays:
            summary = node(row, "days_of_week")
            summary.set("text", "Every day")
            summary.set("content-desc", "Every day")

    return mutate(state, change)


class ClockEditPreparationTests(unittest.TestCase):
    def helper(self, directory, captures):
        device, checker, report = Mock(), Mock(), {}
        device.capture.side_effect = captures
        helper = preparation.ClockEditPreparer(device, checker, Path(directory), report)
        return helper, device, checker, report

    def test_recorded_baseline_is_empty_owned_slot(self):
        inventory = preparation.inspect_alarm_list(recorded("baseline"))
        self.assertEqual(set(inventory), {"8:30AM", "9:00AM"})
        self.assertIsNone(preparation.target_item(inventory))

    def test_old_task_fixture_is_never_adopted_by_task_2005(self):
        for name in ("entry", "all_days", "weekdays_expanded", "weekdays_collapsed"):
            with self.subTest(name=name), self.assertRaises(preparation.PreparationError):
                preparation.inspect_alarm_list(recorded(name))

    def test_baseline_entry_partial_and_goal_can_be_inventoried(self):
        for expanded in (False, True):
            for time_value in ("6:45AM", "7:00AM"):
                for weekdays in (False, True):
                    with self.subTest(expanded=expanded, alarm_time=time_value, weekdays=weekdays):
                        inventory = preparation.inspect_alarm_list(fixture(
                            expanded=expanded, alarm_time=time_value, weekdays=weekdays))
                        target = inventory[time_value]
                        self.assertEqual(target["label"], preparation.LABEL)
                        self.assertTrue(target["enabled"])
                        self.assertEqual(target["days"], list(preparation.WEEKDAYS if weekdays else preparation.DAYS))
                        self.assertEqual(preparation.is_initial(inventory), time_value == "6:45AM" and not weekdays)

    def test_reset_refuses_unknown_hidden_duplicate_or_modified_originals(self):
        def target(root):
            return node(root, "alarm_recycler_view")[0]

        def original(root):
            return node(root, "alarm_recycler_view")[1]

        cases = {
            "hidden": lambda r: node(r, "alarm_recycler_view").set("scrollable", "true"),
            "unknown_label": lambda r: node(target(r), "edit_label").set("text", "Personal alarm"),
            "wrong_label_description": lambda r: node(target(r), "edit_label").set("content-desc", "Label Other"),
            "disabled_target": lambda r: node(target(r), "onoff").set("checked", "false"),
            "unrecognized_time": lambda r: node(target(r), "digital_clock").set("text", "6:15 AM"),
            "duplicate_time": lambda r: node(target(r), "digital_clock").set("text", "8:30 AM"),
            "unknown_row": lambda r: node(r, "alarm_recycler_view").append(deepcopy(target(r))),
            "enabled_original": lambda r: node(original(r), "onoff").set("checked", "true"),
            "changed_original_days": lambda r: node(original(r), "days_of_week").set("content-desc", "Monday"),
            "dialog": lambda r: ET.SubElement(r, "node", {"resource-id": "android:id/parentPanel"}),
            "ambiguous_expansion": lambda r: node(target(r), "arrow").set("content-desc", "Expand alarm"),
            "day_checked_missing": lambda r: node(target(r), "day_button_box").attrib.pop("checked"),
        }
        for name, transform in cases.items():
            state = mutate(fixture(), transform)
            with self.subTest(case=name), tempfile.TemporaryDirectory() as directory:
                helper, device, checker, _ = self.helper(directory, [state])
                with self.assertRaises(preparation.PreparationError):
                    helper.run("clean", reset_test_alarm=True)
                device.execute_control.assert_not_called()
                checker.check.assert_not_called()

    def test_collapsed_false_summary_and_duplicate_day_controls_are_refused(self):
        def duplicate_day(root):
            days = preparation._nodes(node(root, "alarm_recycler_view")[0], PREFIX + "day_button_box")
            days[1].set("content-desc", days[0].get("content-desc"))

        invalid = [
            mutate(fixture(expanded=False), lambda r: node(r, "days_of_week").set("content-desc", "Monday")),
            mutate(fixture(), duplicate_day),
        ]
        for state in invalid:
            with self.subTest(xml=state["xml"]), self.assertRaises(preparation.PreparationError):
                preparation.inspect_alarm_list(state)

    def test_anonymous_alarm_allowed_only_during_this_process_creation(self):
        def anonymous(root):
            label = node(root, "edit_label")
            label.set("text", "Label")
            label.set("content-desc", "No label specified")

        state = mutate(fixture(), anonymous)
        with self.assertRaisesRegex(preparation.PreparationError, "labelled owned"):
            preparation.inspect_alarm_list(state)
        self.assertEqual(preparation.inspect_alarm_list(state, allow_new_unlabelled=True)["6:45AM"]["label"], "")
        with tempfile.TemporaryDirectory() as directory:
            helper, device, _, _ = self.helper(directory, [state])
            with self.assertRaises(preparation.PreparationError):
                helper.run("clean", reset_test_alarm=True)
            device.execute_control.assert_not_called()

    def test_idempotent_baseline_changes_no_business_data(self):
        with tempfile.TemporaryDirectory() as directory:
            helper, device, checker, report = self.helper(directory, [fixture(expanded=False)])
            helper.run("baseline")
        device.execute_control.assert_not_called()
        checker.check.assert_not_called()
        self.assertEqual(report["final_check"], "clock_2005_baseline")
        self.assertEqual(report["final_inventory"]["6:45AM"]["days"], list(preparation.DAYS))

    def test_activation_waits_for_alarm_rows_before_inspecting_inventory(self):
        ready = recorded("baseline")
        # Keep the real RecyclerView attributes while its rows are loading.
        loading = mutate(ready, lambda root: [node(root, "alarm_recycler_view").remove(child)
                                             for child in list(node(root, "alarm_recycler_view"))])
        previous_app = {**ready, "activity": ["com.example.previous/.Main"]}
        with tempfile.TemporaryDirectory() as directory:
            helper, device, _, report = self.helper(directory, [previous_app, loading, ready])
            helper.run("clean")
        self.assertEqual(device.execute_control.call_count, 1)
        self.assertEqual(device.execute_control.call_args.args[0],
                         {"op": "activate_app", "package": preparation.PACKAGE})
        self.assertEqual(len(report["final_inventory"]), 2)

    def test_entry_only_expands_the_label_scoped_owned_row(self):
        with tempfile.TemporaryDirectory() as directory:
            helper, device, _, report = self.helper(directory, [fixture(expanded=False), fixture()])
            helper.run("entry")
        controls = [call.args[0] for call in device.execute_control.call_args_list]
        self.assertEqual(controls, [{"op": "click", "target": {
            "by": "id", "value": PREFIX + "arrow", "within": preparation.ROW}}])
        self.assertEqual(report["final_check"], "clock_2005_entry")

    def test_finished_target_is_not_reset_without_explicit_flag(self):
        for desired in ("baseline", "entry", "clean"):
            with self.subTest(state=desired), tempfile.TemporaryDirectory() as directory:
                helper, device, _, _ = self.helper(directory, [fixture(alarm_time="7:00AM", weekdays=True)])
                with self.assertRaisesRegex(preparation.PreparationError, "--reset-test-alarm"):
                    helper.run(desired)
                device.execute_control.assert_not_called()

    def test_clean_deletes_only_label_scoped_record_and_proves_originals(self):
        states = [fixture(expanded=False, alarm_time="7:00AM", weekdays=True),
                  fixture(alarm_time="7:00AM", weekdays=True), recorded("baseline")]
        with tempfile.TemporaryDirectory() as directory:
            helper, device, _, report = self.helper(directory, states)
            helper.run("clean", reset_test_alarm=True)
        controls = [call.args[0] for call in device.execute_control.call_args_list]
        self.assertEqual([action["target"]["value"] for action in controls], [PREFIX + "arrow", PREFIX + "delete"])
        self.assertTrue(all(action["target"]["within"] == preparation.ROW for action in controls))
        self.assertEqual(set(report["final_inventory"]), {"8:30AM", "9:00AM"})

    def test_changed_original_after_expansion_prevents_deletion(self):
        state = mutate(fixture(alarm_time="7:00AM", weekdays=True), lambda root:
                       node(node(root, "alarm_recycler_view")[1], "onoff").set("checked", "true"))
        with tempfile.TemporaryDirectory() as directory:
            helper, device, _, _ = self.helper(directory, [fixture(expanded=False, alarm_time="7:00AM", weekdays=True), state])
            with self.assertRaisesRegex(preparation.PreparationError, "original alarm"):
                helper.run("clean", reset_test_alarm=True)
        controls = [call.args[0] for call in device.execute_control.call_args_list]
        self.assertEqual([action["target"]["value"] for action in controls], [PREFIX + "arrow"])

    def test_empty_clean_is_idempotent_and_does_not_create(self):
        with tempfile.TemporaryDirectory() as directory:
            helper, device, _, report = self.helper(directory, [recorded("baseline")])
            helper.run("clean")
        device.execute_control.assert_not_called()
        self.assertEqual(report["final_check"], "clock_2005_clean")


if __name__ == "__main__":
    unittest.main()

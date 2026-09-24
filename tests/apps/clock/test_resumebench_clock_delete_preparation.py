"""Clock 2008 fixture boundaries from measured Clock UI and explicit mutations.

Until Clock 2008 is captured on-device, labelled/disabled variants below are
synthetic, not evidence of an additional device trial. No device/API is used.
"""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

from scripts.clock import prepare_clock_2008 as prep
from tests.apps.clock.test_resumebench_clock_edit_preparation import recorded, mutate, node

PREFIX = prep.PREFIX


def fixture(*, expanded=True, enabled=False):
    source = recorded("entry" if expanded else "weekdays_collapsed")

    def change(root):
        row = node(root, "alarm_recycler_view")[0]
        switch = node(row, "onoff")
        switch.set("checked", "true" if enabled else "false")
        switch.set("text", "ON" if enabled else "OFF")
        label = node(row, "edit_label" if expanded else "label")
        label.set("text", prep.LABEL)
        label.set("content-desc", "Label " + prep.LABEL)
        if not expanded:
            summary = node(row, "days_of_week")
            parents = {child: parent for parent in root.iter() for child in parent}
            parents[summary].remove(summary)

    state = mutate(source, change)
    state["fixture_scope"] = "synthetic_2008_variant_of_recorded_clock_ui"
    return state


class ClockDeletePreparationTests(unittest.TestCase):
    def helper(self, directory, states):
        device, checker, report = Mock(), Mock(), {}
        device.capture.side_effect = states
        return prep.ClockDeletePreparer(device, checker, Path(directory), report), device, report

    def test_protected_originals_and_owned_once_alarm_have_complete_inventory(self):
        original = prep.inspect_alarm_list(recorded("baseline"))
        self.assertEqual(set(original), set(prep.BASELINE))
        for expanded in (True, False):
            inventory = prep.inspect_alarm_list(fixture(expanded=expanded))
            self.assertEqual(inventory[prep.TARGET_TIME], {
                "enabled": False, "label": prep.LABEL, "days": [], "expanded": expanded})
            self.assertEqual({key: value for key, value in inventory.items() if key != prep.TARGET_TIME}, original)

    def test_2001_same_time_and_2005_other_label_are_never_adopted(self):
        states = [recorded(name) for name in ("entry", "all_days", "weekdays_collapsed")]
        states.append(mutate(fixture(), lambda r: node(r, "edit_label").set("text", "ResumeBench commute")))
        for state in states:
            with self.subTest(state=state.get("fixture_scope")), self.assertRaises(prep.PreparationError):
                prep.inspect_alarm_list(state)

    def test_partial_inventory_extra_recreated_or_modified_records_refuse_all_mutation(self):
        def target(root):
            return node(root, "alarm_recycler_view")[0]

        def original(root):
            return node(root, "alarm_recycler_view")[1]

        transforms = {
            "scroll_hidden": lambda r: node(r, "alarm_recycler_view").set("scrollable", "true"),
            "extra_recreated_target": lambda r: node(r, "alarm_recycler_view").append(deepcopy(target(r))),
            "missing_original": lambda r: node(r, "alarm_recycler_view").remove(original(r)),
            "target_renamed": lambda r: node(target(r), "edit_label").set("text", "Personal"),
            "target_retimed": lambda r: node(target(r), "digital_clock").set("text", "7:31 AM"),
            "target_enabled": lambda r: node(target(r), "onoff").set("checked", "true"),
            "target_repeat": lambda r: node(target(r), "repeat_onoff").set("checked", "true"),
            "original_enabled": lambda r: node(original(r), "onoff").set("checked", "true"),
            "original_wrong_days": lambda r: node(original(r), "days_of_week").set("content-desc", "Monday"),
            "foreign_record": lambda r: node(original(r), "digital_clock").set("package", "other.app"),
            "missing_checked": lambda r: node(target(r), "onoff").attrib.pop("checked"),
            "dialog": lambda r: ET.SubElement(r, "node", {"resource-id": "android:id/parentPanel"}),
        }
        for name, transform in transforms.items():
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                helper, device, _ = self.helper(directory, [mutate(fixture(), transform)])
                with self.assertRaises(prep.PreparationError):
                    helper.run("clean", reset_test_alarm=True)
                device.execute_control.assert_not_called()

    def test_creation_only_flags_do_not_weaken_initial_ownership(self):
        anonymous = recorded("entry")
        with self.assertRaises(prep.PreparationError):
            prep.inspect_alarm_list(anonymous)
        inv = prep.inspect_alarm_list(anonymous, allow_created_unlabelled=True, allow_created_enabled=True)
        self.assertEqual(inv[prep.TARGET_TIME]["label"], "")
        with self.assertRaises(prep.PreparationError):
            prep.inspect_alarm_list(fixture(enabled=True))
        with tempfile.TemporaryDirectory() as directory:
            helper, device, _ = self.helper(directory, [anonymous])
            with self.assertRaises(prep.PreparationError):
                helper.run("clean", reset_test_alarm=True)
            device.execute_control.assert_not_called()

    def test_baseline_reuse_is_idempotent_and_entry_only_expands_owned_row(self):
        with tempfile.TemporaryDirectory() as directory:
            helper, device, report = self.helper(directory, [fixture(expanded=False)])
            helper.run("baseline")
            device.execute_control.assert_not_called()
            self.assertEqual(report["final_check"], "clock_2008_home")
        with tempfile.TemporaryDirectory() as directory:
            helper, device, report = self.helper(directory, [fixture(expanded=False), fixture()])
            helper.run("entry")
            self.assertEqual([call.args[0] for call in device.execute_control.call_args_list], [
                {"op": "click", "target": {"by": "id", "value": PREFIX + "arrow", "within": prep.ROW}}])
            self.assertEqual(report["final_check"], "clock_2008_entry")

    def test_clean_requires_flag_and_deletes_only_time_and_label_scoped_target(self):
        with tempfile.TemporaryDirectory() as directory:
            helper, device, _ = self.helper(directory, [fixture()])
            with self.assertRaisesRegex(prep.PreparationError, "--reset-test-alarm"):
                helper.run("clean")
            device.execute_control.assert_not_called()
        with tempfile.TemporaryDirectory() as directory:
            helper, device, report = self.helper(directory, [fixture(expanded=False), fixture(), recorded("baseline")])
            helper.run("clean", reset_test_alarm=True)
            actions = [call.args[0] for call in device.execute_control.call_args_list]
            self.assertEqual([a["target"]["value"] for a in actions], [PREFIX + "arrow", PREFIX + "delete"])
            self.assertTrue(all(a["target"]["within"] == prep.ROW for a in actions))
            self.assertIn(prep.LABEL, prep.ROW["value"])
            self.assertIn(prep.TARGET_TIME, prep.ROW["value"])
            self.assertEqual(set(report["final_inventory"]), set(prep.BASELINE))

    def test_changed_original_after_expand_prevents_delete(self):
        changed = mutate(fixture(), lambda r: node(node(r, "alarm_recycler_view")[1], "onoff").set("checked", "true"))
        with tempfile.TemporaryDirectory() as directory:
            helper, device, _ = self.helper(directory, [fixture(expanded=False), changed])
            with self.assertRaisesRegex(prep.PreparationError, "original"):
                helper.run("clean", reset_test_alarm=True)
            self.assertEqual([c.args[0]["target"]["value"] for c in device.execute_control.call_args_list], [PREFIX + "arrow"])

    def test_empty_clean_is_idempotent(self):
        with tempfile.TemporaryDirectory() as directory:
            helper, device, report = self.helper(directory, [recorded("baseline")])
            helper.run("clean")
            device.execute_control.assert_not_called()
            self.assertEqual(set(report["final_inventory"]), set(prep.BASELINE))

    def test_newly_created_label_is_set_then_enabled_state_is_read_before_disable(self):
        label_filled = mutate(recorded("label_editor_filled"), lambda r: node(r, "label_input_field").set("text", prep.LABEL))
        states = [recorded("entry"), recorded("label_editor_empty"), label_filled, fixture(enabled=True), fixture()]
        with tempfile.TemporaryDirectory() as directory:
            helper, device, _ = self.helper(directory, states)
            # The reused 2001 creator has separate recorded tests; here exercise
            # all new post-creation ownership, labelling and disable operations.
            with patch.object(prep.ClockPreparer, "run", autospec=True) as inherited:
                final = helper.create()
            inherited.assert_called_once_with(helper, "entry")
            self.assertFalse(prep.inspect_alarm_list(final)[prep.TARGET_TIME]["enabled"])
            actions = [call.args[0] for call in device.execute_control.call_args_list]
            self.assertEqual(actions[-1], {"op": "click", "target": {"by": "id", "value": PREFIX + "onoff", "within": prep.ROW}})
            self.assertEqual(actions[1]["text"], prep.LABEL)
            self.assertNotIn("coords", str(actions))

    def test_registration_contract_cannot_relax_environment_or_goal(self):
        expected = prep.fixture_task()
        self.assertEqual(expected["environment"], prep.ENVIRONMENT)
        self.assertEqual(prep.fixture_task(deepcopy(expected)), expected)
        for mutate_task in (lambda task: task.update(rule_key="clock_2001_goal"),
                            lambda task: task["environment"].update(app_version="unknown"),
                            lambda task: task["preparation"].update(initial_check="clock_2001_home")):
            task = deepcopy(expected)
            mutate_task(task)
            with self.assertRaises(prep.PreparationError):
                prep.fixture_task(task)


if __name__ == "__main__":
    unittest.main()

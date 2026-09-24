"""Fixture preparation guards: no device, model, network, or credentials."""

from tests.paths import PROJECT_ROOT
from copy import deepcopy
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
import xml.etree.ElementTree as ET

ROOT = PROJECT_ROOT
SPEC = importlib.util.spec_from_file_location("clock_preparation", ROOT / "scripts/clock/prepare_clock_2001.py")
preparation = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(preparation)


def fixture(*, target=False, expanded=False, label="", scrollable="false"):
    root = ET.Element("hierarchy")
    ET.SubElement(root, "node", {"content-desc": "Alarm", "selected": "true"})
    listing = ET.SubElement(root, "node", {"resource-id": preparation.PREFIX + "alarm_recycler_view",
                                          "scrollable": scrollable})
    rows = [("8:30\u200aAM", False, "Mon, Tue, Wed, Thu, Fri"),
            ("9:00\u200aAM", False, "Sun, Sat")]
    if target:
        rows.insert(0, ("7:30\u200aAM", True, ""))
    for alarm_time, enabled, days in rows:
        row = ET.SubElement(listing, "node")
        ET.SubElement(row, "node", {"resource-id": preparation.PREFIX + "digital_clock", "text": alarm_time})
        ET.SubElement(row, "node", {"resource-id": preparation.PREFIX + "onoff", "checked": str(enabled).lower()})
        if days:
            ET.SubElement(row, "node", {"resource-id": preparation.PREFIX + "days_of_week", "text": days})
        if alarm_time.startswith("7:30"):
            if expanded:
                ET.SubElement(row, "node", {"resource-id": preparation.PREFIX + "delete"})
            if label or expanded:
                ET.SubElement(row, "node", {
                    "resource-id": preparation.PREFIX + ("edit_label" if expanded else "label"),
                    "text": label or "Label",
                    "content-desc": "Label " + label if label else "No label specified",
                })
    return {"activity": [preparation.PACKAGE + "/com.android.deskclock.DeskClock"],
            "xml": ET.tostring(root, encoding="unicode")}


def change(state, transform):
    state = deepcopy(state)
    root = ET.fromstring(state["xml"])
    transform(root)
    state["xml"] = ET.tostring(root, encoding="unicode")
    return state


class ClockPreparationTests(unittest.TestCase):
    def test_baseline_and_owned_target_are_identified_without_mutation(self):
        self.assertEqual(set(preparation.inspect_alarm_list(fixture())), {"8:30AM", "9:00AM"})
        result = preparation.inspect_alarm_list(fixture(target=True, expanded=True, label="Morning commute"))
        self.assertTrue(result["7:30AM"]["expanded"])
        self.assertFalse(result["8:30AM"]["enabled"])
        self.assertFalse(result["9:00AM"]["enabled"])

    def test_ambiguous_hidden_unknown_or_modified_alarm_lists_are_refused(self):
        def first_clock(root):
            return next(n for n in root.iter() if n.get("resource-id") == preparation.PREFIX + "digital_clock")

        cases = [
            fixture(scrollable="true"),
            fixture(target=True, label="Personal medication"),
            change(fixture(), lambda root: first_clock(root).set("text", "7:00 AM")),
            change(fixture(), lambda root: first_clock(root).set("text", "9:00 AM")),
            change(fixture(), lambda root: next(n for n in root.iter()
                   if n.get("resource-id") == preparation.PREFIX + "onoff").set("checked", "true")),
            change(fixture(), lambda root: next(n for n in root.iter()
                   if n.get("resource-id") == preparation.PREFIX + "days_of_week").set("text", "Every day")),
            change(fixture(), lambda root: ET.SubElement(root, "node", {"resource-id": "android:id/parentPanel"})),
        ]
        for state in cases:
            with self.subTest(xml=state["xml"]), self.assertRaises(preparation.PreparationError):
                preparation.inspect_alarm_list(state)

    def test_existing_test_alarm_requires_explicit_cleanup_authorization(self):
        device, checker, report = Mock(), Mock(), {}
        device.capture.return_value = fixture(target=True, expanded=True)
        with tempfile.TemporaryDirectory() as directory:
            helper = preparation.ClockPreparer(device, checker, Path(directory), report)
            with self.assertRaisesRegex(preparation.PreparationError, "--remove-test-alarm"):
                helper.run("baseline")
        device.execute_control.assert_not_called()
        checker.check.assert_not_called()

    def test_unknown_alarm_is_not_deleted_even_with_cleanup_flag(self):
        device, checker, report = Mock(), Mock(), {}
        device.capture.return_value = fixture(target=True, expanded=True, label="Private alarm")
        with tempfile.TemporaryDirectory() as directory:
            helper = preparation.ClockPreparer(device, checker, Path(directory), report)
            with self.assertRaisesRegex(preparation.PreparationError, "unknown label"):
                helper.run("baseline", remove_test_alarm=True)
        device.execute_control.assert_not_called()

    def test_collapsed_actual_label_named_label_never_counts_as_empty(self):
        def label_original(root):
            listing = next(n for n in root.iter()
                           if n.get("resource-id") == preparation.PREFIX + "alarm_recycler_view")
            ET.SubElement(listing[1], "node", {"resource-id": preparation.PREFIX + "label",
                                              "text": "Label", "content-desc": "Label Label"})

        for state in (fixture(target=True, label="Label"),
                      change(fixture(target=True), label_original)):
            with self.subTest(xml=state["xml"]), tempfile.TemporaryDirectory() as directory:
                device, checker, report = Mock(), Mock(), {}
                device.capture.return_value = state
                helper = preparation.ClockPreparer(device, checker, Path(directory), report)
                with self.assertRaisesRegex(preparation.PreparationError, "unknown label"):
                    helper.run("baseline", remove_test_alarm=True)
                device.execute_control.assert_not_called()

    def test_placeholder_requires_expanded_edit_control_and_exact_description(self):
        valid = fixture(target=True, expanded=True)
        self.assertEqual(preparation.inspect_alarm_list(valid)["7:30AM"]["label"], "")

        def placeholder(root):
            return next(n for n in root.iter()
                        if n.get("resource-id") == preparation.PREFIX + "edit_label")

        invalid = [
            change(valid, lambda root: placeholder(root).set("content-desc", "Label Label")),
            change(valid, lambda root: placeholder(root).set("content-desc", "")),
            change(valid, lambda root: placeholder(root).set("resource-id", preparation.PREFIX + "label")),
            change(valid, lambda root: placeholder(root).set("text", "Morning commute")),
            change(fixture(target=True, label="Label"), lambda root:
                   next(n for n in root.iter() if n.get("resource-id") == preparation.PREFIX + "label")
                   .set("content-desc", "No label specified")),
        ]
        for state in invalid:
            with self.subTest(xml=state["xml"]), self.assertRaises(preparation.PreparationError):
                preparation.inspect_alarm_list(state)

    def test_cleanup_only_expands_and_deletes_the_scoped_test_row(self):
        device, checker, report = Mock(), Mock(), {}
        device.capture.side_effect = [fixture(target=True), fixture(target=True, expanded=True), fixture()]
        checker.check.return_value = {"status": "true"}
        with tempfile.TemporaryDirectory() as directory:
            helper = preparation.ClockPreparer(device, checker, Path(directory), report)
            helper.run("baseline", remove_test_alarm=True)
        controls = [call.args[0] for call in device.execute_control.call_args_list]
        self.assertEqual([action["target"]["value"] for action in controls],
                         [preparation.PREFIX + "arrow", preparation.PREFIX + "delete"])
        self.assertTrue(all(action["target"]["within"] == preparation.ROW for action in controls))
        self.assertEqual(set(report["baseline_inventory"]), {"8:30AM", "9:00AM"})
        self.assertEqual(report["final_check"], "clock_2001_home")

    def test_open_dialog_is_left_untouched(self):
        device, checker, report = Mock(), Mock(), {}
        state = change(fixture(), lambda root: ET.SubElement(root, "node", {"resource-id": "android:id/parentPanel"}))
        device.capture.return_value = state
        with tempfile.TemporaryDirectory() as directory:
            helper = preparation.ClockPreparer(device, checker, Path(directory), report)
            with self.assertRaisesRegex(preparation.PreparationError, "return manually"):
                helper.run("baseline", remove_test_alarm=True)
        device.execute_control.assert_not_called()


if __name__ == "__main__":
    unittest.main()

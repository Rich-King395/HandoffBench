"""An engineering replay retains its real device and preserves preparation evidence."""
from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import Mock
import xml.etree.ElementTree as ET

import yaml

from resumebench.core.config import load_suite
from resumebench.devices.android import DeviceError
from scripts.amazon import prepare
from scripts.amazon.contract import MAX_SORT_TAB_SCROLLS, SORT_ENTRY_ACTIONS
from tests.apps.amazon.test_resumebench_amazon_evidence import recorded, changed
from tests.paths import PROJECT_ROOT


class AmazonSessionPreparationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.suite = load_suite(PROJECT_ROOT / "resumebench/configs/tasks.json", mode="no_takeover")
        cls.tasks = {t["id"]: t for t in cls.suite["tasks"] if t["id"] in (2054, 2055)}
        cls.locators = yaml.safe_load((PROJECT_ROOT / "resumebench/configs/locators.yaml").read_text())["locators"]

    def device(self, task_id=2054):
        def query(root):
            for node in root.iter("node"):
                if node.get("resource-id") == prepare.PREFIX + "rs_search_src_text":
                    node.set("text", "notebook")
        states = [recorded("amazon-home"), recorded("amazon-search-edit"),
                  changed("amazon-search-edit", query), recorded("amazon-detail-entry")]
        if task_id == 2055:
            states += [recorded(n) for n in ("amazon-detail-entry", "amazon-filters",
                       "amazon-filters", "amazon-filter-bottom", "amazon-filter-bottom",
                       "amazon-sort-menu", "amazon-sort-menu", "amazon-sort-low-selected")]
        states.append(recorded("amazon-detail-entry" if task_id == 2054 else "amazon-sort-low-selected"))
        device = Mock(serial="device-test", _driver=SimpleNamespace(session_id="actual-appium-session"))
        device.preflight.return_value = deepcopy(prepare.ENVIRONMENT)
        device.execute_control.return_value = {"success": True}
        device.execute.return_value = {"success": True}
        def capture(path, **kwargs):
            state = deepcopy(states.pop(0))
            state["serial"] = device.serial
            Path(path).mkdir(parents=True)
            (Path(path) / "state.json").write_text(json.dumps(state))
            return state
        device.capture.side_effect = capture
        return device, states

    def test_both_entry_workers_keep_session_and_full_evidence(self):
        for task_id in self.tasks:
            with self.subTest(task=task_id), tempfile.TemporaryDirectory() as temp:
                device, remaining = self.device(task_id)
                directory = Path(temp) / "preparation"
                report = prepare.prepare_in_session(device, self.tasks[task_id], self.suite["checks"],
                                                     self.locators, directory)
                self.assertTrue(report["passed"])
                self.assertFalse(remaining)
                self.assertEqual(report["session_id"], device._driver.session_id)
                self.assertEqual(report["session_cleanup"], {
                    "status": "retained_for_replay", "session_id": device._driver.session_id})
                self.assertEqual(json.loads((directory / "result.json").read_text()), report)
                receipt = json.loads(Path(report["preparation_receipt"]).read_text())
                self.assertEqual(receipt["session_id"], device._driver.session_id)
                final = json.loads(Path(report["final_state_path"]).read_text())
                self.assertEqual(self.suite["checks"].check(f"amazon_{task_id}_entry", final)["status"], "true")
                self.assertTrue(report["actions"])
                self.assertTrue(report["checks"])
                self.assertTrue(all((Path(p) / "state.json").is_file() for p in report["captures"]))
                device.close.assert_not_called()

    def test_failed_action_keeps_partial_evidence_and_reraises_original_error(self):
        device, _ = self.device()
        failure = DeviceError("calibrated action failed")
        # First activate succeeds; opening search fails after a validated Home.
        device.execute_control.side_effect = [{"success": True}, failure]
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp) / "preparation"
            with self.assertRaises(DeviceError) as caught:
                prepare.prepare_in_session(device, self.tasks[2054], self.suite["checks"], self.locators, directory)
            self.assertIs(caught.exception, failure)
            report = json.loads((directory / "result.json").read_text())
            self.assertFalse(report["passed"])
            self.assertEqual(report["error"]["type"], "DeviceError")
            self.assertEqual(report["actions"][-1]["status"], "attempted")
            self.assertTrue(report["captures"])
            self.assertEqual(report["session_cleanup"]["status"], "retained_after_error")
            self.assertFalse((directory / "receipt.json").exists())
        device.close.assert_not_called()

    def test_missing_real_session_fails_after_entry_and_never_synthesizes_receipt(self):
        device, _ = self.device()
        device._driver.session_id = None
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp) / "preparation"
            with self.assertRaisesRegex(prepare.AmazonPreparationError, "active Appium session"):
                prepare.prepare_in_session(device, self.tasks[2054], self.suite["checks"], self.locators, directory)
            report = json.loads((directory / "result.json").read_text())
            self.assertFalse(report["passed"])
            self.assertNotIn("session_id", report)
            self.assertFalse((directory / "receipt.json").exists())
        device.close.assert_not_called()

    def test_normal_initial_state_and_other_tasks_cannot_use_retained_helper(self):
        for state, task in (("baseline", self.tasks[2054]), ("entry", {**self.tasks[2054], "id": 2056})):
            with self.subTest(state=state, task=task["id"]), tempfile.TemporaryDirectory() as temp:
                device, _ = self.device()
                directory = Path(temp) / "preparation"
                with self.assertRaises(prepare.AmazonPreparationError):
                    prepare.prepare_in_session(device, task, self.suite["checks"], self.locators, directory, state)
                self.assertFalse(json.loads((directory / "result.json").read_text())["passed"])
                device.preflight.assert_not_called()
                device.execute_control.assert_not_called()
                device.close.assert_not_called()

    def test_measured_filter_dialog_is_allowed_but_unknown_overlay_is_not(self):
        for fixture in ("amazon-filters", "amazon-filter-bottom", "amazon-sort-menu", "amazon-sort-low-selected"):
            with self.subTest(fixture=fixture):
                prepare.guard_window(recorded(fixture))
                overlay = changed(fixture, lambda root: ET.SubElement(root, "node", {
                    "package": prepare.PACKAGE, "class": "android.app.Dialog", "text": "Unknown prompt"}))
                with self.assertRaisesRegex(prepare.AmazonPreparationError, "Unknown Amazon dialog"):
                    prepare.guard_window(overlay)
        unknown = changed("amazon-home", lambda root: ET.SubElement(root, "node", {
            "package": prepare.PACKAGE, "class": "android.app.Dialog"}))
        with self.assertRaisesRegex(prepare.AmazonPreparationError, "Unknown Amazon dialog"):
            prepare.guard_window(unknown)

    def test_recognized_filter_page_does_not_override_login_checkout_or_foreign_guards(self):
        for attrs in ({"package": prepare.PACKAGE, "resource-id": "ap_email"},
                      {"package": prepare.PACKAGE, "text": "Place your order"},
                      {"package": "foreign.app", "class": "android.app.Dialog"}):
            state = changed("amazon-sort-low-selected", lambda root: ET.SubElement(root, "node", attrs))
            with self.subTest(attrs=attrs), self.assertRaises(prepare.AmazonPreparationError):
                prepare.guard_window(state)

    def test_sort_tab_scrolling_stops_when_visible_and_handles_two_swipes(self):
        action = SORT_ENTRY_ACTIONS[1][1]
        for expected, initial, later in (
                (0, "amazon-filter-bottom", []),
                (2, "amazon-filters", [recorded("amazon-filters"), recorded("amazon-filter-bottom")])):
            with self.subTest(swipes=expected), tempfile.TemporaryDirectory() as temp:
                device = Mock()
                device.execute_control.return_value = {"success": True}
                device.capture.side_effect = later
                report = {}
                worker = prepare.AmazonPreparer(device, self.suite["checks"], self.locators,
                                                self.tasks[2055], temp, report)
                state = worker.reveal_sort_tab(recorded(initial), action)
                self.assertEqual(self.suite["checks"].check("amazon_filters_sort_tab", state)["status"], "true")
                self.assertEqual(device.execute_control.call_count, expected)
                self.assertEqual(device.capture.call_count, expected)
                self.assertTrue(all(row["action"]["op"] == "swipe" for row in report["actions"]))

    def test_sort_tab_scrolling_is_bounded_and_rejects_unknown_window(self):
        action = SORT_ENTRY_ACTIONS[1][1]
        unknown = changed("amazon-filters", lambda root: ET.SubElement(root, "node", {
            "package": prepare.PACKAGE, "class": "android.app.Dialog", "text": "Unexpected"}))
        for next_state, expected in ((recorded("amazon-filters"), MAX_SORT_TAB_SCROLLS), (unknown, 1),
                                     (recorded("amazon-home"), 1)):
            with self.subTest(expected=expected), tempfile.TemporaryDirectory() as temp:
                device = Mock()
                device.execute_control.return_value = {"success": True}
                device.capture.return_value = next_state
                worker = prepare.AmazonPreparer(device, self.suite["checks"], self.locators,
                                                self.tasks[2055], temp, {})
                with self.assertRaises(prepare.AmazonPreparationError):
                    worker.reveal_sort_tab(recorded("amazon-filters"), action)
                self.assertEqual(device.execute_control.call_count, expected)
                self.assertEqual(device.capture.call_count, expected)

    def test_preparer_requires_viewport_visibility_even_when_formal_tab_check_passes(self):
        clipped = recorded("amazon-sort-tab-clipped")
        self.assertEqual(self.suite["checks"].check("amazon_filters_sort_tab", clipped)["status"], "true")
        for expected in (2, 3):
            with self.subTest(scrolls=expected), tempfile.TemporaryDirectory() as temp:
                device = Mock()
                device.execute_control.return_value = {"success": True}
                device.capture.side_effect = [clipped] * (expected - 1) + [recorded("amazon-filter-bottom")]
                worker = prepare.AmazonPreparer(device, self.suite["checks"], self.locators,
                                                self.tasks[2055], temp, {})
                worker.reveal_sort_tab(clipped, SORT_ENTRY_ACTIONS[1][1])
                self.assertEqual(device.execute_control.call_count, expected)
                self.assertTrue(all(call.args[0]["op"] == "swipe" for call in device.execute_control.call_args_list))


if __name__ == "__main__":
    unittest.main()

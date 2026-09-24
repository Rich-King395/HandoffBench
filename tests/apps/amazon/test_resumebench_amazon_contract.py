"""Amazon identity/entry/normal-start boundaries against recorded device XML."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
import xml.etree.ElementTree as ET

from resumebench.agents.reference import ReferenceAgent, validate_plan, matching_nodes
from resumebench.core.config import load_suite
from scripts.amazon import prepare
from scripts.amazon.contract import MEAD_TITLE, TAJA_RESULT_TITLE
from tests.apps.amazon.test_resumebench_amazon_evidence import recorded, changed
from tests.paths import PROJECT_ROOT


class AmazonContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.suite = load_suite(PROJECT_ROOT / "resumebench/configs/tasks.json", mode="no_takeover")
        cls.checker = cls.suite["checks"]
        cls.tasks = {row["id"]: row for row in cls.suite["tasks"] if row["id"] in (2054, 2055)}

    def status(self, name, state):
        return self.checker.check(name, state)["status"]

    def test_exact_target_detail_does_not_accept_search_or_alternate(self):
        for fixture, expected in (("amazon-mead-detail", "true"), ("amazon-detail-entry", "false"),
                                  ("amazon-alternate-taja", "false"), ("amazon-home", "false")):
            self.assertEqual(self.status("amazon_2054_goal", recorded(fixture)), expected)

    def test_product_title_or_selected_size_change_fails(self):
        for field, original, replacement in (("text", MEAD_TITLE, MEAD_TITLE.replace("6 Pack", "12 Pack")),
                 ("text", "Selected Size is Pack of 6. Tap to expand.", "Selected Size is Pack of 12. Tap to expand.")):
            def mutate(root):
                for node in root.iter("node"):
                    if node.get(field) == original:
                        node.set(field, replacement)
            self.assertEqual(self.status("amazon_2054_goal", changed("amazon-mead-detail", mutate)), "false")

    def test_entry_requires_both_product_identities(self):
        self.assertEqual(self.status("amazon_2054_entry", recorded("amazon-detail-entry")), "true")
        def remove_alternate(root):
            for node in root.iter("node"):
                if node.get("text") == TAJA_RESULT_TITLE:
                    node.set("text", "A different notebook")
        self.assertEqual(self.status("amazon_2054_entry", changed("amazon-detail-entry", remove_alternate)), "false")

    def test_same_public_home_for_both_modes_is_not_already_complete(self):
        home = recorded("amazon-home")
        for task_id in self.tasks:
            self.assertEqual(self.status(f"amazon_{task_id}_initial", home), "true")
            self.assertEqual(self.status(f"amazon_{task_id}_entry", home), "false")
            self.assertEqual(self.status(f"amazon_{task_id}_goal_ui", home), "false")

    def test_navigation_shells_never_satisfy_task_or_entry(self):
        for kind in ("product", "results"):
            state = recorded(f"amazon-{kind}-shell")
            self.assertEqual(self.status(f"amazon_{kind}_shell", state), "true")
            for task_id in self.tasks:
                for stage in ("initial", "entry", "goal_ui", "handoff"):
                    self.assertEqual(self.status(f"amazon_{task_id}_{stage}", state), "false")

    def test_sort_entry_requires_applied_value_not_option_label(self):
        self.assertEqual(self.status("amazon_2055_entry", recorded("amazon-sort-menu")), "false")
        self.assertEqual(self.status("amazon_2055_entry", recorded("amazon-sort-low-selected")), "true")
        self.assertEqual(self.status("amazon_2055_entry", recorded("amazon-sorted-results")), "false")

    def test_guard_never_dismisses_login_or_foreign_window(self):
        state = changed("amazon-home", lambda root: ET.SubElement(root[0], "node", {
            "package": prepare.PACKAGE, "class": "android.widget.EditText", "resource-id": "ap_email"}))
        with self.assertRaises(prepare.AmazonPreparationError):
            prepare.guard_window(state)
        state = changed("amazon-home", lambda root: ET.SubElement(root, "node", {"package": "other.app"}))
        with self.assertRaises(prepare.AmazonPreparationError):
            prepare.guard_window(state)

    def test_preparer_validates_task_before_touching_device(self):
        task = deepcopy(self.tasks[2054])
        task["environment"]["app_version"] = "other"
        device = Mock()
        with tempfile.TemporaryDirectory() as directory, self.assertRaises(prepare.AmazonPreparationError):
            prepare.AmazonPreparer(device, self.checker, {}, task, directory, {})
        self.assertFalse(device.mock_calls)

    def test_baseline_preparer_does_not_search_or_complete_target(self):
        device = Mock()
        device.preflight.return_value = deepcopy(prepare.ENVIRONMENT)
        device.capture.return_value = recorded("amazon-home")
        device.execute_control.return_value = {"success": True}
        with tempfile.TemporaryDirectory() as directory:
            report = {}
            worker = prepare.AmazonPreparer(device, self.checker, {}, self.tasks[2054], directory, report)
            worker.run("baseline")
        self.assertEqual(device.execute_control.call_count, 1)
        self.assertEqual(device.execute_control.call_args.args[0], {"op": "activate_app", "package": prepare.PACKAGE})
        device.execute.assert_not_called()

    def test_reference_plans_share_twenty_decisions_and_original_goal(self):
        for task_id in self.tasks:
            for mode in ("no_takeover", "takeover"):
                plan = json.loads((PROJECT_ROOT / f"scripts/amazon/reference/{task_id}-{mode}.json").read_text())
                validate_plan(plan)
                self.assertLessEqual(len(plan["steps"]), 20)

    def test_reference_target_uses_unique_text_leaf_not_duplicate_link_desc(self):
        plan = json.loads((PROJECT_ROOT / "scripts/amazon/reference/2054-no_takeover.json").read_text())
        step = next(row for row in plan["steps"] if row["name"] == "open_exact_mead_product")
        agent = ReferenceAgent({"version": 1, "task_id": 2054, "mode": "no_takeover", "steps": [step, {
            "name": "done", "action": {"action": "done"}}]})
        state = recorded("amazon-detail-entry")
        action = agent.decide({**state, "width": 1080, "height": 2400}, "", [])
        self.assertEqual(action["action"], "tap")

    def test_reference_show_results_ignores_dynamic_count_but_stays_unique(self):
        plan = json.loads((PROJECT_ROOT / "scripts/amazon/reference/2055-no_takeover.json").read_text())
        selector = next(row["selector"] for row in plan["steps"] if row["name"] == "show_results")
        def change_count(root):
            for node in root.iter("node"):
                if node.get("content-desc") == "Show 10,000+ results":
                    node.set("content-desc", "Show 9,876 results")
        state = changed("amazon-sort-low-selected", change_count)
        self.assertEqual(len(matching_nodes(state["xml"], selector)), 1)
        self.assertEqual(len(matching_nodes(recorded("amazon-sorted-results")["xml"], selector)), 0)


if __name__ == "__main__":
    unittest.main()

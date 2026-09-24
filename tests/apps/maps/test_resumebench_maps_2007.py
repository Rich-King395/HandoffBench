"""Recorded Maps 2007 evidence plus explicitly synthetic counterexamples.

These are offline checker/flow tests, not device or Agent success claims.
"""

from tests.paths import PROJECT_ROOT
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

from resumebench.core.config import load_suite
from resumebench.core.takeover import execute_takeover

ROOT = PROJECT_ROOT
FIXTURES = ROOT / "tests/fixtures/maps_2007"
PACKAGE = "com.google.android.apps.maps"
PREFIX = PACKAGE + ":id/"


def recorded(name):
    state = json.loads((FIXTURES / (name + ".json")).read_text())
    state["xml"] = (FIXTURES / (name + ".xml")).read_text()
    return state


def mutate(name, change):
    state = recorded(name)
    tree = ET.fromstring(state["xml"])
    change(tree)
    state["xml"] = ET.tostring(tree, encoding="unicode")
    state["fixture_scope"] = "synthetic_mutation_of_recorded_xml"
    return state


def route_header(tree):
    return next(node for node in tree.iter("node") if node.get("pane-title", "").startswith("Start location, "))


def waypoint_editor(tree):
    return next(node for node in tree.iter("node") if node.get("resource-id") == PREFIX + "edit_waypoints_list")


def remove_nodes(tree, predicate):
    for parent in list(tree.iter()):
        for child in list(parent):
            if predicate(child):
                parent.remove(child)


class Maps2007Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.suite = load_suite(ROOT / "resumebench/configs/tasks.json", mode="takeover",
                               scenario_id="maps_2007_select_final_stop")
        cls.checker = cls.suite["checks"]

    def assert_status(self, check, state, status):
        verdict = self.checker.check("maps_2007_" + check, state)
        self.assertEqual(verdict["status"], status, verdict)

    def test_registered_task_loads_in_both_modes_without_historical_artifacts(self):
        ordinary = load_suite(ROOT / "resumebench/configs/tasks.json", mode="no_takeover")
        for mode, suite in (("no_takeover", ordinary), ("takeover", self.suite)):
            with self.subTest(mode=mode):
                task = next(task for task in suite["tasks"] if task["id"] == 2007)
                self.assertEqual(task["rule_key"], "maps_2007_goal")
                self.assertEqual(suite["checks"].required_evidence("maps_2007_goal"), set())
        self.assertEqual(self.suite["scenario"]["task_id"], 2007)
        self.assertEqual(self.suite["scenario"]["resume_checks"], ["maps_2007_goal"])

    def test_recorded_evidence_has_exact_source_hashes(self):
        manifest = json.loads((FIXTURES / "manifest.json").read_text())
        self.assertEqual(manifest["fixture_scope"], "recorded_device_evidence")
        self.assertEqual(len(manifest["fixtures"]), 8)
        for name, item in manifest["fixtures"].items():
            self.assertEqual(hashlib.sha256((FIXTURES / (name + ".xml")).read_bytes()).hexdigest(), item["xml_sha256"])

    def test_each_recorded_phase_passes_its_own_check(self):
        for name, check in (("baseline", "home"), ("entry", "entry"), ("search_blank", "stop_search_blank"),
                            ("suggestion", "bridge_suggestion"), ("handoff", "handoff"), ("goal", "goal")):
            with self.subTest(name=name):
                self.assert_status(check, recorded(name), "true")

    def test_initial_two_place_route_and_unsubmitted_editor_are_never_goal(self):
        self.assert_status("goal", recorded("baseline"), "false")
        for name in ("entry", "search_blank", "suggestion", "handoff", "handoff_transition"):
            with self.subTest(name=name):
                self.assert_status("goal", recorded(name), "error")
        self.assert_status("handoff", recorded("handoff_transition"), "false")

    def test_goal_rejects_swapped_rows_even_when_pane_title_still_looks_correct(self):
        def swap(tree):
            box = route_header(tree)
            rows = [n for n in box if n.get("clickable") == "true"]
            rows[1].set("index", "4")
            rows[2].set("index", "2")
            box.remove(rows[1]); box.append(rows[1])
        self.assert_status("goal", mutate("goal", swap), "false")

    def test_goal_rejects_wrong_name_with_good_pane_title_and_wrong_title_with_good_rows(self):
        def wrong_row(tree):
            row = next(n for n in route_header(tree).iter("node") if n.get("text") == "Golden Gate Bridge")
            row.set("text", "Golden Gate Bridge Vista Point")
            row.set("content-desc", "Destination, Golden Gate Bridge Vista Point")
        def wrong_title(tree):
            route_header(tree).set("pane-title", "Start location, Ferry Building, Golden Gate Bridge, Destination, Palace of Fine Arts")
        for change in (wrong_row, wrong_title):
            with self.subTest(change=change.__name__):
                self.assert_status("goal", mutate("goal", change), "false")

    def test_goal_rejects_duplicate_extra_missing_rows_and_second_route_header(self):
        def extra(tree):
            box = route_header(tree)
            row = deepcopy(next(n for n in box if n.get("index") == "4"))
            row.set("index", "6")
            box.append(row)
        def missing(tree):
            box = route_header(tree)
            box.remove(next(n for n in box if n.get("index") == "2"))
        def second_header(tree):
            tree[0].append(deepcopy(route_header(tree)))
        for change in (extra, missing):
            with self.subTest(change=change.__name__):
                self.assert_status("goal", mutate("goal", change), "false")
        self.assert_status("goal", mutate("goal", second_header), "error")

    def test_goal_rejects_walking_or_multiple_selected_modes(self):
        def walk(tree):
            for node in tree.iter("node"):
                if node.get("content-desc", "").startswith("Driving mode:"):
                    node.set("selected", "false")
                elif node.get("content-desc", "").startswith("Walking mode:"):
                    node.set("selected", "true")
        def both(tree):
            next(n for n in tree.iter("node") if n.get("content-desc", "").startswith("Walking mode:")).set("selected", "true")
        for change in (walk, both):
            self.assert_status("goal", mutate("goal", change), "false")

    def test_goal_rejects_unavailable_route_controls_summary_or_navigation(self):
        def missing_preview(tree):
            remove_nodes(tree, lambda n: n.get("class") == "android.widget.Button" and n.get("content-desc") == "Preview driving navigation")
        def missing_summary(tree):
            remove_nodes(tree, lambda n: n.get("resource-id") == PREFIX + "trip_details_summary_header")
        def navigating(tree):
            ET.SubElement(tree[0], "node", {"package": PACKAGE, "content-desc": "Exit navigation"})
        def unsubmitted(tree):
            ET.SubElement(tree[0], "node", {"package": PACKAGE, "class": "android.widget.Button", "text": "Done"})
        for change in (missing_preview, missing_summary, navigating, unsubmitted):
            with self.subTest(change=change.__name__):
                self.assert_status("goal", mutate("goal", change), "false")

    def test_dynamic_duration_and_distance_remain_valid(self):
        def change(tree):
            summary = next(n for n in tree.iter("node") if n.get("resource-id") == PREFIX + "trip_details_summary_header")
            fields = [n for n in summary.iter("node") if n.get("class") == "android.widget.TextView"]
            fields[0].set("text", "1 hr 4 min")
            fields[1].set("text", "(8.9 km)")
        self.assert_status("goal", mutate("goal", change), "true")

    def test_handoff_requires_exact_four_rows_including_one_empty_append_placeholder(self):
        def extra(tree):
            box = waypoint_editor(tree)
            row = deepcopy(box[2]); row.set("index", "4"); box.append(row)
        def fill_placeholder(tree):
            box = waypoint_editor(tree)
            next(n for n in box[3].iter("node") if n.get("text") == "Choose destination").set("text", "Golden Gate Bridge")
        def swap(tree):
            box = waypoint_editor(tree)
            box[1].set("index", "2"); box[2].set("index", "1")
        def hide_extra_possible(tree):
            waypoint_editor(tree).set("scrollable", "true")
        for change in (extra, fill_placeholder, swap, hide_extra_possible):
            with self.subTest(change=change.__name__):
                self.assert_status("handoff", mutate("handoff", change), "false")

    def test_entry_rejects_different_existing_stop_or_already_populated_last_stop(self):
        def wrong_existing(tree):
            next(n for n in waypoint_editor(tree).iter("node") if n.get("text") == "Palace of Fine Arts").set("text", "Different place")
        def populated(tree):
            next(n for n in waypoint_editor(tree).iter("node") if n.get("text") == "Choose destination").set("text", "Golden Gate Bridge")
        for change in (wrong_existing, populated):
            self.assert_status("entry", mutate("entry", change), "false")

    def test_suggestion_requires_exact_name_address_and_unique_clickable_row(self):
        def wrong_address(tree):
            next(n for n in tree.iter("node") if n.get("text") == "Golden Gate Bridge, San Francisco, CA").set("text", "San Francisco, CA")
        def duplicate(tree):
            row = next(n for n in tree.iter("node") if n.get("class") == "android.widget.LinearLayout" and n.get("clickable") == "true"
                       and any(x.get("text") == "Golden Gate Bridge, San Francisco, CA" for x in n.iter("node")))
            tree[0].append(deepcopy(row))
        for change in (wrong_address, duplicate):
            self.assert_status("bridge_suggestion", mutate("suggestion", change), "false")

    def test_unusable_terminal_evidence_returns_error(self):
        for state in ({}, {"xml": "broken"}, {**recorded("goal"), "activity": ["other.app/.Main"]}):
            self.assert_status("goal", state, "error")

    def test_flow_uses_three_actions_waits_through_transition_and_never_submits(self):
        suite = self.suite
        recorder = Mock()
        recorder.capture.side_effect = [recorded(name) for name in ("entry", "search_blank", "suggestion", "handoff_transition", "handoff")]
        recorder.execute_control.return_value = {"success": True}
        with patch("resumebench.core.takeover.time.sleep"):
            result = execute_takeover(device=Mock(), checker=suite["checks"], flow=suite["flow"], recorder=recorder)
        self.assertEqual(result["status"], "VALID", result)
        self.assertEqual(result["agent_calls"], 0)
        self.assertEqual(recorder.execute_control.call_count, 3)
        actions = [call.args[1] for call in recorder.execute_control.call_args_list]
        self.assertEqual([item["op"] for item in actions], ["click", "input", "click"])
        self.assertEqual(actions[1]["text"], "Golden Gate Bridge")
        self.assertNotIn("Done", json.dumps(actions))
        self.assertNotIn("coords", json.dumps(actions))

    def test_flow_failed_click_is_invalid_without_retry(self):
        suite = self.suite
        recorder = Mock()
        recorder.capture.return_value = recorded("entry")
        recorder.execute_control.return_value = {"success": False}
        result = execute_takeover(device=Mock(), checker=suite["checks"], flow=suite["flow"], recorder=recorder)
        self.assertEqual(result["status"], "TAKEOVER_INVALID")
        self.assertEqual(recorder.execute_control.call_count, 1)


if __name__ == "__main__":
    unittest.main()

"""Maps 2007 preparation on recorded UI with explicit synthetic negatives.

The real registered Checker evaluates page classification; tests never contact
an emulator or replace its three-valued behavior with a boolean stub.
"""

from tests.paths import PROJECT_ROOT
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

from resumebench.core.config import load_suite
from scripts.maps import prepare_maps_2007 as prep

ROOT = PROJECT_ROOT
FIXTURES = ROOT / "tests/fixtures/maps_2007_preparation"
OLD_FIXTURES = ROOT / "tests/fixtures/maps_157_preparation"


def recorded(name):
    folder, key = (OLD_FIXTURES, name[4:]) if name.startswith("old_") else (FIXTURES, name)
    state = json.loads((folder / (key + ".json")).read_text())
    state["xml"] = (folder / (key + ".xml")).read_text()
    return state


def altered(name, callback):
    state = recorded(name)
    tree = ET.fromstring(state["xml"])
    callback(tree)
    state["xml"] = ET.tostring(tree, encoding="unicode")
    state["fixture_scope"] = "synthetic_mutation_of_recorded_xml"
    return state


class FakeDevice:
    def __init__(self, states):
        self.states, self.index, self.actions = list(states), 0, []
        self.preflight = Mock(return_value={"read_only_location_verified": True})

    def capture(self, directory, deadline=None):
        state = deepcopy(self.states[min(self.index, len(self.states) - 1)])
        self.index += 1
        return state

    def execute_control(self, action, deadline=None):
        self.actions.append(deepcopy(action))
        return {"success": True}


class MapsStopPreparationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        suite = load_suite(ROOT / "resumebench/configs/tasks.json", mode="no_takeover")
        cls.checker = suite["checks"]
        cls.task = next(task for task in suite["tasks"] if task["id"] == 2007)

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory, self.clock = Path(directory.name), 100.0
        monotonic = patch.object(prep.time, "monotonic", side_effect=lambda: self.clock)
        sleep = patch.object(prep.time, "sleep", side_effect=self.advance)
        monotonic.start()
        sleep.start()
        self.addCleanup(monotonic.stop)
        self.addCleanup(sleep.stop)

    def advance(self, seconds):
        self.clock += seconds

    def helper(self, states):
        device, report = FakeDevice(states), {}
        return prep.Maps2007Preparer(device, self.checker, self.directory, report), device, report

    def test_recordings_keep_source_hashes(self):
        manifest = json.loads((FIXTURES / "manifest.json").read_text())
        for name, item in manifest["fixtures"].items():
            self.assertEqual(hashlib.sha256((FIXTURES / (name + ".xml")).read_bytes()).hexdigest(), item["xml_sha256"])
            self.assertEqual(item["fixture_scope"], "recorded_device_evidence")

    def test_real_checker_recognizes_home_search_cards_editors_and_submitted_routes(self):
        expected = {
            "old_baseline": "maps_home", "old_entry": "maps_entry", "old_route": "maps_route",
            "palace_search": "maps_2007_task_search", "origin_search": "maps_2007_task_search",
            "ferry_search": "maps_2007_task_search", "bridge_search": "maps_2007_task_search",
            "palace_card": "maps_2007_palace_card", "palace_return_card": "maps_2007_palace_card",
            "palace_route": "maps_2007_two_stop_route", "route_loading": "maps_2007_two_stop_route",
            "baseline": "maps_2007_home", "entry": "maps_2007_entry",
            "handoff": "maps_2007_handoff", "goal": "maps_2007_goal"}
        for name, kind in expected.items():
            with self.subTest(name=name):
                self.assertEqual(prep.classify(recorded(name), self.checker), kind)
        unsupported = self.checker.check("maps_2007_goal", recorded("old_baseline"))
        self.assertEqual(unsupported["status"], "error")
        self.assertEqual(unsupported["reason"], "unsupported_terminal_view")

    def test_other_checker_errors_are_not_treated_as_nonmatching_pages(self):
        checker = Mock(wraps=self.checker)
        checker.check.side_effect = lambda name, state: ({"status": "error", "reason": "xml_error"}
                                                       if name == "maps_route" else self.checker.check(name, state))
        with self.assertRaisesRegex(prep.MapsPreparationError, "unavailable"):
            prep.classify(recorded("old_baseline"), checker)

    def test_exact_suggestions_exclude_transit_and_reject_duplicates_or_wrong_addresses(self):
        ferry = prep.base.guarded_tree(recorded("ferry_search"))
        self.assertTrue(prep.exact_suggestion(ferry, prep.FERRY, prep.FERRY_ADDRESS, exclude_transit=True))
        with self.assertRaisesRegex(prep.MapsPreparationError, "ambiguous"):
            prep.exact_suggestion(ferry, prep.FERRY, prep.FERRY_ADDRESS)
        exact = next(n for n in ferry.iter("node") if n.get("class") == "android.widget.LinearLayout"
                     and n.get("clickable") == "true" and any(c.get("text") == prep.FERRY for c in n.iter("node"))
                     and not any(c.get("content-desc") == "Transit station" for c in n.iter("node")))
        ferry[0].append(deepcopy(exact))
        with self.assertRaisesRegex(prep.MapsPreparationError, "ambiguous"):
            prep.exact_suggestion(ferry, prep.FERRY, prep.FERRY_ADDRESS, exclude_transit=True)
        palace = altered("palace_search", lambda tree: [n.set("text", "Different city") for n in tree.iter("node")
                                                        if n.get("text") == prep.PALACE_ADDRESS])
        self.assertFalse(prep.exact_suggestion(prep.base.guarded_tree(palace), prep.PALACE, prep.PALACE_ADDRESS))

    def test_unknown_query_route_destination_or_extra_waypoint_prevents_back(self):
        cases = [altered("ferry_search", lambda tree: [n.set("text", "Private address") for n in tree.iter("node")
                                                      if n.get("resource-id") == prep.PREFIX + "search_omnibox_edit_text"]),
                 altered("palace_route", lambda tree: [n.set("text", "Wrong place") for n in tree.iter("node")
                                                       if n.get("content-desc") == "Destination, Palace of Fine Arts"])]

        def extra_row(tree):
            parents = {child: parent for parent in tree.iter() for child in parent}
            endpoint = next(n for n in tree.iter("node") if n.get("content-desc") == "Destination, Palace of Fine Arts")
            row = parents[endpoint]
            parents[row].append(deepcopy(row))
        cases.append(altered("palace_route", extra_row))
        for state in cases:
            helper, device, _ = self.helper([state])
            with self.assertRaises(prep.MapsPreparationError):
                helper.run("baseline", self.task)
            self.assertEqual(device.actions, [{"op": "activate_app", "package": prep.PACKAGE}])

    def test_menu_allowed_only_after_controlled_open_and_exact_recorded_contents(self):
        self.assertIsNotNone(prep.exact_overflow_tree(recorded("overflow")))
        for state in [recorded("overflow"), altered("overflow", lambda tree: ET.SubElement(tree[0], "node", {
                "class": "android.widget.TextView", "package": prep.PACKAGE, "text": "Unexpected item"}))]:
            helper, device, _ = self.helper([state])
            with self.assertRaises(prep.MapsPreparationError):
                helper.run("entry", self.task)
            self.assertFalse(any(action["op"] == "back" for action in device.actions))
        changed = altered("overflow", lambda tree: [n.set("text", "Delete route") for n in tree.iter("node")
                                                    if n.get("text") == "Add stop"])
        with self.assertRaises(prep.MapsPreparationError):
            prep.exact_overflow_tree(changed)

    def test_baseline_rebuilds_exact_two_stop_route_and_waits_through_loading(self):
        sequence = ["old_baseline", "old_baseline", "old_baseline", "palace_search", "palace_search",
                    "palace_card", "palace_route", "origin_search", "ferry_search", "route_loading", "baseline"]
        helper, device, report = self.helper([recorded(name) for name in sequence])
        helper.run("baseline", self.task)
        self.assertEqual(report["final_check"], "maps_2007_home")
        self.assertTrue(report["rebuilt_two_stop_route"])
        self.assertEqual([a["text"] for a in device.actions if a["op"] == "input"], [prep.PALACE_QUERY, prep.FERRY_QUERY])
        self.assertEqual(device.actions[-1]["target"]["value"], prep.FERRY_SUGGESTION)
        self.assertEqual(len(device.actions), 9)
        self.assertNotIn("coords", json.dumps(device.actions))
        self.assertNotIn('"Done"', json.dumps(device.actions))

    def test_prior_three_stop_result_is_backed_out_and_not_reused_for_entry(self):
        sequence = ["goal", "goal", "palace_return_card", "old_entry", "old_baseline", "old_baseline",
                    "palace_search", "palace_search", "palace_card", "palace_route", "origin_search", "ferry_search",
                    "baseline", "overflow", "entry"]
        helper, device, report = self.helper([recorded(name) for name in sequence])
        state = helper.run("entry", self.task)
        self.assertEqual(prep.classify(state, self.checker), "maps_2007_entry")
        self.assertEqual(sum(a["op"] == "back" for a in device.actions), 3)
        self.assertEqual(sum(a["op"] == "input" for a in device.actions), 2)
        self.assertEqual(report["final_check"], "maps_2007_entry")
        self.assertIn('@text="Add stop"', device.actions[-1]["target"]["value"])

    def test_known_back_loop_bounded_and_unknown_intermediate_page_stops(self):
        helper, device, _ = self.helper([recorded("handoff")])
        with self.assertRaisesRegex(prep.MapsPreparationError, "eight Back"):
            helper.home(recorded("handoff"))
        self.assertEqual(len(device.actions), 8)
        unknown = {**recorded("palace_card"), "xml": '<hierarchy><node package="' + prep.PACKAGE + '" text="Unknown"/></hierarchy>'}
        helper, device, _ = self.helper([unknown])
        with self.assertRaisesRegex(prep.MapsPreparationError, "unknown or ambiguous"):
            helper.home(recorded("goal"))
        self.assertEqual(device.actions, [{"op": "back"}])

    def test_task_contract_preflight_and_unknown_dialogs_prevent_mutations(self):
        wrong = deepcopy(self.task)
        wrong["rule_key"] = "maps_route"
        helper, device, _ = self.helper([recorded("old_baseline")])
        with self.assertRaises(prep.MapsPreparationError):
            helper.run("baseline", wrong)
        device.preflight.assert_not_called()
        self.assertEqual(device.actions, [])
        helper, device, _ = self.helper([recorded("old_baseline")])
        device.preflight.side_effect = RuntimeError("Wrong location")
        with self.assertRaises(RuntimeError):
            helper.run("baseline", self.task)
        self.assertEqual(device.actions, [])
        for attrs in ({"package": "com.android.permissioncontroller"},
                      {"package": prep.PACKAGE, "class": "android.app.Dialog"},
                      {"package": prep.PACKAGE, "content-desc": "Exit navigation"}):
            state = altered("palace_card", lambda tree, attrs=attrs: ET.SubElement(tree[0], "node", attrs))
            with self.assertRaises(prep.MapsPreparationError):
                prep.classify(state, self.checker)


if __name__ == "__main__":
    unittest.main()

"""Maps 157 preparation boundaries, using recordings and synthetic negatives."""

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
from scripts.maps import prepare_maps_157 as prep

ROOT = PROJECT_ROOT
FIXTURES = ROOT / "tests/fixtures/maps_157_preparation"


def recorded(name):
    state = json.loads((FIXTURES / (name + ".json")).read_text())
    state["xml"] = (FIXTURES / (name + ".xml")).read_text()
    return state


def altered(name, callback):
    state = recorded(name)
    tree = ET.fromstring(state["xml"])
    callback(tree)
    state["xml"] = ET.tostring(tree, encoding="unicode")
    state["fixture_scope"] = "synthetic_mutation_of_recorded_xml"
    return state


class FakeMapsDevice:
    def __init__(self, states):
        self.states = list(states)
        self.index = 0
        self.actions = []
        self.preflight = Mock(return_value={"read_only_location_verified": True})
        self.action_result = {"success": True}
        self.capture_deadlines = []

    def capture(self, directory, deadline=None):
        self.capture_deadlines.append(deadline)
        state = deepcopy(self.states[min(self.index, len(self.states) - 1)])
        self.index += 1
        return state

    def execute_control(self, action, deadline=None):
        self.actions.append(deepcopy(action))
        return self.action_result


class MapsPreparationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        suite = load_suite(ROOT / "resumebench/configs/tasks.json", mode="no_takeover")
        cls.checker = suite["checks"]
        cls.task = next(task for task in suite["tasks"] if task["id"] == 157)

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.clock = 100.0
        self.monotonic = patch.object(prep.time, "monotonic", side_effect=lambda: self.clock)
        self.sleep = patch.object(prep.time, "sleep", side_effect=self.advance_clock)
        self.monotonic.start()
        self.sleep.start()
        self.addCleanup(self.monotonic.stop)
        self.addCleanup(self.sleep.stop)

    def advance_clock(self, seconds):
        self.clock += seconds

    def helper(self, states):
        device = FakeMapsDevice(states)
        report = {}
        helper = prep.MapsPreparer(device, self.checker, Path(self.directory.name), report)
        return helper, device, report

    def test_recording_sources_and_hashes_are_explicit(self):
        manifest = json.loads((FIXTURES / "manifest.json").read_text())
        self.assertEqual(manifest["fixture_scope"], "recorded_device_evidence")
        self.assertEqual(len(manifest["fixtures"]), 6)
        for name, source in manifest["fixtures"].items():
            self.assertEqual(hashlib.sha256((FIXTURES / (name + ".xml")).read_bytes()).hexdigest(), source["xml_sha256"])

    def test_known_home_place_gallery_route_and_search_are_recognized_from_actual_xml(self):
        for name, expected in (("baseline", "maps_home"), ("entry", "maps_entry"), ("expanded", "maps_expanded"),
                               ("gallery", "maps_gallery"), ("route", "maps_route"), ("search", "maps_task_search")):
            with self.subTest(name=name):
                self.assertEqual(prep.classify(recorded(name), self.checker), expected)

    def test_wrong_destination_or_query_is_not_silently_backed_out_of(self):
        def change_route(tree):
            for node in tree.iter("node"):
                if node.get("content-desc") == "Destination, Golden Gate Bridge":
                    node.set("text", "Golden Gate Bridge Vista Point")
                    node.set("content-desc", "Destination, Golden Gate Bridge Vista Point")

        def change_search(tree):
            next(node for node in tree.iter("node") if node.get("resource-id") == prep.PREFIX +
                 "search_omnibox_edit_text").set("text", "Unrelated personal address")

        for state in (altered("route", change_route), altered("search", change_search)):
            helper, device, _ = self.helper([state])
            with self.assertRaises(prep.MapsPreparationError):
                helper.run("baseline", self.task)
            self.assertEqual(device.actions, [{"op": "activate_app", "package": prep.PACKAGE}])

    def test_foreign_activity_dialog_popup_or_active_navigation_prevents_back(self):
        cases = []
        foreign = recorded("entry")
        foreign["activity"] = ["other.app/.Main"]
        cases.append(foreign)
        for attributes in ({"class": "android.app.Dialog", "package": prep.PACKAGE},
                           {"resource-id": "android:id/message", "package": prep.PACKAGE},
                           {"class": "android.widget.ListView", "package": prep.PACKAGE},
                           {"content-desc": "Exit navigation", "package": prep.PACKAGE},
                           {"package": "com.android.permissioncontroller"}):
            cases.append(altered("entry", lambda tree, a=attributes: ET.SubElement(tree[0], "node", a)))
        cases.append(altered("entry", lambda tree: ET.SubElement(tree, "node", {"package": prep.PACKAGE})))
        for state in cases:
            with self.subTest(state=state["activity"]):
                helper, device, _ = self.helper([state])
                with self.assertRaises(prep.MapsPreparationError):
                    helper.run("baseline", self.task)
                self.assertFalse(any(action["op"] == "back" for action in device.actions))

    def test_environment_or_location_preflight_failure_prevents_all_ui_actions(self):
        helper, device, _ = self.helper([recorded("baseline")])
        device.preflight.side_effect = RuntimeError("Wrong app version or GPS location")
        with self.assertRaises(RuntimeError):
            helper.run("baseline", self.task)
        self.assertEqual(device.actions, [])
        self.assertEqual(device.index, 0)

    def test_calibration_contract_cannot_be_relaxed_by_custom_task_config(self):
        for field, value in (("app_version", "newer"), ("locale", "zh-CN"), ("android_api", 35),
                             ("location", {"latitude": 0, "longitude": 0, "tolerance_m": 10_000_000})):
            task = deepcopy(self.task)
            task["environment"][field] = value
            helper, device, _ = self.helper([recorded("baseline")])
            with self.subTest(field=field), self.assertRaises(prep.MapsPreparationError):
                helper.run("baseline", task)
            device.preflight.assert_not_called()
            self.assertEqual(device.actions, [])

    def test_gallery_returns_through_known_pages_and_recentered_home_without_data_reset(self):
        helper, device, report = self.helper([recorded(name) for name in ("gallery", "gallery", "expanded", "entry", "baseline", "baseline")])
        state = helper.run("baseline", self.task)
        self.assertEqual(prep.classify(state, self.checker), "maps_home")
        self.assertEqual([action["op"] for action in device.actions], ["activate_app", "back", "back", "back", "click"])
        self.assertEqual(device.actions[-1]["target"], {"by": "id", "value": prep.PREFIX + "mylocation_button"})
        self.assertEqual(report["final_check"], "maps_home")
        self.assertEqual(device.preflight.call_count, 1)

    def test_route_to_home_is_supported_only_when_each_intermediate_page_is_known(self):
        unknown = recorded("entry")
        unknown["xml"] = '<hierarchy><node package="' + prep.PACKAGE + '" class="android.view.View" text="Unknown page"/></hierarchy>'
        helper, device, _ = self.helper([recorded("route"), recorded("route"), unknown])
        with self.assertRaises(prep.MapsPreparationError):
            helper.run("baseline", self.task)
        self.assertEqual([a["op"] for a in device.actions], ["activate_app", "back"])

    def test_recognized_back_loop_has_a_hard_bound(self):
        helper, device, _ = self.helper([recorded("gallery")])
        with self.assertRaisesRegex(prep.MapsPreparationError, "eight Back"):
            helper.run("baseline", self.task)
        self.assertEqual(sum(action["op"] == "back" for action in device.actions), 8)

    def test_entry_creation_chooses_exact_suggestion_without_enter_or_pixel_coordinates(self):
        helper, device, report = self.helper([recorded(name) for name in ("baseline", "baseline", "baseline", "search", "search", "entry")])
        helper.run("entry", self.task)
        self.assertEqual([action["op"] for action in device.actions], ["activate_app", "click", "click", "input", "click"])
        self.assertEqual(device.actions[-1]["target"], {"by": "xpath", "value": prep.SUGGESTION_XPATH})
        self.assertEqual(device.actions[-2]["text"], "Golden Gate Bridge")
        self.assertNotIn("coords", json.dumps(device.actions))
        self.assertEqual(report["final_check"], "maps_entry")

    def test_activation_waits_for_stale_calendar_tree_and_lagging_activity(self):
        stale_tree = recorded("baseline")
        stale_tree["xml"] = '<hierarchy><node package="com.google.android.calendar" class="android.widget.FrameLayout"/></hierarchy>'
        stale_tree["fixture_scope"] = "synthetic_activation_race_calendar_xml_with_maps_activity"
        stale_activity = recorded("baseline")
        stale_activity["activity"] = ["com.google.android.calendar/.AllInOneActivity"]
        states = [stale_tree, stale_activity, recorded("baseline"), recorded("baseline"), recorded("baseline")]
        helper, device, report = self.helper(states)
        helper.run("baseline", self.task)
        checks = [item for item in report["checks"] if item["name"] == "activation_window_consistency"]
        self.assertEqual([item["consecutive"] for item in checks], [0, 0, 1, 2])
        self.assertEqual([action["op"] for action in device.actions], ["activate_app", "click"])
        self.assertEqual(device.index, 5)
        self.assertEqual(device.capture_deadlines[:4], [125.0] * 4)

    def test_activation_requires_consecutive_matching_observations(self):
        stale = recorded("entry")
        stale["xml"] = '<hierarchy><node package="com.google.android.calendar"/></hierarchy>'
        helper, device, report = self.helper([recorded("entry"), stale, recorded("baseline"), recorded("baseline")])
        state = helper.wait_activated()
        self.assertEqual(prep.classify(state, self.checker), "maps_home")
        self.assertEqual([item["consecutive"] for item in report["checks"]], [1, 0, 1, 2])
        self.assertEqual(device.actions, [])

    def test_activation_permanent_package_mismatch_times_out_without_retry_or_back(self):
        stale = recorded("entry")
        stale["xml"] = '<hierarchy><node package="com.google.android.calendar"/></hierarchy>'
        helper, device, _ = self.helper([stale])
        with self.assertRaisesRegex(prep.MapsPreparationError, "bounded activation wait"):
            helper.run("baseline", self.task)
        self.assertEqual(device.actions, [{"op": "activate_app", "package": prep.PACKAGE}])
        self.assertEqual(self.clock, 125.0)
        self.assertEqual(device.index, 100)
        self.assertTrue(all(deadline == 125.0 for deadline in device.capture_deadlines))

    def test_activation_agreement_does_not_whitelist_unknown_maps_page(self):
        unknown = recorded("entry")
        unknown["xml"] = '<hierarchy><node package="' + prep.PACKAGE + '" class="android.view.View" text="Unknown page"/></hierarchy>'
        helper, device, _ = self.helper([unknown])
        with self.assertRaisesRegex(prep.MapsPreparationError, "unknown or ambiguous"):
            helper.run("baseline", self.task)
        self.assertEqual(device.actions, [{"op": "activate_app", "package": prep.PACKAGE}])
        self.assertEqual(device.index, 2)

    def test_activation_wait_respects_shorter_preparation_deadline(self):
        stale = recorded("entry")
        stale["activity"] = ["other.app/.Main"]
        helper, device, _ = self.helper([stale])
        helper.deadline = 100.5
        with self.assertRaisesRegex(prep.MapsPreparationError, "bounded activation wait"):
            helper.wait_activated()
        self.assertEqual(device.capture_deadlines, [100.5, 100.5])
        self.assertEqual(device.actions, [])

    def test_exact_suggestion_rejects_name_only_wrong_address_and_duplicate_candidates(self):
        self.assertTrue(prep.exact_suggestion(prep.guarded_tree(recorded("search"))))
        def wrong_address(tree):
            for node in tree.iter("node"):
                if node.get("text") == prep.ADDRESS:
                    node.set("text", "Different city")

        self.assertFalse(prep.exact_suggestion(prep.guarded_tree(altered("search", wrong_address))))
        tree = prep.guarded_tree(recorded("search"))
        exact = next(node for node in tree.iter("node") if node.get("class") == "android.widget.LinearLayout"
                     and node.get("clickable") == "true" and any(child.get("text") == prep.ADDRESS for child in node.iter("node")))
        tree[0].append(deepcopy(exact))
        with self.assertRaisesRegex(prep.MapsPreparationError, "ambiguous"):
            prep.exact_suggestion(tree)

    def test_failed_mutation_is_not_retried_or_marked_completed(self):
        helper, device, report = self.helper([recorded("baseline")])
        device.action_result = {"success": False}
        with self.assertRaises(prep.MapsPreparationError):
            helper.run("baseline", self.task)
        self.assertEqual(len(device.actions), 1)
        self.assertEqual(report["actions"][0]["status"], "attempted")
        self.assertEqual(device.index, 0)

    def test_unavailable_suggestion_wait_is_bounded_without_any_click(self):
        state = altered("search", lambda tree: [node.set("text", "Wrong address") for node in tree.iter("node")
                                               if node.get("text") == prep.ADDRESS])
        helper, device, _ = self.helper([state])
        clock = [100.0]
        helper.deadline = 101.0
        with patch.object(prep.time, "monotonic", side_effect=lambda: clock[0]), patch.object(
                prep.time, "sleep", side_effect=lambda seconds: clock.__setitem__(0, clock[0] + seconds)):
            with self.assertRaises(prep.MapsPreparationError):
                helper.wait(lambda s, tree: prep.exact_suggestion(tree), "suggestion", seconds=1)
        self.assertEqual(device.actions, [])
        self.assertLessEqual(device.index, 4)


if __name__ == "__main__":
    unittest.main()

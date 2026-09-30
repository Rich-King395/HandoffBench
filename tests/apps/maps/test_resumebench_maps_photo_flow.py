"""Recorded Maps server-layout variants and strict photo-grid handoff checks."""
from copy import deepcopy
import hashlib
import json
import re
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

from tests.paths import PROJECT_ROOT
from resumebench.core.config import load_suite
from resumebench.core.takeover import execute_takeover, scroll_evidence

FIXTURES = PROJECT_ROOT / "tests/fixtures/maps_157_photo_tab"
PREFIX = "com.google.android.apps.maps:id/"
LEGACY_CAPTURES = PROJECT_ROOT / "tests/fixtures/recorded_inputs/maps_157/captures"
CAROUSEL_FIXTURES = PROJECT_ROOT / "tests/fixtures/maps_157_photo_carousel"

# Independent declared-selector expectation. The helper below examines recorded
# control sets; it deliberately does not claim to execute an XPath engine.
PHOTO_ENTRY_XPATH = (
    './descendant-or-self::*[@resource-id="com.google.android.apps.maps:id/action_bar_root"][count(.//*[@resource-id="com.google.android.apps.maps:id/photos_tab_view"])=1 and count(.//*[@content-desc="Photos"])=1]'
    '//*[@resource-id="com.google.android.apps.maps:id/photos_tab_view" and @enabled="true"]'
    '//android.widget.TextView[@content-desc="Photos" and @text="PHOTOS" and @enabled="true"]'
)
PHOTO_ENTRY_SELECTOR = {"by": "xpath", "value": PHOTO_ENTRY_XPATH,
                        "within": {"by": "id", "value": PREFIX + "action_bar_root"}}


def photo_control_candidates(scope):
    """Identify recorded affordances, not an XPath parser or Appium emulator."""
    nodes = [node for node in scope.iter("node") if node is not scope]
    tabs = [node for node in nodes if node.get("resource-id") == PREFIX + "photos_tab_view"]
    labels = [node for node in nodes if node.get("content-desc") == "Photos"]
    if tabs or labels:
        if len(tabs) != 1 or len(labels) != 1 or tabs[0].get("enabled") != "true":
            return []
        label = labels[0]
        if (label not in list(tabs[0].iter("node"))[1:] or label.get("enabled") != "true"
                or label.get("text") != "PHOTOS" or label.get("class") != "android.widget.TextView"):
            return []
        return [label]
    return []


def recorded(name):
    state = json.loads((FIXTURES / (name + ".json")).read_text())
    state["xml"] = (FIXTURES / (name + ".xml")).read_text()
    return state


def legacy_recorded(name):
    source = LEGACY_CAPTURES / name
    state = json.loads((source / "state.json").read_text())
    state["xml"] = (source / "ui.xml").read_text()
    return state


def carousel_recorded(name):
    state = json.loads((CAROUSEL_FIXTURES / (name + ".json")).read_text())
    state["xml"] = (CAROUSEL_FIXTURES / (name + ".xml")).read_text()
    return state


class MapsPhotoFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        suite = load_suite(PROJECT_ROOT / "resumebench/configs/tasks.json",
                           mode="takeover", scenario_id="maps_157_inspect_place")
        cls.checker, cls.flow = suite["checks"], suite["flow"]

    def test_recordings_retain_sources_and_hashes(self):
        for directory in (FIXTURES, CAROUSEL_FIXTURES):
            manifest = json.loads((directory / "manifest.json").read_text())
            self.assertEqual(manifest["fixture_scope"], "recorded_device_evidence")
            for name, source in manifest["fixtures"].items():
                self.assertEqual(hashlib.sha256((directory / (name + ".xml")).read_bytes()).hexdigest(),
                                 source["xml_sha256"])

    def test_recorded_xpath_direct_photos_branch_is_retained_without_cover_fallback(self):
        recorded_query = json.loads((FIXTURES / "xpath_probe.json").read_text())
        self.assertEqual(recorded_query["fixture_scope"], "recorded_appium_xpath_queries")
        probes = {item["name"]: item for item in recorded_query["probes"]}
        self.assertEqual(probes["original_self"]["matches"], [])
        valid = probes["descendant_or_self_root"]
        self.assertEqual(valid["xpath"].split(" | ")[0],
                         self.flow["locators"]["maps_photos_tab"]["value"])
        self.assertNotIn('@content-desc="Photo"', PHOTO_ENTRY_XPATH)
        self.assertEqual(valid["matches"], [{"displayed": True, "enabled": True,
                                            "description": "Photos", "text": "PHOTOS"}])

    def test_only_actual_photo_grids_pass_handoff(self):
        for name in ("entry", "expanded", "gallery", "scrolled", "immersive"):
            with self.subTest(name=name):
                self.assertEqual(self.checker.check("maps_gallery", recorded(name))["status"],
                                 "true" if name in {"gallery", "scrolled"} else "false")
        legacy = PROJECT_ROOT / "tests/fixtures/maps_157_preparation"
        state = json.loads((legacy / "gallery.json").read_text())
        state["xml"] = (legacy / "gallery.xml").read_text()
        self.assertEqual(self.checker.check("maps_gallery", state)["status"], "true")

    def test_tab_variant_requires_selected_photos_and_exact_place_and_navigation(self):
        mutations = [
            (PREFIX + "photos_tab_view", "selected", "false"),
            (PREFIX + "title", "text", "Golden Gate Bridge Vista Point"),
            (PREFIX + "nav_button", "content-desc", "Unknown navigation"),
            (PREFIX + "nav_button", "enabled", "false"),
            (PREFIX + "photo_gallery_recyclerview_id", "resource-id", "unrelated:grid"),
        ]
        for rid, attribute, value in mutations:
            with self.subTest(rid=rid, attribute=attribute):
                state = recorded("gallery")
                tree = ET.fromstring(state["xml"])
                next(node for node in tree.iter("node") if node.get("resource-id") == rid).set(attribute, value)
                state["xml"] = ET.tostring(tree, encoding="unicode")
                self.assertEqual(self.checker.check("maps_gallery", state)["status"], "false")
        state = recorded("gallery")
        tree = ET.fromstring(state["xml"])
        next(node for node in tree.iter("node") if node.get("content-desc") == "Photos").set("selected", "false")
        state["xml"] = ET.tostring(tree, encoding="unicode")
        self.assertEqual(self.checker.check("maps_gallery", state)["status"], "false")

    def test_overlay_route_or_duplicate_navigation_cannot_pass(self):
        for attributes in (
            {"resource-id": PREFIX + "zen_app_bar_immersive_nav_button", "content-desc": "Close"},
            {"content-desc": "Destination, Golden Gate Bridge"},
            {"resource-id": PREFIX + "nav_button", "content-desc": "Navigate up", "enabled": "true", "clickable": "true"},
        ):
            state = recorded("gallery")
            tree = ET.fromstring(state["xml"])
            ET.SubElement(tree[0], "node", {"package": "com.google.android.apps.maps", **attributes})
            state["xml"] = ET.tostring(tree, encoding="unicode")
            self.assertEqual(self.checker.check("maps_gallery", state)["status"], "false")

    def test_motion_is_required_and_actual_scroll_exceeds_unchanged_threshold(self):
        before, after = recorded("gallery"), recorded("scrolled")
        change = self.flow["change_check"]
        self.assertEqual(change["min_up_fraction"], 0.05)
        self.assertEqual(scroll_evidence(before, before, change)["status"], "false")
        actual = scroll_evidence(before, after, change)
        self.assertEqual(actual["status"], "true")
        self.assertGreaterEqual(len(actual["moved"]), 4)

    def test_recorded_control_sets_are_exclusive_and_reject_partial_tabs(self):
        self.assertEqual(self.flow["locators"]["maps_photos_tab"], PHOTO_ENTRY_SELECTOR)
        def candidates(state):
            if self.checker.check("maps_expanded_photo_tab", state)["status"] != "true":
                return []
            tree = ET.fromstring(state["xml"])
            roots = [n for n in tree.iter("node") if n.get("resource-id") == PREFIX + "action_bar_root"]
            self.assertEqual(len(roots), 1)
            return photo_control_candidates(roots[0])

        legacy = legacy_recorded("replay01_01_expanded")
        for state, expected in ((recorded("expanded"), ["Photos"]), (legacy, []),
                                (recorded("immersive"), [])):
            with self.subTest(expected=expected):
                self.assertEqual([n.get("content-desc") for n in candidates(state)], expected)
        # Synthetic mutations of recorded XML must never select a photo-cover fallback.
        for mutation in ("missing_container", "missing_label", "duplicate_container", "duplicate_label",
                         "disabled_container", "disabled_label", "wrong_place"):
            with self.subTest(mutation=mutation):
                state = recorded("expanded")
                tree = ET.fromstring(state["xml"])
                container = next(n for n in tree.iter("node") if n.get("resource-id") == PREFIX + "photos_tab_view")
                label = next(n for n in tree.iter("node") if n.get("content-desc") == "Photos")
                root = next(n for n in tree.iter("node") if n.get("resource-id") == PREFIX + "action_bar_root")
                if mutation == "missing_container":
                    container.set("resource-id", "unknown")
                elif mutation == "missing_label":
                    label.set("content-desc", "Unknown")
                elif mutation == "duplicate_container":
                    root.append(deepcopy(container))
                elif mutation == "duplicate_label":
                    root.append(deepcopy(label))
                elif mutation == "disabled_container":
                    container.set("enabled", "false")
                elif mutation == "disabled_label":
                    label.set("enabled", "false")
                else:
                    next(n for n in tree.iter("node") if n.get("content-desc") == "Golden Gate Bridge").set("text", "Another place")
                state["xml"] = ET.tostring(tree, encoding="unicode")
                self.assertEqual(candidates(state), [])
        for mutation in ("duplicate_cover", "disabled_cover", "stray_photos_label", "stray_photos_container"):
            with self.subTest(legacy_mutation=mutation):
                state = deepcopy(legacy)
                tree = ET.fromstring(state["xml"])
                root = next(n for n in tree.iter("node") if n.get("resource-id") == PREFIX + "action_bar_root")
                cover = next(n for n in root.iter("node") if n.get("content-desc") == "Photo")
                if mutation == "duplicate_cover":
                    root.append(deepcopy(cover))
                elif mutation == "disabled_cover":
                    cover.set("enabled", "false")
                elif mutation == "stray_photos_label":
                    ET.SubElement(root, "node", {"package": "com.google.android.apps.maps", "content-desc": "Photos"})
                else:
                    ET.SubElement(root, "node", {"package": "com.google.android.apps.maps", "resource-id": PREFIX + "photos_tab_view"})
                state["xml"] = ET.tostring(tree, encoding="unicode")
                self.assertEqual(candidates(state), [])

    def test_declared_flow_on_recorded_new_layout_controls(self):
        self.assert_recorded_flow([recorded(name) for name in ("entry", "expanded", "gallery", "scrolled")],
                                  "Photos")

    def test_legacy_gallery_evidence_remains_valid_without_cover_fallback(self):
        before = legacy_recorded("replay01_02_gallery")
        after = legacy_recorded("replay01_03_handoff")
        for state in (before, after):
            self.assertEqual(self.checker.check("maps_gallery", state)["status"], "true")
        self.assertEqual(scroll_evidence(before, after, self.flow["change_check"])["status"], "true")

    def test_recorded_carousel_states_select_one_successor(self):
        checks = ("maps_expanded_photo_tab", "maps_photo_carousel_pending", "maps_photo_carousel_ready")
        examples = ((recorded("expanded"), checks[0]),
                    (carousel_recorded("pending"), checks[1]),
                    (carousel_recorded("ready"), checks[2]),
                    (carousel_recorded("entry"), None),
                    (carousel_recorded("immersive"), None),
                    (carousel_recorded("gallery"), None))
        for state, expected in examples:
            with self.subTest(expected=expected):
                matched = [name for name in checks if self.checker.check(name, state)["status"] == "true"]
                self.assertEqual(matched, [expected] if expected else [])
        for name in ("pending", "ready", "immersive"):
            self.assertEqual(self.checker.check("maps_gallery", carousel_recorded(name))["status"], "false")

    def test_carousel_rejects_wrong_place_viewer_route_or_photos_tab(self):
        # Deliberately synthetic negative mutations of genuine device captures.
        for name in ("pending", "ready"):
            for mutation in ("wrong_title", "wrong_menu", "wrong_navigation", "viewer", "route", "photos_tab"):
                with self.subTest(capture=name, mutation=mutation):
                    state = carousel_recorded(name)
                    tree = ET.fromstring(state["xml"])
                    if mutation == "wrong_title":
                        next(n for n in tree.iter("node") if n.get("content-desc") == "Golden Gate Bridge").set("text", "Another place")
                    elif mutation == "wrong_menu":
                        next(n for n in tree.iter("node") if n.get("resource-id") == PREFIX + "overflow_button").set("content-desc", "More options for Another place")
                    elif mutation == "wrong_navigation":
                        next(n for n in tree.iter("node") if n.get("resource-id") == PREFIX + "nav_button").set("content-desc", "Close")
                    else:
                        attributes = {
                            "viewer": {"resource-id": PREFIX + "zen_app_bar_immersive_nav_button", "content-desc": "Close"},
                            "route": {"content-desc": "Destination, Golden Gate Bridge"},
                            "photos_tab": {"resource-id": PREFIX + "photos_tab_view"},
                        }[mutation]
                        ET.SubElement(tree[0], "node", {"package": "com.google.android.apps.maps", **attributes})
                    state["xml"] = ET.tostring(tree, encoding="unicode")
                    for check in ("maps_photo_carousel_pending", "maps_photo_carousel_ready"):
                        self.assertEqual(self.checker.check(check, state)["status"], "false")

    def test_place_information_see_all_does_not_open_photo_gallery(self):
        pending = carousel_recorded("pending")
        self.assertIn("See all place information", pending["xml"])
        self.assertEqual(self.checker.check("maps_photo_carousel_ready", pending)["status"], "false")
        # These are synthetic missing/ambiguous controls, never extra recordings.
        for mutation in ("missing_add_photos", "wrong_label", "disabled_target", "outside_carousel", "duplicate_target"):
            with self.subTest(mutation=mutation):
                state = carousel_recorded("ready")
                tree = ET.fromstring(state["xml"])
                parents = {child: parent for parent in tree.iter() for child in parent}
                carousel = next(n for n in tree.iter("node")
                                if n.get("resource-id") == PREFIX + "recycler_view"
                                and any(c.get("text") == "Add photos" for c in n.iter("node")))
                target = next(n for n in carousel.iter("node")
                              if n.get("class") == "android.widget.RelativeLayout"
                              and any(c.get("text") == "See all" for c in n.iter("node")))
                if mutation == "missing_add_photos":
                    next(n for n in carousel.iter("node") if n.get("text") == "Add photos").set("text", "Unrelated")
                elif mutation == "wrong_label":
                    next(n for n in target.iter("node") if n.get("text") == "See all").set("text", "See all place information")
                elif mutation == "disabled_target":
                    target.set("enabled", "false")
                elif mutation == "outside_carousel":
                    parents[target].remove(target)
                    tree[0].append(target)
                else:
                    parents[target].append(deepcopy(target))
                state["xml"] = ET.tostring(tree, encoding="unicode")
                self.assertEqual(self.checker.check("maps_photo_carousel_ready", state)["status"], "false")

    def test_recorded_carousel_flow_reaches_scrolled_photo_grid(self):
        manifest = json.loads((CAROUSEL_FIXTURES / "manifest.json").read_text())
        sequence = [carousel_recorded(name) for name in manifest["flow_sequence"]]
        result, actions = self.run_carousel_sequence(sequence)
        self.assertEqual(result["status"], "VALID", result)
        self.assertEqual(result["visited_states"][-3:], ["carousel_ready", "gallery", "handoff"])
        self.assertEqual(result["agent_calls"], 0)
        self.assertEqual(result["change_check"]["status"], "true")
        self.assertEqual(actions[-2]["target"], self.flow["locators"]["maps_all_photos"])
        self.assertEqual(actions[-1]["target"], self.flow["locators"]["maps_gallery"])
        for action in actions[1:-2]:
            self.assertEqual(action["op"], "swipe")
            self.assertEqual(action["direction"], "left")
            self.assertEqual(action["target"], self.flow["locators"]["maps_photo_carousel"])

    def test_ready_carousel_skips_swipes_and_unmoved_grid_cannot_pass(self):
        # Reorder recorded states to exercise an already-scrolled entry and a
        # failed final gesture; only the recorded full sequence is device proof.
        sequence = [carousel_recorded(name) for name in ("entry", "ready", "gallery", "scrolled")]
        result, actions = self.run_carousel_sequence(sequence)
        self.assertEqual(result["status"], "VALID", result)
        self.assertEqual(result["visited_states"], ["half_card", "carousel_ready", "gallery", "handoff"])
        self.assertEqual(len(actions), 3)
        sequence[-1] = deepcopy(sequence[-2])
        result, actions = self.run_carousel_sequence(sequence)
        self.assertEqual(result["status"], "TAKEOVER_INVALID")
        self.assertEqual(len(actions), 3, "A failed scroll must not be retried")
        self.assertNotIn("handoff", result["visited_states"])

    def test_carousel_attempt_limit_exhaustion_cannot_pass_or_click_photo(self):
        # A synthetic stalled carousel repeats one genuine pending observation.
        sequence = [carousel_recorded("entry"), carousel_recorded("pending")]
        result, actions = self.run_carousel_sequence(sequence)
        self.assertEqual(result["status"], "TAKEOVER_INVALID")
        self.assertEqual(len(actions), 13)  # One expand and twelve bounded swipes.
        self.assertEqual(result["visited_states"], ["half_card"] + [f"carousel_{i}" for i in range(1, 13)])
        self.assertNotIn("gallery", result["visited_states"])
        for action in actions[1:]:
            self.assertEqual(action["op"], "swipe")
            self.assertEqual(action["target"], self.flow["locators"]["maps_photo_carousel"])
            self.assertEqual(action["direction"], "left")
        self.assertLessEqual(len(actions), self.flow["max_transitions"])

    def test_carousel_grid_retains_original_scroll_evidence_threshold(self):
        before, after = carousel_recorded("gallery"), carousel_recorded("scrolled")
        expected = {"type": "thumbnail_scroll", "before_state": "gallery", "after_state": "handoff",
                    "container_resource_id": PREFIX + "photo_gallery_recyclerview_id", "min_up_fraction": 0.05}
        self.assertEqual(self.flow["change_check"], expected)
        for state in (before, after):
            self.assertEqual(self.checker.check("maps_gallery", state)["status"], "true")
        self.assertEqual(scroll_evidence(before, before, expected)["status"], "false")
        self.assertEqual(scroll_evidence(before, after, expected)["status"], "true")

    def run_carousel_sequence(self, states):
        """Exercise the flow interpreter with recorded XML and a simulated clock.

        Observations advance once per action; keeping the final state models an
        unsuccessful action without retries or an actual device dependency.
        """
        index, elapsed, actions = 0, 0.0, []

        def capture(*args, **kwargs):
            nonlocal elapsed
            elapsed += 0.1
            return deepcopy(states[min(index, len(states) - 1)])

        def act(device, action, **kwargs):
            nonlocal index
            actions.append(deepcopy(action))
            index += 1
            return {"success": True}

        def sleep(seconds):
            nonlocal elapsed
            elapsed += seconds

        recorder = Mock()
        recorder.capture.side_effect = capture
        recorder.execute_control.side_effect = act
        simulated_time = Mock()
        simulated_time.monotonic.side_effect = lambda: elapsed
        simulated_time.sleep.side_effect = sleep
        with patch("resumebench.core.takeover.time", simulated_time):
            result = execute_takeover(device=object(), checker=self.checker, flow=self.flow, recorder=recorder)
        return result, actions

    def assert_recorded_flow(self, states, expected_photo):
        index = 0

        def locate(locator, tree):
            scope = locate(locator["within"], tree) if "within" in locator else tree
            if locator["by"] == "id":
                attributes = {"resource-id": locator["value"]}
            elif locator["by"] == "accessibility_id":
                attributes = {"content-desc": locator["value"]}
            elif locator == PHOTO_ENTRY_SELECTOR:
                found = photo_control_candidates(scope)
                self.assertEqual(len(found), 1)
                self.assertEqual(found[0].get("content-desc"), expected_photo)
                return found[0]
            else:
                # The stored hierarchy normalizes Android class tags to node.
                # Resolve this flow's exact class/attribute XPath against those
                # attributes; live replay covers the Appium XPath engine.
                match = re.fullmatch(r'\.//([\w.]+)\[(.+)\]', locator["value"])
                self.assertIsNotNone(match)
                attributes = {"class": match[1]}
                for predicate in match[2].split(" and "):
                    term = re.fullmatch(r'@([\w-]+)="([^"]+)"', predicate)
                    self.assertIsNotNone(term)
                    attributes[term[1]] = term[2]
            found = [node for node in scope.iter("node") if node is not scope
                     and all(node.get(key) == value for key, value in attributes.items())]
            self.assertEqual(len(found), 1, locator)
            return found[0]

        def act(device, action, **kwargs):
            nonlocal index
            locate(action["target"], ET.fromstring(states[index]["xml"]))
            index += 1
            return {"success": True}

        recorder = Mock()
        recorder.capture.side_effect = lambda *a, **kw: deepcopy(states[index])
        recorder.execute_control.side_effect = act
        result = execute_takeover(device=object(), checker=self.checker, flow=self.flow, recorder=recorder)
        self.assertEqual(result["status"], "VALID", result)
        self.assertEqual(result["agent_calls"], 0)
        self.assertEqual(index, 3)
        self.assertLessEqual(index, self.flow["max_transitions"])
        self.assertEqual(result["visited_states"], ["half_card", "expanded", "gallery", "handoff"])
        self.assertEqual(result["change_check"]["status"], "true")


if __name__ == "__main__":
    unittest.main()

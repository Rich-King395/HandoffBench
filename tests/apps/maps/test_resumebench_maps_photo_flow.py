"""Recorded Maps server-layout variants and strict photo-grid handoff checks."""
from copy import deepcopy
import hashlib
import json
import re
import unittest
from unittest.mock import Mock
import xml.etree.ElementTree as ET

from tests.paths import PROJECT_ROOT
from resumebench.core.config import load_suite
from resumebench.core.takeover import execute_takeover, scroll_evidence

FIXTURES = PROJECT_ROOT / "tests/fixtures/maps_157_photo_tab"
PREFIX = "com.google.android.apps.maps:id/"
LEGACY_CAPTURES = PROJECT_ROOT / "tests/fixtures/recorded_inputs/maps_157/captures"

# Independent declared-selector expectation. The helper below examines recorded
# control sets; it deliberately does not claim to execute an XPath engine.
PHOTO_ENTRY_XPATH = (
    './descendant-or-self::*[@resource-id="com.google.android.apps.maps:id/action_bar_root"][count(.//*[@resource-id="com.google.android.apps.maps:id/photos_tab_view"])=1 and count(.//*[@content-desc="Photos"])=1]'
    '//*[@resource-id="com.google.android.apps.maps:id/photos_tab_view" and @enabled="true"]'
    '//android.widget.TextView[@content-desc="Photos" and @text="PHOTOS" and @enabled="true"]'
    ' | ./descendant-or-self::*[@resource-id="com.google.android.apps.maps:id/action_bar_root"][not(.//*[@resource-id="com.google.android.apps.maps:id/photos_tab_view"]) and not(.//*[@content-desc="Photos"]) and count(.//*[@content-desc="Photo"])=1]'
    '//android.widget.ImageView[@content-desc="Photo" and @enabled="true" and @clickable="true"]'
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
    covers = [node for node in nodes if node.get("content-desc") == "Photo"]
    if len(covers) != 1:
        return []
    return [cover for cover in covers if cover.get("enabled") == "true"
            and cover.get("clickable") == "true" and cover.get("class") == "android.widget.ImageView"]


def recorded(name):
    state = json.loads((FIXTURES / (name + ".json")).read_text())
    state["xml"] = (FIXTURES / (name + ".xml")).read_text()
    return state


def legacy_recorded(name):
    source = LEGACY_CAPTURES / name
    state = json.loads((source / "state.json").read_text())
    state["xml"] = (source / "ui.xml").read_text()
    return state


class MapsPhotoFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        suite = load_suite(PROJECT_ROOT / "resumebench/configs/tasks.json",
                           mode="takeover", scenario_id="maps_157_inspect_place")
        cls.checker, cls.flow = suite["checks"], suite["flow"]

    def test_recordings_retain_sources_and_hashes(self):
        manifest = json.loads((FIXTURES / "manifest.json").read_text())
        self.assertEqual(manifest["fixture_scope"], "recorded_device_evidence")
        for name, source in manifest["fixtures"].items():
            self.assertEqual(hashlib.sha256((FIXTURES / (name + ".xml")).read_bytes()).hexdigest(),
                             source["xml_sha256"])

    def test_exact_declared_xpath_was_resolved_by_real_scoped_appium_query(self):
        recorded_query = json.loads((FIXTURES / "xpath_probe.json").read_text())
        self.assertEqual(recorded_query["fixture_scope"], "recorded_appium_xpath_queries")
        probes = {item["name"]: item for item in recorded_query["probes"]}
        self.assertEqual(probes["original_self"]["matches"], [])
        valid = probes["descendant_or_self_root"]
        self.assertEqual(valid["xpath"], self.flow["locators"]["maps_photos_tab"]["value"])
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
            if self.checker.check("maps_expanded", state)["status"] != "true":
                return []
            tree = ET.fromstring(state["xml"])
            roots = [n for n in tree.iter("node") if n.get("resource-id") == PREFIX + "action_bar_root"]
            self.assertEqual(len(roots), 1)
            return photo_control_candidates(roots[0])

        legacy = legacy_recorded("replay01_01_expanded")
        for state, expected in ((recorded("expanded"), ["Photos"]), (legacy, ["Photo"]),
                                (recorded("immersive"), [])):
            with self.subTest(expected=expected):
                self.assertEqual([n.get("content-desc") for n in candidates(state)], expected)
        # Invalid new-layout controls cannot select the legacy cover target.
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

    def test_legacy_cover_flow_on_recorded_controls_retains_scroll_requirement(self):
        self.assert_recorded_flow([legacy_recorded(name) for name in
                                  ("replay01_00_entry", "replay01_01_expanded", "replay01_02_gallery", "replay01_03_handoff")],
                                  "Photo")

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
        self.assertEqual(self.flow["max_transitions"], 3)
        self.assertEqual(result["visited_states"], ["half_card", "expanded", "gallery", "handoff"])
        self.assertEqual(result["change_check"]["status"], "true")


if __name__ == "__main__":
    unittest.main()

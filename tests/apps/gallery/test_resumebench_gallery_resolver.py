"""Pinned Gallery resolver variants from device XML; no device/model calls.

The compact remembered-choice fixture preserves the semantic controls observed
in Gallery acceptance 2019-20260919T121837_498629Z, normal-reference observation
000004. Unrelated resolver layout and alternative app rows are omitted.
"""

from tests.paths import PROJECT_ROOT
from copy import deepcopy
import json
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

from resumebench.core.config import load_suite
from resumebench.agents.reference import ReferenceAgent


ROOT = PROJECT_ROOT
RESOLVER_ACTIVITY = "android/com.android.internal.app.ResolverActivity"


def resolver_xml(*, remembered=True, title=None, enabled=True, basic_editor=None):
    root = ET.Element("hierarchy", rotation="0")
    wrapper = ET.SubElement(root, "node", {"package": "android", "class": "android.widget.FrameLayout",
        "resource-id": "android:id/content", "bounds": "[0,0][1080,2400]"})
    if title is None:
        title = "Edit with Gallery" if remembered else "Edit with"
    ET.SubElement(wrapper, "node", {"package": "android", "class": "android.widget.TextView",
        "resource-id": "android:id/title", "text": title, "enabled": "true",
        "bounds": "[168,1474][1017,1531]"})
    ET.SubElement(wrapper, "node", {"package": "android", "class": "android.widget.Button",
        "resource-id": "android:id/button_once", "text": "Just once", "clickable": "true",
        "enabled": "true" if enabled else "false", "displayed": "true", "bounds": "[631,1642][853,1784]"})
    ET.SubElement(wrapper, "node", {"package": "android", "class": "android.widget.Button",
        "resource-id": "android:id/button_always", "text": "Always", "clickable": "true",
        "enabled": "true", "displayed": "true", "bounds": "[853,1642][1033,1784]"})
    include_basic_editor = basic_editor if basic_editor is not None else not remembered
    if include_basic_editor:
        ET.SubElement(wrapper, "node", {"package": "android", "class": "android.widget.TextView",
            "resource-id": "android:id/text2", "text": "Basic Editor", "enabled": "true",
            "bounds": "[168,1975][500,2032]"})
    return ET.tostring(root, encoding="unicode")


def observation(xml, *, activity=RESOLVER_ACTIVITY):
    return {"xml": xml, "activity": [activity], "width": 1080, "height": 2400}


class GalleryResolverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        suite = load_suite(ROOT / "resumebench/configs/tasks.json", mode="takeover",
                           scenario_id="gallery_2019_finish_rotation")
        cls.checker, cls.flow = suite["checks"], suite["flow"]
        cls.reference = json.loads((ROOT / "scripts/gallery/reference/2019-no_takeover.json").read_text())

    def matching_successors(self, state):
        successors = self.flow["states"]["arrow_viewer"]["next"]
        self.assertIsInstance(successors, list)
        self.assertEqual(len(successors), 2)
        return [name for name in successors if
                self.checker.check(self.flow["states"][name]["check"], state)["status"] == "true"]

    def just_once_agent(self):
        step = next(deepcopy(step) for step in self.reference["steps"] if step["name"] == "just_once")
        plan = {"version": 1, "task_id": 2019, "mode": "no_takeover", "steps": [step,
                {"name": "finish", "action": {"action": "done"}}]}
        return ReferenceAgent(plan)

    def test_fresh_and_remembered_resolver_select_one_distinct_branch(self):
        branches = []
        for remembered in (False, True):
            with self.subTest(remembered=remembered):
                matched = self.matching_successors(observation(resolver_xml(remembered=remembered)))
                self.assertEqual(len(matched), 1)
                branches.extend(matched)
        self.assertEqual(len(set(branches)), 2)
        remembered = self.flow["states"][branches[1]]
        locator = self.flow["locators"][remembered["action"]["target"]]
        self.assertEqual(locator, {"by": "id", "value": "android:id/button_once"})
        self.assertEqual(remembered["next"], "editor")

    def test_other_remembered_app_and_wrong_activity_are_rejected(self):
        for state in (observation(resolver_xml(title="Edit with Photos")),
                      observation(resolver_xml(title="Edit with Markup")),
                      observation(resolver_xml(), activity="android/com.android.internal.app.ChooserActivity"),
                      observation(resolver_xml(), activity="org.fossify.gallery/org.fossify.gallery.activities.EditActivity")):
            with self.subTest(state=state):
                self.assertEqual(self.matching_successors(state), [])

    def test_remembered_choice_requires_enabled_just_once_and_absent_basic_editor(self):
        for xml in (resolver_xml(enabled=False), resolver_xml(basic_editor=True)):
            with self.subTest(xml=xml):
                self.assertEqual(self.matching_successors(observation(xml)), [])

    def test_duplicate_confirmation_controls_are_not_guessed(self):
        root = ET.fromstring(resolver_xml())
        wrapper = root.find("node")
        button = next(n for n in wrapper if n.get("resource-id") == "android:id/button_once")
        wrapper.append(deepcopy(button))
        self.assertEqual(self.matching_successors(observation(ET.tostring(root, encoding="unicode"))), [])

    def test_reference_uses_remembered_guard_and_current_public_control_bounds(self):
        self.assertNotIn("choose_basic_editor", [step["name"] for step in self.reference["steps"]])
        agent = self.just_once_agent()
        self.assertEqual(agent.decide(observation(resolver_xml()), "public goal", []),
                         {"action": "tap", "coords": [742, 1713]})

    def test_reference_rejects_wrong_app_fresh_list_or_disabled_button_without_advancing(self):
        for xml in (resolver_xml(title="Edit with Photos"), resolver_xml(remembered=False),
                    resolver_xml(enabled=False), resolver_xml(basic_editor=True)):
            with self.subTest(xml=xml):
                agent = self.just_once_agent()
                with self.assertRaises(ValueError):
                    agent.decide(observation(xml), "public goal", [])
                self.assertEqual(agent.index, 0)

    def test_resolver_branch_checks_require_no_private_evidence(self):
        successors = self.flow["states"]["arrow_viewer"]["next"]
        checks = [self.flow["states"][name]["check"] for name in successors]
        self.assertEqual(self.checker.required_evidence(checks), set())


if __name__ == "__main__":
    unittest.main()

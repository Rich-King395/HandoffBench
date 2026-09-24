"""Registered Contacts 2009 checks/flow against real, portable device evidence.

Mutated XML/Provider records below are explicitly synthetic counterexamples;
they are not additional device or Agent executions.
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
FIXTURES = ROOT / "tests/fixtures/contacts_2009"
PREFIX = "com.android.contacts:id/"


def recorded(name):
    state = json.loads((FIXTURES / (name + ".json")).read_text())
    state["xml"] = (FIXTURES / (name + ".xml")).read_text()
    return state


def provider(name):
    return json.loads((FIXTURES / ("provider_" + name + ".json")).read_text())


def mutate(name, change):
    state = recorded(name)
    tree = ET.fromstring(state["xml"])
    change(tree)
    state.update(xml=ET.tostring(tree, encoding="unicode"), fixture_scope="synthetic_mutation_of_recorded_xml")
    return state


def nodes(tree, resource_id):
    return [n for n in tree.iter("node") if n.get("resource-id") == resource_id]


class Contacts2009Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.suite = load_suite(ROOT / "resumebench/configs/tasks.json", mode="takeover", scenario_id="contacts_2009_view_taylor")
        cls.checker = cls.suite["checks"]

    def assert_status(self, check, state, status):
        result = self.checker.check("contacts_2009_" + check, state)
        self.assertEqual(result["status"], status, result)

    def terminal(self, final=None, initial=None):
        return {"contacts_provider": final if final is not None else provider("goal"),
                "initial_contacts_provider": initial if initial is not None else provider("initial")}

    def test_formal_suite_loads_both_modes_and_keeps_entry_ui_only(self):
        ordinary = load_suite(ROOT / "resumebench/configs/tasks.json", mode="no_takeover")
        task = next(t for t in ordinary["tasks"] if t["id"] == 2009)
        self.assertEqual(task["rule_key"], "contacts_2009_goal")
        self.assertEqual(task["preparation"]["initial_check"], "contacts_2009_home")
        self.assertEqual(self.suite["scenario"]["task_id"], 2009)
        self.assertEqual(self.checker.required_evidence("contacts_2009_goal"), {"android_contacts"})
        for name in ("entry", "handoff", "takeover_list"):
            self.assertEqual(self.checker.required_evidence("contacts_2009_" + name), set())

    def test_real_fixture_hashes_and_dynamic_initial_ids(self):
        manifest = json.loads((FIXTURES / "manifest.json").read_text())
        self.assertEqual(manifest["fixture_scope"], "recorded_device_evidence")
        self.assertEqual(len(manifest["fixtures"]), 11)
        for name, item in manifest["fixtures"].items():
            extension = ".xml" if "xml_sha256" in item else ".json"
            digest = item.get("xml_sha256", item.get("json_sha256"))
            self.assertEqual(hashlib.sha256((FIXTURES / (name + extension)).read_bytes()).hexdigest(), digest)
        self.assertEqual([row["_id"] for row in provider("initial")["contacts"]], [5, 6])
        self.assertNotIn("contact_id", self.checker.config["checks"]["contacts_2009_goal"]["contacts"]["alex"])

    def test_recorded_initial_and_reference_goal(self):
        state = recorded("home"); state["contacts_provider"] = provider("initial")
        self.assert_status("home", state, "true")
        self.assert_status("goal", self.terminal(), "true")
        self.assert_status("goal", self.terminal(provider("initial")), "false")
        self.assert_status("home", {**state, "contacts_provider": provider("goal")}, "false")

    def test_recorded_entry_is_unstarred_alex_and_handoff_is_taylor(self):
        self.assert_status("entry", recorded("entry"), "true")
        self.assert_status("entry", recorded("alex_starred"), "false")
        self.assert_status("entry", recorded("handoff"), "false")
        for name in ("handoff", "taylor_starred", "taylor_unstarred", "taylor_starred_selected"):
            self.assert_status("handoff", recorded(name), "true")
        self.assert_status("handoff", recorded("entry"), "false")

    def test_initial_list_is_full_duo_and_takeover_accepts_recorded_taylor_favorites(self):
        self.assert_status("home_ui", recorded("home"), "true")
        self.assert_status("takeover_list", recorded("home"), "true")
        self.assert_status("home_ui", recorded("alex_starred_list"), "false")
        self.assert_status("takeover_list", recorded("alex_starred_list"), "false")
        self.assert_status("takeover_list", recorded("taylor_starred_list"), "true")
        self.assert_status("home_ui", recorded("taylor_starred_list"), "false")

    def test_list_rejects_extra_duplicate_missing_name_and_unmarked_favorite_prefix(self):
        def duplicate(tree):
            listing = nodes(tree, "android:id/list")[0]
            listing.append(deepcopy(listing[-1]))
        def missing(tree):
            listing = nodes(tree, "android:id/list")[0]; listing.remove(listing[-1])
        def wrong_name(tree):
            nodes(tree, PREFIX + "cliv_name_textview")[-1].set("text", "Other Person")
        for change in (duplicate, missing, wrong_name):
            self.assert_status("takeover_list", mutate("home", change), "false")
        state = recorded("taylor_starred_list"); root = ET.fromstring(state["xml"])
        next(n for n in root.iter() if n.get("content-desc") == "Favorites").set("content-desc", "Other section")
        state["xml"] = ET.tostring(root, encoding="unicode")
        self.assert_status("takeover_list", state, "false")

    def test_list_rejects_search_scroll_or_open_navigation(self):
        def scroll(tree):nodes(tree, "android:id/list")[0].set("scrollable", "true")
        def search(tree):ET.SubElement(tree[0], "node", {"package": "com.android.contacts", "class": "android.widget.EditText"})
        def drawer(tree):ET.SubElement(tree[0], "node", {"package": "com.android.contacts", "resource-id": PREFIX + "nav_all_contacts"})
        for change in (scroll, search, drawer):
            self.assert_status("home_ui", mutate("home", change), "false")
            self.assert_status("takeover_list", mutate("home", change), "false")

    def test_handoff_fields_must_be_bound_to_original_saved_types(self):
        def wrong_type(tree):
            next(n for n in nodes(tree, PREFIX + "text") if n.get("text") == "Mobile").set("text", "Home")
        def wrong_phone(tree):
            next(n for n in nodes(tree, PREFIX + "header") if "555" in n.get("text", "")).set("text", "(202) 555-0999")
        def extra_field(tree):tree[0].append(deepcopy(nodes(tree, PREFIX + "header")[0]))
        for change in (wrong_type, wrong_phone, extra_field):
            self.assert_status("handoff", mutate("handoff", change), "false")

    def test_provider_goal_is_independent_of_terminal_screen(self):
        for screen in ("home", "entry", "handoff", "alex_starred"):
            self.assert_status("goal", {**recorded(screen), **self.terminal()}, "true")

    def test_reference_goal_protects_taylor_star_and_original_contact_ids(self):
        both = provider("goal"); both["contacts"][1]["starred"] = 1
        self.assert_status("goal", self.terminal(both), "false")
        rebuilt = provider("goal")
        rebuilt["contacts"][0]["_id"] = 99; rebuilt["raw_contacts"][0]["contact_id"] = 99
        for row in rebuilt["data"]:
            if row["contact_id"] == 5:row["contact_id"] = 99
        self.assert_status("goal", self.terminal(rebuilt), "false")

    def test_reference_goal_rejects_changed_taylor_profile_and_data_type(self):
        for column, value in (("data1", "2025550999"), ("data2", "1")):
            changed = provider("goal")
            phone = next(row for row in changed["data"] if row["contact_id"] == 6 and row["mimetype"] == "vnd.android.cursor.item/phone_v2")
            phone[column] = value
            self.assert_status("goal", self.terminal(changed), "false")

    def test_absent_initial_binding_and_provider_error_are_unknown(self):
        self.assert_status("goal", {"contacts_provider": provider("goal")}, "error")
        self.assert_status("goal", self.terminal({"status": "error", "reason": "synthetic permission denial"}), "error")
        self.assert_status("home", recorded("home"), "error")

    def test_flow_views_taylor_without_call_edit_or_favorite_actions(self):
        for middle, handoff in ((recorded("home"), recorded("handoff")), (recorded("taylor_starred_list"), recorded("taylor_starred_selected"))):
            recorder = Mock()
            recorder.capture.side_effect = [recorded("entry"), middle, handoff]
            recorder.execute_control.return_value = {"success": True}
            result = execute_takeover(device=Mock(), checker=self.checker, flow=self.suite["flow"], recorder=recorder)
            self.assertEqual(result["status"], "VALID", result)
            self.assertEqual(result["agent_calls"], 0)
            actions = [call.args[1] for call in recorder.execute_control.call_args_list]
            self.assertEqual([a["op"] for a in actions], ["back", "click"])
            self.assertEqual(actions[1]["target"], {
                "by": "xpath", "value": '//*[@resource-id="android:id/list"]/*[not(*[@content-desc="Favorites"])]/*[@resource-id="com.android.contacts:id/cliv_name_textview" and @text="ResumeBench Taylor"]'})
            self.assertNotIn("menu_star", json.dumps(actions))

    def test_failed_back_or_unrecognized_handoff_invalidates_without_mutation_retry(self):
        recorder = Mock(); recorder.capture.return_value = recorded("entry")
        recorder.execute_control.return_value = {"success": False}
        result = execute_takeover(device=Mock(), checker=self.checker, flow=self.suite["flow"], recorder=recorder)
        self.assertEqual(result["status"], "TAKEOVER_INVALID")
        self.assertEqual(recorder.execute_control.call_count, 1)
        recorder = Mock(); recorder.capture.side_effect = [recorded("entry"), recorded("home"), recorded("entry"), RuntimeError("end synthetic evidence")]
        recorder.execute_control.return_value = {"success": True}
        with patch("resumebench.core.takeover.time.sleep"):
            result = execute_takeover(device=Mock(), checker=self.checker, flow=self.suite["flow"], recorder=recorder)
        self.assertEqual(result["status"], "TAKEOVER_INVALID")
        self.assertEqual(recorder.execute_control.call_count, 2)


if __name__ == "__main__":
    unittest.main()

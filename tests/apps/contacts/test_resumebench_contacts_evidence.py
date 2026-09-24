"""Measured Contacts XML and explicitly synthetic verifier counterexamples.

These tests use local fixtures only; no device, model or credentials are read.
Saved-detail checks prove fields on one record, not global record uniqueness.
"""

from tests.paths import PROJECT_ROOT

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

from resumebench.core.config import load_suite


ROOT = PROJECT_ROOT
FIXTURES = ROOT / "tests/fixtures/contacts_2002"
PACKAGE = "com.android.contacts"
RESOURCE = PACKAGE + ":id/"


def state(name):
    result = json.loads((FIXTURES / f"{name}.json").read_text())
    result["xml"] = (FIXTURES / f"{name}.xml").read_text()
    return result


def one(tree, **attributes):
    found = [node for node in tree.iter("node")
             if all(node.get(key) == value for key, value in attributes.items())]
    if len(found) != 1:
        raise AssertionError(f"Fixture expected one node {attributes}, found {len(found)}")
    return found[0]


def resource(tree, name):
    return one(tree, **{"resource-id": RESOURCE + name})


def parent(tree, child):
    return next(node for node in tree.iter("node") if child in list(node))


def mutate(name, operation):
    result = state(name)
    tree = ET.fromstring(result["xml"])
    operation(tree)
    result["xml"] = ET.tostring(tree, encoding="unicode")
    result["fixture_scope"] = "synthetic_mutation_of_recorded_xml"
    result["source_fixture"] = name
    return result


class ContactsRecordedEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.suite = load_suite(ROOT / "resumebench/configs/tasks.json", mode="takeover",
                              scenario_id="contacts_2002_fill_phone")
        cls.checker = cls.suite["checks"]

    def assert_status(self, check, evidence, expected):
        verdict = self.checker.check("contacts_2002_" + check, evidence)
        self.assertEqual(verdict["status"], expected, verdict)

    def test_recorded_fixtures_have_exact_hashes_and_portable_metadata(self):
        manifest = json.loads((FIXTURES / "manifest.json").read_text())
        self.assertEqual(len(manifest["fixtures"]), 11)
        for name, source in manifest["fixtures"].items():
            with self.subTest(fixture=name):
                self.assertEqual(hashlib.sha256((FIXTURES / f"{name}.xml").read_bytes()).hexdigest(),
                                 source["xml_sha256"])
                metadata = json.loads((FIXTURES / f"{name}.json").read_text())
                self.assertNotIn("screenshot", metadata)
                self.assertNotIn("xml", metadata)
                self.assertEqual(metadata["fixture_scope"], "recorded_device_evidence")

    def test_recorded_initial_entry_partial_and_saved_states_are_distinct(self):
        expectations = {
            "baseline": ("true", "false", "false", "error"),
            "account_prompt": ("false", "false", "false", "error"),
            "entry": ("false", "true", "false", "error"),
            "entry_keyboard_visible": ("false", "true", "false", "error"),
            "handoff": ("false", "false", "true", "error"),
            "discard_dialog": ("false", "false", "false", "error"),
            "completed_draft": ("false", "false", "false", "error"),
            "saved_detail": ("false", "false", "false", "true"),
            "saved_detail_no_toast": ("false", "false", "false", "true"),
            "saved_list": ("false", "false", "false", "error"),
            "empty_with_drawer_open": ("false", "false", "false", "error"),
        }
        for fixture, verdicts in expectations.items():
            for check, expected in zip(("home", "entry", "handoff", "goal"), verdicts):
                with self.subTest(fixture=fixture, check=check):
                    self.assert_status(check, state(fixture), expected)

    def test_recorded_empty_list_behind_open_drawer_is_not_ready(self):
        evidence = state("empty_with_drawer_open")
        self.assertIn("Your contacts list is empty", evidence["xml"])
        self.assertIn("Create new contact", evidence["xml"])
        self.assertIn("Close navigation drawer", evidence["xml"])
        self.assert_status("home", evidence, "false")
        self.assert_status("home", state("baseline"), "true")

    def test_keyboard_entry_is_recognized_before_full_form_readiness(self):
        self.assert_status("entry", state("entry_keyboard_visible"), "true")
        self.assert_status("ready", state("entry_keyboard_visible"), "false")
        self.assert_status("entry", state("entry"), "true")
        self.assert_status("ready", state("entry"), "true")
        for fixture in ("account_prompt", "handoff", "completed_draft", "discard_dialog"):
            with self.subTest(fixture=fixture):
                self.assert_status("ready", state(fixture), "false")

    def test_handoff_contains_one_filled_phone_and_an_app_added_empty_phone(self):
        tree = ET.fromstring(state("handoff")["xml"])
        fields = [n for n in tree.iter("node")
                  if n.get("class") == "android.widget.EditText" and n.get("hint") == "Phone"]
        self.assertEqual(sorted((n.get("text"), n.get("showing-hint")) for n in fields),
                         [("(202) 555-0147", "false"), ("Phone", "true")])
        self.assert_status("handoff", state("handoff"), "true")

    def test_entry_rejects_non_device_account(self):
        def other_account(tree):
            resource(tree, "account_header_container").set("content-desc", "Saving to\nWork account")
            resource(tree, "account_name").set("text", "Work account")

        for fixture in ("entry", "entry_keyboard_visible"):
            with self.subTest(fixture=fixture):
                self.assert_status("entry", mutate(fixture, other_account), "false")

    def test_entry_requires_all_original_fields_blank(self):
        for hint in ("First name", "Last name", "Phone", "Email"):
            def fill(tree):
                field = one(tree, **{"class": "android.widget.EditText", "hint": hint})
                field.set("text", "Already entered")
                field.set("showing-hint", "false")

            for fixture in ("entry", "entry_keyboard_visible"):
                with self.subTest(field=hint, fixture=fixture):
                    self.assert_status("entry", mutate(fixture, fill), "false")

    def test_entry_rejects_duplicate_blank_phone_targets(self):
        def duplicate(tree):
            field = one(tree, **{"class": "android.widget.EditText", "hint": "Phone"})
            parent(tree, field).append(deepcopy(field))

        for fixture in ("entry", "entry_keyboard_visible"):
            with self.subTest(fixture=fixture):
                self.assert_status("entry", mutate(fixture, duplicate), "false")

    def test_handoff_rejects_wrong_phone_or_additional_entered_value(self):
        def wrong_phone(tree):
            one(tree, **{"class": "android.widget.EditText", "hint": "Phone",
                         "showing-hint": "false"}).set("text", "(202) 555-0199")

        def added_name(tree):
            field = one(tree, **{"class": "android.widget.EditText", "hint": "First name"})
            field.set("text", "Unexpected user action")
            field.set("showing-hint", "false")

        for change in (wrong_phone, added_name):
            with self.subTest(change=change.__name__):
                self.assert_status("handoff", mutate("handoff", change), "false")

    def test_handoff_mobile_type_cannot_be_borrowed_from_email(self):
        def swap_types(tree):
            mobile = one(tree, **{"resource-id": "android:id/text1", "text": "Mobile"})
            mobile.set("text", "Work")
            email_spinner = one(tree, **{"class": "android.widget.Spinner", "content-desc": "Email"})
            one(email_spinner, **{"resource-id": "android:id/text1"}).set("text", "Mobile")

        self.assert_status("handoff", mutate("handoff", swap_types), "false")

    def test_handoff_mobile_type_cannot_be_borrowed_from_empty_phone_row(self):
        def swap_phone_types(tree):
            section = next(n for n in tree.iter("node")
                           if n.get("resource-id") == RESOURCE + "kind_editors"
                           and any(child.get("text") == "(202) 555-0147" for child in n.iter("node")))
            mobile = one(section, **{"resource-id": "android:id/text1", "text": "Mobile"})
            home = one(section, **{"resource-id": "android:id/text1", "text": "Home"})
            mobile.set("text", "Home")
            home.set("text", "Mobile")

        # The section still contains the correct phone, one Mobile selector,
        # one Home selector, and the correct count of blank/filled fields.
        # Only row-level binding distinguishes this case from the real handoff.
        self.assert_status("handoff", mutate("handoff", swap_phone_types), "false")

    def test_handoff_phone_cannot_be_borrowed_from_another_section(self):
        def relocate(tree):
            phone = one(tree, **{"class": "android.widget.EditText", "hint": "Phone",
                                "showing-hint": "false"})
            parent(tree, phone).remove(phone)
            # Keep its value, type hint and the separate Mobile spinner visible;
            # only object ownership changes, so global matching would pass.
            resource(tree, "raw_contacts_editor_view").append(phone)

        self.assert_status("handoff", mutate("handoff", relocate), "false")

    def test_goal_rejects_wrong_contact_name(self):
        def wrong_name(tree):
            resource(tree, "large_title").set("text", "Somebody Else")
            resource(tree, "photo_touch_intercept_overlay").set("content-desc", "Somebody Else")

        self.assert_status("goal", mutate("saved_detail", wrong_name), "false")

    def test_goal_rejects_wrong_saved_phone_and_email(self):
        for old, new in (("(202) 555-0147", "(202) 555-0199"),
                         ("alex.resumebench@example.com", "other@example.com")):
            def wrong_value(tree):
                value = one(tree, **{"resource-id": RESOURCE + "header", "text": old})
                value.set("text", new)
                row = parent(tree, value)
                row.set("content-desc", row.get("content-desc", "").replace(old, new))

            with self.subTest(field=old):
                self.assert_status("goal", mutate("saved_detail", wrong_value), "false")

    def test_goal_rejects_wrong_mobile_or_home_type(self):
        for old in ("Mobile", "Home"):
            def wrong_type(tree):
                label = one(tree, **{"resource-id": RESOURCE + "text", "text": old})
                label.set("text", "Work")
                row = parent(tree, label)
                row.set("content-desc", row.get("content-desc", "").replace(old, "Work"))

            with self.subTest(kind=old):
                self.assert_status("goal", mutate("saved_detail", wrong_type), "false")

    def test_goal_rejects_duplicate_visible_phone_or_email(self):
        for prefix in ("Call Mobile", "Email Home"):
            def duplicate(tree):
                row = next(n for n in tree.iter("node") if n.get("content-desc", "").startswith(prefix))
                parent(tree, row).append(deepcopy(row))

            with self.subTest(kind=prefix):
                self.assert_status("goal", mutate("saved_detail", duplicate), "false")

    def test_goal_cannot_borrow_phone_or_email_evidence_outside_its_row(self):
        for target in ("(202) 555-0147", "alex.resumebench@example.com"):
            def relocate(tree):
                value = one(tree, **{"resource-id": RESOURCE + "header", "text": target})
                parent(tree, value).remove(value)
                resource(tree, "communication_card").append(value)

            with self.subTest(value=target):
                self.assert_status("goal", mutate("saved_detail", relocate), "false")

    def test_goal_rejects_foreign_package_evidence(self):
        def foreign_phone(tree):
            one(tree, **{"resource-id": RESOURCE + "header", "text": "(202) 555-0147"}).set("package", "org.other.app")

        self.assert_status("goal", mutate("saved_detail", foreign_phone), "false")

    def test_scrollable_contact_detail_is_unknown(self):
        self.assert_status("goal", mutate("saved_detail", lambda tree: resource(tree, "content_scroller").set("scrollable", "true")), "error")

    def test_missing_or_malformed_evidence_is_unknown(self):
        for xml in ("", "<bad", "<hierarchy />"):
            evidence = state("saved_detail")
            evidence["xml"] = xml
            with self.subTest(xml=xml):
                self.assert_status("goal", evidence, "error")

    def test_wrong_foreground_app_is_unknown(self):
        evidence = state("saved_detail")
        evidence["activity"] = ["org.other.app/.Main"]
        self.assert_status("goal", evidence, "error")
        self.assert_status("entry", evidence, "false")

    def test_partial_completion_flow_saves_nothing_and_uses_original_goal(self):
        task = next(task for task in self.suite["tasks"] if task["id"] == 2002)
        scenario, flow = self.suite["scenario"], self.suite["flow"]
        self.assertEqual(scenario["resume_checks"], [task["rule_key"]])
        actions = [item["action"] for item in flow["states"].values() if "action" in item]
        self.assertEqual(actions, [{"op": "hide_keyboard"},
                                   {"op": "input", "target": "contacts_2002_blank_phone",
                                    "text": "2025550147", "clear": True}])
        self.assertEqual(flow["max_transitions"], 2)
        self.assertEqual(flow["states"]["ready_form"]["check"], "contacts_2002_ready")
        self.assertEqual(flow["after_check"], "contacts_2002_handoff")
        self.assertIn("2025550147", task["description"])


if __name__ == "__main__":
    unittest.main()

"""Safety guards over recorded Contacts XML; no device/model/credentials."""

from tests.paths import PROJECT_ROOT
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
import xml.etree.ElementTree as ET

ROOT = PROJECT_ROOT
DATA = ROOT / "tests/fixtures/recorded_inputs/contacts_2002"
SPEC = importlib.util.spec_from_file_location("contacts_preparation", ROOT / "scripts/contacts/prepare_contacts_2002.py")
prep = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(prep)


def fixture(pattern):
    return json.loads(next(DATA.glob(pattern + "/state.json")).read_text())


def change(state, transform):
    state = deepcopy(state)
    root = ET.fromstring(state["xml"])
    transform(root)
    state["xml"] = ET.tostring(root, encoding="unicode")
    return state


class ContactsPreparationTests(unittest.TestCase):
    def setUp(self):
        self.empty = fixture("initial-contacts-*/final")
        self.listed = fixture("saved-list-*/final")
        self.blank = fixture("local-create-form-*/final")
        self.partial = fixture("phone-handoff-*/after_01")
        self.saved = fixture("saved-target-*/final")
        self.drawer = fixture("cleaned-drawer-*/final")
        self.discard = fixture("phone-handoff-*/final")

    def test_calibrated_inventory_forms_and_saved_detail_have_independent_evidence(self):
        self.assertEqual(prep.inspect_contact_list(self.empty)["count"], 0)
        self.assertEqual(prep.inspect_contact_list(self.listed)["names"], [prep.NAME])
        self.assertEqual(prep.inspect_form(self.blank)["kind"], "blank")
        self.assertEqual(prep.inspect_form(self.partial)["fields"]["Phone"], [prep.PHONE, ""])
        self.assertEqual(prep.inspect_saved_contact(self.saved)["phone_type"], "Mobile")

    def test_unknown_duplicate_hidden_or_filtered_list_is_refused(self):
        cases = [
            change(self.listed, lambda root: prep.one(root, prep.PREFIX + "cliv_name_textview").set("text", "Someone else")),
            change(self.listed, lambda root: prep.one(root, "android:id/list").append(
                deepcopy(prep.one(root, "android:id/list")[0]))),
            change(self.listed, lambda root: prep.one(root, "android:id/list").set("scrollable", "true")),
            change(self.listed, lambda root: ET.SubElement(root, "node", {"class": "android.widget.EditText", "text": "ResumeBench"})),
            change(self.listed, lambda root: next(n for n in root.iter() if n.get("text") == "Contacts").set("text", "Favorites")),
        ]
        for state in cases:
            with self.subTest(xml=state["xml"]), self.assertRaises(prep.PreparationError):
                prep.inspect_contact_list(state)

    def test_unknown_form_data_is_never_discarded(self):
        def filled_phone(root):
            return next(n for n in root.iter() if n.get("hint") == "Phone" and n.get("showing-hint") == "false")

        cases = [
            change(self.partial, lambda root: filled_phone(root).set("text", "2025559999")),
            change(self.partial, lambda root: ET.SubElement(root, "node", {"class": "android.widget.EditText", "hint": "Notes", "text": "Private", "showing-hint": "false"})),
            change(self.partial, lambda root: prep.one(root, prep.PREFIX + "account_name").set("text", "Personal account")),
            change(self.partial, lambda root: next(n for n in root.iter() if n.get("text") == "Mobile").set("text", "Work")),
            change(self.blank, lambda root: next(n for n in root.iter() if n.get("hint") == "Phone").set("showing-hint", "false")),
            change(self.blank, lambda root: next(n for n in root.iter() if n.get("text") == "Create new contact").set("text", "Edit contact")),
        ]
        for state in cases:
            with self.subTest(xml=state["xml"]), tempfile.TemporaryDirectory() as directory:
                device, checker, report = Mock(), Mock(), {}
                device.capture.return_value = state
                helper = prep.ContactsPreparer(device, checker, Path(directory), report)
                with self.assertRaises(prep.PreparationError):
                    helper.run("baseline", remove_test_contact=True)
                controls = [call.args[0] for call in device.execute_control.call_args_list]
                self.assertEqual(controls, [{"op": "hide_keyboard"}])

    def test_saved_field_values_must_match_their_own_types_and_cardinality(self):
        cases = [
            change(self.saved, lambda root: next(n for n in root.iter() if n.get("text") == "Mobile").set("text", "Home")),
            change(self.saved, lambda root: next(n for n in root.iter() if n.get("text") == prep.EMAIL).set("text", "private@example.com")),
            change(self.saved, lambda root: ET.SubElement(root, "node", {"resource-id": prep.PREFIX + "header", "text": "Additional private field"})),
            change(self.saved, lambda root: next(n for n in root.iter() if n.get("content-desc", "").startswith("Call Mobile")).set("content-desc", "Call Home (202) 555-0147")),
        ]
        for state in cases:
            with self.subTest(xml=state["xml"]), self.assertRaises(prep.PreparationError):
                prep.inspect_saved_contact(state)

    def test_record_deletion_requires_flag_and_list_inventory_is_retained(self):
        device, checker, report = Mock(), Mock(), {}
        device.capture.return_value = self.listed
        with tempfile.TemporaryDirectory() as directory:
            helper = prep.ContactsPreparer(device, checker, Path(directory), report)
            helper.verify_navigation = Mock()
            with self.assertRaisesRegex(prep.PreparationError, "--remove-test-contact"):
                helper.run("baseline")
        self.assertEqual(report["initial_inventory"]["count"], 1)
        self.assertEqual(report["initial_inventory"]["names"], [prep.NAME])
        device.execute_control.assert_not_called()

    def test_empty_form_with_nonempty_first_name_is_not_assumed_owned(self):
        def change_name(root):
            first = next(n for n in root.iter() if n.get("hint") == "First name")
            first.set("text", "ResumeBench")
            first.set("showing-hint", "false")

        with self.assertRaisesRegex(prep.PreparationError, "not uniquely"):
            prep.inspect_form(change(self.blank, change_name))

    def test_navigation_guard_rejects_extra_account_labels_and_hidden_rows(self):
        evidence = prep.inspect_navigation(self.drawer)
        self.assertFalse(evidence["account_rows_visible"])
        self.assertFalse(evidence["database_accounts_verified"])
        cases = [
            change(self.drawer, lambda root: prep.one(root, prep.PREFIX + "list").set("scrollable", "true")),
            change(self.drawer, lambda root: ET.SubElement(prep.one(root, prep.PREFIX + "list"), "node",
                {"resource-id": prep.PREFIX + "nav_account", "text": "personal@example.com"})),
            change(self.drawer, lambda root: ET.SubElement(prep.one(root, prep.PREFIX + "nav_groups"), "node",
                {"text": "Private label"})),
            change(self.drawer, lambda root: prep.one(prep.one(root, prep.PREFIX + "nav_all_contacts"),
                prep.PREFIX + "title").set("text", "Personal account")),
        ]
        for state in cases:
            with self.subTest(xml=state["xml"]), self.assertRaises(prep.PreparationError):
                prep.inspect_navigation(state)

    def test_baseline_preparation_selects_all_contacts_after_drawer_verification(self):
        device, checker, report = Mock(), Mock(), {}
        device.capture.side_effect = [self.empty, self.drawer, self.drawer, self.empty, self.empty, self.empty]
        checker.check.return_value = {"status": "true"}
        with tempfile.TemporaryDirectory() as directory:
            helper = prep.ContactsPreparer(device, checker, Path(directory), report)
            helper.run("baseline")
        controls = [call.args[0] for call in device.execute_control.call_args_list]
        self.assertEqual([action["target"]["value"] for action in controls],
                         ["Open navigation drawer", prep.PREFIX + "nav_all_contacts"])
        self.assertEqual(report["initial_inventory"]["count"], 0)
        self.assertEqual(report["final_check"], "contacts_2002_home")

    def test_known_partial_form_uses_calibrated_discard_confirmation(self):
        device, checker, report = Mock(), Mock(), {}
        device.capture.side_effect = [self.partial, self.partial, self.partial, self.discard, self.discard,
                                      self.empty, self.empty, self.empty, self.empty]
        checker.check.return_value = {"status": "true"}
        with tempfile.TemporaryDirectory() as directory:
            helper = prep.ContactsPreparer(device, checker, Path(directory), report)
            helper.verify_navigation = Mock()
            helper.run("baseline")
        controls = [call.args[0] for call in device.execute_control.call_args_list]
        self.assertEqual(controls[0], {"op": "hide_keyboard"})
        self.assertEqual([action["target"]["value"] for action in controls[1:]], ["Cancel", "android:id/button1"])
        self.assertEqual(report["discarded_form"]["kind"], "known_partial")
        self.assertEqual(report["baseline_inventory"]["count"], 0)

    def test_deletion_records_single_row_and_saved_field_proof_before_confirming(self):
        device, checker, report = Mock(), Mock(), {}
        menu = fixture("saved-menu-*/final")
        confirmation = fixture("delete-confirm-*/final")
        device.capture.side_effect = [self.listed, self.listed, self.saved, self.saved,
                                      menu, menu, confirmation, confirmation, self.empty, self.empty]
        checker.check.return_value = {"status": "true"}

        def execute(action, **kwargs):
            if action.get("target", {}).get("value") == "android:id/button1":
                self.assertEqual(report["initial_inventory"]["count"], 1)
                self.assertEqual(report["initial_inventory"]["names"], [prep.NAME])
                self.assertEqual(report["deleted_contact_evidence"]["phone"], prep.PHONE)
                self.assertEqual(report["deleted_contact_evidence"]["email"], prep.EMAIL)

        device.execute_control.side_effect = execute
        with tempfile.TemporaryDirectory() as directory:
            helper = prep.ContactsPreparer(device, checker, Path(directory), report)
            helper.verify_navigation = Mock()
            helper.run("baseline", remove_test_contact=True)
        controls = [call.args[0] for call in device.execute_control.call_args_list]
        self.assertEqual([action["target"]["value"] for action in controls], [
            prep.PREFIX + "cliv_name_textview", "More options",
            '//*[@resource-id="android:id/title" and @text="Delete"]', "android:id/button1",
        ])
        self.assertEqual(report["baseline_inventory"]["count"], 0)

    def test_navigation_guard_scopes_rows_to_drawer_not_underlying_contact_list(self):
        def put_saved_list_behind_drawer(root):
            content = prep.one(root, prep.PREFIX + "content_frame")
            saved_content = prep.one(prep.tree(self.listed), prep.PREFIX + "content_frame")
            content.clear()
            content.attrib.update(saved_content.attrib)
            content.extend(deepcopy(list(saved_content)))

        combined = change(self.drawer, put_saved_list_behind_drawer)
        self.assertEqual(len(prep.nodes(prep.tree(combined), prep.PREFIX + "cliv_name_textview")), 1)
        evidence = prep.inspect_navigation(combined)
        self.assertEqual(evidence["visible_titles"], ["Contacts", "Labels", "Create label", "Settings"])

    def test_prepared_entry_hides_keyboard_before_strict_blank_form_validation(self):
        keyboard = fixture("preparations/preparation-i0vzi301/captures/028_contacts_2002_entry")
        with self.assertRaisesRegex(prep.PreparationError, "Scrollable"):
            prep.inspect_form(keyboard)
        device, checker, report = Mock(), Mock(), {}
        device.capture.side_effect = [self.empty, self.drawer, self.drawer, self.empty,
                                      self.empty, self.empty, keyboard, keyboard, keyboard,
                                      self.blank, self.blank, self.blank]
        checker.check.return_value = {"status": "true"}
        with tempfile.TemporaryDirectory() as directory:
            helper = prep.ContactsPreparer(device, checker, Path(directory), report)
            helper.run("entry")
        controls = [call.args[0] for call in device.execute_control.call_args_list]
        self.assertEqual(controls[-1], {"op": "hide_keyboard"})
        self.assertTrue(all(action["op"] in ("click", "hide_keyboard") for action in controls))
        self.assertEqual(report["final_form"]["kind"], "blank")
        self.assertEqual(report["final_check"], "contacts_2002_entry")


if __name__ == "__main__":
    unittest.main()

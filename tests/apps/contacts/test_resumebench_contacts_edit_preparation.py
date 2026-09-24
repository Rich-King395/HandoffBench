"""Contact-edit fixture guards using recorded UI plus synthetic counterexamples."""

from tests.paths import PROJECT_ROOT
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
import xml.etree.ElementTree as ET

from scripts.contacts import prepare_contacts_2004 as preparation
from tests.apps.contacts.test_resumebench_contacts_provider import synthetic_snapshot

ROOT = PROJECT_ROOT
FIXTURES = ROOT / "tests/fixtures/contacts_2004"
PREFIX = preparation.PREFIX


def recorded(name):
    state = json.loads((FIXTURES / (name + ".json")).read_text())
    state["xml"] = (FIXTURES / (name + ".xml")).read_text()
    return state


def mutate(state, change):
    state = deepcopy(state)
    root = ET.fromstring(state["xml"])
    change(root)
    state["xml"] = ET.tostring(root, encoding="unicode")
    return state


def field(root, hint):
    return next(node for node in root.iter() if node.get("hint") == hint and node.get("showing-hint") == "false")


def editor(phone=preparation.OLD_PHONE, email=preparation.OLD_EMAIL):
    def change(root):
        field(root, "Phone").set("text", phone)
        field(root, "Email").set("text", email)
    return mutate(recorded("entry"), change)


def empty_snapshot():
    result = synthetic_snapshot()
    for table, count in (("contacts", "contact_count"), ("raw_contacts", "raw_contact_count"), ("data", "data_count")):
        result[table], result[count] = [], 0
    return result


class ContactsEditPreparationTests(unittest.TestCase):
    def helper(self, directory, snapshot=None):
        device, checker, provider, report = Mock(), Mock(), Mock(), {}
        provider.return_value = synthetic_snapshot() if snapshot is None else snapshot
        helper = preparation.ContactsEditPreparer(device, checker, Path(directory), report, provider)
        return helper, device, provider, report

    def test_recorded_entry_and_detail_bind_expected_values(self):
        entry = preparation.inspect_editor(recorded("entry"))
        detail = preparation.inspect_detail(recorded("detail"))
        self.assertEqual(entry["fields"]["First name"], ["ResumeBench"])
        self.assertEqual(entry["fields"]["Last name"], ["Alex"])
        self.assertEqual(entry["phone"], preparation.OLD_PHONE)
        self.assertEqual(detail, {"phone": preparation.OLD_PHONE, "email": preparation.OLD_EMAIL})

    def test_recorded_provider_is_the_single_owned_contact(self):
        snapshot = json.loads((FIXTURES / "provider_initial_recording.json").read_text())["snapshot"]
        result = preparation.inspect_provider(snapshot)
        self.assertEqual(result["contact"], preparation.CONTACT)
        self.assertEqual(result["identity"], {"contact_id": 4, "raw_contact_id": 4})

    def test_all_four_known_old_new_combinations_are_resettable(self):
        for phone in (preparation.OLD_PHONE, preparation.NEW_PHONE):
            for email in (preparation.OLD_EMAIL, preparation.NEW_EMAIL):
                with self.subTest(phone=phone, email=email):
                    expected = {**preparation.CONTACT, "phone": phone, "email": email}
                    self.assertEqual(preparation.inspect_provider(synthetic_snapshot(expected))["contact"], expected)
                    inspected = preparation.inspect_editor(editor(phone, email))
                    self.assertEqual((inspected["phone"], inspected["email"]), (phone, email))

    def test_provider_errors_unknown_records_and_tombstones_are_not_empty(self):
        bad = [{"status": "error"}, synthetic_snapshot({**preparation.CONTACT, "email": "private@example.com"})]
        extra = synthetic_snapshot()
        extra["data"].append({**extra["data"][0], "_id": 99})
        extra["data_count"] += 1
        bad.append(extra)
        tombstone = empty_snapshot()
        tombstone["raw_contacts"] = [{"_id": 20, "contact_id": 10, "account_name": None, "account_type": None, "deleted": 1}]
        tombstone["raw_contact_count"] = 1
        bad.append(tombstone)
        for snapshot in bad:
            with self.subTest(snapshot=snapshot), self.assertRaises(preparation.PreparationError):
                preparation.inspect_provider(snapshot)
        self.assertEqual(preparation.inspect_provider(empty_snapshot())["kind"], "empty")

    def test_unknown_visible_fields_duplicates_foreign_nodes_and_wrong_type_are_refused(self):
        def duplicate(root):
            node = field(root, "Phone")
            parent = next(n for n in root.iter() if node in list(n))
            parent.append(deepcopy(node))

        def wrong_type(root):
            phone = field(root, "Phone")
            parent = next(n for n in root.iter() if phone in list(n))
            while not preparation.nodes(parent, "android:id/text1"):
                parent = next(n for n in root.iter() if parent in list(n))
            preparation.one(parent, "android:id/text1").set("text", "Work")

        cases = [lambda r: field(r, "First name").set("text", "Other"),
                 lambda r: field(r, "Phone").set("text", "2025550199"),
                 lambda r: field(r, "Email").set("text", "private@example.com"),
                 lambda r: field(r, "Phone").set("package", "com.other"), duplicate, wrong_type,
                 lambda r: ET.SubElement(r, "node", {"class": "android.widget.EditText", "hint": "Notes", "text": "Unknown"}),
                 lambda r: ET.SubElement(r, "node", {"class": "android.widget.ScrollView", "scrollable": "true"})]
        for transform in cases:
            with self.subTest(transform=transform), self.assertRaises(preparation.PreparationError):
                preparation.inspect_editor(mutate(recorded("entry"), transform))

    def test_cleared_email_requires_explicit_recovery_and_is_not_an_entry(self):
        def remove_filled_email(root):
            node = field(root, "Email")
            parent = next(n for n in root.iter() if node in list(n))
            parent.remove(node)

        state = mutate(recorded("entry"), remove_filled_email)
        with self.assertRaises(preparation.PreparationError):
            preparation.inspect_editor(state)
        self.assertEqual(preparation.inspect_editor(state, allow_missing_email=True)["email"], "")
        with tempfile.TemporaryDirectory() as directory:
            helper, device, _, _ = self.helper(directory)
            with self.assertRaisesRegex(preparation.PreparationError, "--reset-test-contact"):
                helper.run("baseline", discard_known_cleared_email=True)
            device.execute_control.assert_not_called()

    def test_unknown_provider_is_refused_before_any_ui_action(self):
        with tempfile.TemporaryDirectory() as directory:
            helper, device, _, report = self.helper(directory, {"status": "error", "reason": "unavailable"})
            with self.assertRaises(preparation.PreparationError):
                helper.run("baseline", True, True)
            device.execute_control.assert_not_called()
            device.capture.assert_not_called()
            self.assertEqual(len(report["provider_snapshots"]), 1)

    def test_seeding_and_reset_each_require_their_distinct_flags(self):
        changed = synthetic_snapshot({**preparation.CONTACT, "email": preparation.NEW_EMAIL})
        for snapshot, flags, flag_name in ((empty_snapshot(), {}, "--seed-test-contact"),
                                          (changed, {"seed_test_contact": True}, "--reset-test-contact")):
            with self.subTest(flag_name=flag_name), tempfile.TemporaryDirectory() as directory:
                helper, device, _, _ = self.helper(directory, snapshot)
                with self.assertRaisesRegex(preparation.PreparationError, flag_name):
                    helper.run("baseline", **flags)
                device.execute_control.assert_not_called()

    def test_discard_only_cancels_verified_known_draft_and_keeps_provider_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            helper, device, _, report = self.helper(directory)
            helper.visible_editor = Mock(return_value=(editor(email=preparation.NEW_EMAIL),
                preparation.inspect_editor(editor(email=preparation.NEW_EMAIL))))
            helper.click = Mock()
            helper.wait = Mock(return_value=recorded("detail"))
            expected = preparation.inspect_provider(synthetic_snapshot())
            helper.discard_editor(expected, authorized=True)
            helper.click.assert_called_once_with("accessibility_id", "Cancel")
            self.assertEqual(report["discarded_form"]["email"], preparation.NEW_EMAIL)
            self.assertIn("not_hidden_unsaved_fields", report["discard_verification_scope"])
            device.execute_control.assert_not_called()

    def test_unsaved_changes_cannot_be_discarded_without_reset(self):
        with tempfile.TemporaryDirectory() as directory:
            helper, _, _, _ = self.helper(directory)
            helper.visible_editor = Mock(return_value=(editor(email=preparation.NEW_EMAIL),
                preparation.inspect_editor(editor(email=preparation.NEW_EMAIL))))
            helper.click = Mock()
            with self.assertRaisesRegex(preparation.PreparationError, "--reset-test-contact"):
                helper.discard_editor(preparation.inspect_provider(synthetic_snapshot()), authorized=False)
            helper.click.assert_not_called()

    def test_existing_field_reset_uses_one_atomic_replace_and_no_clear(self):
        with tempfile.TemporaryDirectory() as directory:
            helper, _, _, _ = self.helper(directory)
            helper.act = Mock()
            helper.visible_editor = Mock(return_value=(recorded("entry"), preparation.inspect_editor(recorded("entry"))))
            helper.input_field("Email", preparation.OLD_EMAIL)
            action = helper.act.call_args.args[0]
            self.assertEqual(action["op"], "replace_text")
            self.assertNotIn("clear", action)
            self.assertIn('@showing-hint="false"', action["target"]["value"])

    def test_delete_requires_provider_identity_still_matches_before_confirmation(self):
        with tempfile.TemporaryDirectory() as directory:
            helper, _, _, _ = self.helper(directory)
            expected = preparation.inspect_provider(synthetic_snapshot())
            helper.open_detail = Mock()
            helper.click = Mock()
            dialog = {"activity": [preparation.DETAIL], "xml": '<hierarchy><node resource-id="android:id/message" '
                      'text="Delete this contact?"/><node resource-id="android:id/button1" text="DELETE"/></hierarchy>'}
            helper.wait = Mock(return_value=dialog)
            helper.provider = Mock(return_value={**expected, "identity": {"contact_id": 11, "raw_contact_id": 21}})
            with self.assertRaisesRegex(preparation.PreparationError, "changed before deletion"):
                helper.delete(recorded("detail"), expected)
            self.assertNotIn((("id", "android:id/button1"), {}), helper.click.call_args_list)


if __name__ == "__main__":
    unittest.main()

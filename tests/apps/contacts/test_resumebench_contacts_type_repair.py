"""Bounded external repair guards; real recordings and synthetic negatives."""

from tests.paths import TESTS_ROOT
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
import xml.etree.ElementTree as ET

from scripts.contacts import repair_contacts_2004_types as repair
from tests.apps.contacts.test_resumebench_contacts_edit_checks import ui, mime, mutate_ui

FIXTURES = TESTS_ROOT / "fixtures/contacts_2004"


def wrong_snapshot():
    return json.loads((FIXTURES / "agent_wrong_types.json").read_text())["contacts_provider"]


def corrected(snapshot=None):
    snapshot = deepcopy(wrong_snapshot() if snapshot is None else snapshot)
    mime(snapshot, repair.PHONE_MIME)["data2"] = "2"
    mime(snapshot, repair.EMAIL_MIME)["data2"] = "1"
    return snapshot


class ContactsTypeRepairTests(unittest.TestCase):
    def helper(self, directory, snapshot=None):
        device, provider, report = Mock(), Mock(), {}
        provider.return_value = wrong_snapshot() if snapshot is None else snapshot
        helper = repair.ContactsTypeRepair(device, Mock(), Path(directory), report, provider)
        return helper, device, provider, report

    def test_recorded_wrong_types_are_bounded_owned_record(self):
        result = repair.inspect_repair_provider(wrong_snapshot())
        self.assertEqual(result["types"], {"Phone": 1, "Email": 2})
        self.assertEqual(result["identity"], {"contact_id": 4, "raw_contact_id": 4})
        self.assertEqual(result["contact"]["phone"], "2025550158")

    def test_recorded_wrong_detail_and_controlled_editor_are_recognized(self):
        for inspect, name in ((repair.inspect_repair_detail, "agent_wrong_types"),
                              (repair.inspect_repair_editor, "repair_wrong_editor")):
            result = inspect(ui(name))
            self.assertEqual(result["types"], {"Phone": 1, "Email": 2})
            self.assertEqual(result["email"], "alex.new@example.com")

    def test_recorded_type_menus_support_exact_bounded_phone_scroll(self):
        self.assertNotIn("Mobile", repair.inspect_type_menu(ui("repair_phone_menu"), "Home"))
        self.assertIn("Mobile", repair.inspect_type_menu(ui("repair_phone_menu_scrolled"), "Home"))
        self.assertIn("Home", repair.inspect_type_menu(ui("repair_email_menu"), "Work"))
        with self.assertRaises(repair.PreparationError):
            repair.inspect_type_menu(ui("repair_email_menu"), "Home")

    def test_both_explicit_flags_required_before_reading_or_acting(self):
        for flags in ({}, {"reset_test_contact": True}, {"restore_known_field_types": True}):
            with self.subTest(flags=flags), tempfile.TemporaryDirectory() as directory:
                helper, device, provider, _ = self.helper(directory)
                with self.assertRaisesRegex(repair.PreparationError, "Both"):
                    helper.run(**flags)
                provider.assert_not_called()
                device.capture.assert_not_called()
                device.execute_control.assert_not_called()

    def test_unknown_types_values_names_accounts_and_extra_rows_refused(self):
        cases = [lambda s: mime(s, repair.PHONE_MIME).update(data2="3"),
                 lambda s: mime(s, repair.EMAIL_MIME).update(data2="4"),
                 lambda s: mime(s, repair.PHONE_MIME).update(data2=True),
                 lambda s: mime(s, repair.PHONE_MIME).update(data1="2025550199"),
                 lambda s: s["contacts"][0].update(display_name="Other Person"),
                 lambda s: s["contacts"][0].update(starred=1),
                 lambda s: s["raw_contacts"][0].update(account_name="private@example.com"),
                 lambda s: s["data"].append({**s["data"][0], "_id": 99})]
        for transform in cases:
            snapshot = wrong_snapshot()
            transform(snapshot)
            with self.subTest(transform=transform), tempfile.TemporaryDirectory() as directory:
                helper, device, _, _ = self.helper(directory, snapshot)
                with self.assertRaises(repair.PreparationError):
                    helper.run(reset_test_contact=True, restore_known_field_types=True)
                device.execute_control.assert_not_called()
                device.capture.assert_not_called()

    def test_initial_editor_is_refused_even_if_it_looks_owned(self):
        with tempfile.TemporaryDirectory() as directory:
            helper, device, _, _ = self.helper(directory)
            device.capture.return_value = ui("repair_wrong_editor")
            with self.assertRaisesRegex(repair.PreparationError, "unsaved editor"):
                helper.run(reset_test_contact=True, restore_known_field_types=True)
            device.execute_control.assert_not_called()

    def test_only_type_deltas_are_accepted_and_data_ids_are_reported(self):
        before, after = wrong_snapshot(), corrected()
        for row in after["data"]:
            row["_id"] += 100
        result = repair.compare_repair(before, after)
        self.assertTrue(result["all_other_projected_fields_unchanged"])
        self.assertEqual(result["before_types"], {"Phone": 1, "Email": 2})
        self.assertEqual(result["after_types"], {"Phone": 2, "Email": 1})
        self.assertTrue(all(value["after"] == value["before"] + 100 for value in result["data_row_ids"].values()))

    def test_even_allowed_old_new_value_changes_cannot_happen_during_type_repair(self):
        cases = [lambda s: mime(s, repair.EMAIL_MIME).update(data1="alex.old@example.com"),
                 lambda s: mime(s, repair.PHONE_MIME).update(data1="2025550147", data4="+12025550147"),
                 lambda s: mime(s, repair.PHONE_MIME).update(data1="2025550158"),
                 lambda s: mime(s, repair.PHONE_MIME).update(data4=None)]
        for transform in cases:
            after = corrected()
            transform(after)
            with self.subTest(transform=transform), self.assertRaises(repair.PreparationError):
                repair.compare_repair(wrong_snapshot(), after)

    def test_recreated_aggregate_raw_contact_cannot_be_accepted(self):
        after = corrected()
        after["contacts"][0]["_id"] = 104
        after["raw_contacts"][0].update(_id=204, contact_id=104)
        for row in after["data"]:
            row.update(raw_contact_id=204, contact_id=104)
        with self.assertRaisesRegex(repair.PreparationError, "identity"):
            repair.compare_repair(wrong_snapshot(), after)

    def test_wrong_type_or_missing_evidence_after_save_fails(self):
        with self.assertRaisesRegex(repair.PreparationError, "not restored"):
            repair.compare_repair(wrong_snapshot(), wrong_snapshot())
        with self.assertRaises(repair.PreparationError):
            repair.compare_repair(wrong_snapshot(), {"status": "error"})

    def test_reader_and_ui_inspectors_never_mutate_supplied_evidence(self):
        state, snapshot = ui("repair_wrong_editor"), wrong_snapshot()
        original = deepcopy((state, snapshot))
        repair.inspect_repair_editor(state)
        repair.inspect_repair_provider(snapshot)
        self.assertEqual((state, snapshot), original)

    def test_menu_rejects_foreign_or_duplicate_options(self):
        def duplicate(root):
            option = next(n for n in root.iter() if n.get("class") == "android.widget.CheckedTextView")
            parent = next(n for n in root.iter() if option in list(n))
            parent.append(deepcopy(option))
        def foreign(root):
            next(n for n in root.iter() if n.get("class") == "android.widget.ListView").set("package", "com.other")
        for transform in (duplicate, foreign):
            with self.subTest(transform=transform), self.assertRaises(repair.PreparationError):
                repair.inspect_type_menu(mutate_ui(ui("repair_phone_menu"), transform), "Home")


if __name__ == "__main__":
    unittest.main()

"""Synthetic two-contact evidence; no device, network, or model access."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from resumebench.evaluation.apps import contacts_provider as provider
from resumebench.evaluation.checks import Checker, CheckConfigError
from resumebench.evaluation.apps.contacts_checks import ContactsCheckConfigError, EMAIL_MIME, NAME_MIME, PHONE_MIME, bind_contacts_identity
from resumebench.evaluation.apps.contacts_set_checks import bind_contacts_set, evaluate_contacts_set, validate_contacts_set_rule
from tests.apps.contacts.test_resumebench_contacts_provider import synthetic_snapshot, inventory_outputs


CONTACTS = {
    "alex": {"display_name": "ResumeBench Alex", "given_name": "ResumeBench", "family_name": "Alex",
             "phone": "2025550147", "email": "alex.favorite@example.com", "phone_type": 2, "email_type": 1, "starred": 0},
    "taylor": {"display_name": "ResumeBench Taylor", "given_name": "ResumeBench", "family_name": "Taylor",
               "phone": "2025550169", "email": "taylor.favorite@example.com", "phone_type": 2, "email_type": 1, "starred": 0},
}


def snapshot(*, alex_starred=0, taylor_starred=0):
    alex = synthetic_snapshot(CONTACTS["alex"])
    taylor = synthetic_snapshot(CONTACTS["taylor"])
    alex["fixture_scope"] = "synthetic_contacts_2009_two_object_inventory"
    alex["contacts"][0]["starred"] = alex_starred
    taylor["contacts"][0].update(_id=11, starred=taylor_starred)
    taylor["raw_contacts"][0].update(_id=21, contact_id=11)
    for row in taylor["data"]:
        row.update(_id=row["_id"]+3, raw_contact_id=21, contact_id=11)
    for table in provider.TABLES:
        alex[table].extend(taylor[table])
        alex[provider.COUNTS[table]] = len(alex[table])
    return alex


def rule(*, goal=True):
    value = {"source": "android_contacts", "package": "com.android.contacts", "expectation": "contact_set",
             "account": {"account_name": None, "account_type": None}, "contacts": deepcopy(CONTACTS)}
    if goal:
        value["contacts"]["alex"]["starred"] = 1
        value.update(preserve_initial_identity=True, initial_contacts=deepcopy(CONTACTS))
    return value


class ContactsSetConfigTests(unittest.TestCase):
    def test_initial_and_original_identity_favorite_goal_validate(self):
        validate_contacts_set_rule(rule(goal=False))
        validate_contacts_set_rule(rule())

    def test_unknown_fields_counts_roles_types_and_account_are_rejected(self):
        invalid = []
        for extra in ({"sql": "SELECT *"}, {"exact": False}, {"initial_contact": CONTACTS["alex"]}):
            invalid.append({**rule(), **extra})
        missing_account = rule(); del missing_account["account"]; invalid.append(missing_account)
        for starred in (True, False, "0", "1", 2, -1, None):
            value = rule(); value["contacts"]["alex"]["starred"] = starred; invalid.append(value)
        for bad in ({}, {"alex": CONTACTS["alex"]}, {**CONTACTS, "third": CONTACTS["alex"]},
                    {"": CONTACTS["alex"], "taylor": CONTACTS["taylor"]},
                    {"Alex": CONTACTS["alex"], "taylor": CONTACTS["taylor"]}):
            invalid.append({**rule(), "contacts": bad})
        for account in ({"account_name": "personal", "account_type": None}, {}, None):
            invalid.append({**rule(), "account": account})
        for value in invalid:
            with self.subTest(value=value), self.assertRaises(ContactsCheckConfigError):
                validate_contacts_set_rule(value)

    def test_profiles_role_sets_and_star_transition_are_strict(self):
        invalid = []
        for field in ("display_name", "given_name", "family_name", "phone", "email"):
            value = rule(); value["contacts"]["alex"][field] += "7"; invalid.append(value)
        for field in ("display_name", "phone", "email"):
            value = rule(goal=False); value["contacts"]["taylor"][field] = value["contacts"]["alex"][field]; invalid.append(value)
        value = rule(); value["initial_contacts"]["alex"]["starred"] = 1; invalid.append(value)
        value = rule(); value["contacts"]["taylor"]["starred"] = 1; invalid.append(value)
        value = rule(); value["contacts"]["alex"]["starred"] = 0; invalid.append(value)
        value = rule(); value["initial_contacts"]["other"] = value["initial_contacts"].pop("taylor"); invalid.append(value)
        value = rule(); del value["initial_contacts"]; invalid.append(value)
        value = rule(); value["preserve_initial_identity"] = False; invalid.append(value)
        value = rule(); value["preserve_initial_identity"] = 1; invalid.append(value)
        value = rule(goal=False); value["contacts"]["alex"]["starred"] = 1; invalid.append(value)
        for value in invalid:
            with self.subTest(value=value), self.assertRaises(ContactsCheckConfigError):
                validate_contacts_set_rule(value)


class ContactsSetEvidenceTests(unittest.TestCase):
    def evaluate(self, current, initial=None):
        return evaluate_contacts_set(rule(), {"contacts_provider": current,
                                             "initial_contacts_provider": snapshot() if initial is None else initial})

    def assert_status(self, current, expected, initial=None):
        result = self.evaluate(current, initial)
        self.assertEqual(result["status"], expected, result)
        return result

    def test_unique_initial_binding_and_original_target_favorite_pass(self):
        initial = snapshot()
        bound = bind_contacts_set(initial, CONTACTS)
        self.assertEqual(bound["status"], "true", bound)
        self.assertEqual(bound["bindings"], {"alex": {"contact_id": 10, "raw_contact_id": 20},
                                               "taylor": {"contact_id": 11, "raw_contact_id": 21}})
        self.assertEqual(evaluate_contacts_set(rule(goal=False), {"contacts_provider": initial})["status"], "true")
        result = self.assert_status(snapshot(alex_starred=1), "true")
        self.assertEqual(result["initial_bindings"], bound["bindings"])

    def test_no_favorite_wrong_favorite_and_both_favorites_fail(self):
        for a, t in ((0, 0), (0, 1), (1, 1)):
            with self.subTest(starred=(a, t)):
                self.assert_status(snapshot(alex_starred=a, taylor_starred=t), "false")

    def test_binder_accepts_each_explicit_known_favorite_combination_for_preparation(self):
        for a, t in ((0, 0), (0, 1), (1, 0), (1, 1)):
            expected = deepcopy(CONTACTS)
            expected["alex"]["starred"], expected["taylor"]["starred"] = a, t
            result = bind_contacts_set(snapshot(alex_starred=a, taylor_starred=t), expected)
            self.assertEqual(result["status"], "true", result)

    def test_complete_empty_deleted_extra_contacts_and_tombstones_fail(self):
        empty = snapshot()
        for table in provider.TABLES:
            empty[table] = []; empty[provider.COUNTS[table]] = 0
        missing = snapshot(alex_starred=1)
        missing["contacts"] = missing["contacts"][:1]; missing["raw_contacts"] = missing["raw_contacts"][:1]; missing["data"] = missing["data"][:3]
        for table in provider.TABLES:
            missing[provider.COUNTS[table]] = len(missing[table])
        extra = snapshot(alex_starred=1); extra["contacts"].append({**extra["contacts"][0], "_id": 99}); extra["contact_count"] += 1
        tombstone = snapshot(alex_starred=1)
        tombstone["raw_contacts"].append({"_id": 99, "contact_id": 99, "account_name": None, "account_type": None, "deleted": 1}); tombstone["raw_contact_count"] += 1
        for current in (empty, missing, extra, tombstone):
            self.assert_status(current, "false")

    def test_renamed_modified_or_cross_borrowed_protected_fields_fail(self):
        for index, field, value in ((1, "data1", "2025550199"), (2, "data1", "wrong@example.com"),
                                    (0, "data2", "Different"), (1, "data2", "1"), (2, "data2", "2"),
                                    (0, "data5", "Middle"), (2, "data3", "Custom label")):
            current = snapshot(alex_starred=1)
            current["data"][index + 3][field] = value
            with self.subTest(index=index, field=field):
                self.assert_status(current, "false")
        current = snapshot(alex_starred=1)
        current["data"][1]["data1"], current["data"][4]["data1"] = current["data"][4]["data1"], current["data"][1]["data1"]
        self.assert_status(current, "false")

    def test_contact_or_raw_rebuild_cannot_rebind_by_same_name(self):
        for layer in ("contact", "raw", "both"):
            current = snapshot(alex_starred=1)
            if layer in ("contact", "both"):
                current["contacts"][0]["_id"] = 100
                current["raw_contacts"][0]["contact_id"] = 100
                for row in current["data"][:3]:row["contact_id"] = 100
            if layer in ("raw", "both"):
                current["raw_contacts"][0]["_id"] = 200
                for row in current["data"][:3]:row["raw_contact_id"] = 200
            with self.subTest(layer=layer):self.assert_status(current, "false")

    def test_swapping_full_profiles_or_raw_ownership_cannot_preserve_role_identity(self):
        current = snapshot(alex_starred=1)
        for field in ("display_name", "starred"):
            current["contacts"][0][field], current["contacts"][1][field] = current["contacts"][1][field], current["contacts"][0][field]
        for i in range(3):
            for field in provider.DATA_SCHEMA:
                if field.startswith("data"):
                    current["data"][i][field], current["data"][i+3][field] = current["data"][i+3][field], current["data"][i][field]
        self.assert_status(current, "false")
        # Rebinding the final names alone would have accepted this permutation.
        expected = deepcopy(CONTACTS); expected["alex"]["starred"] = 1
        self.assertEqual(bind_contacts_set(current, expected)["status"], "true")
        current = snapshot(alex_starred=1)
        current["raw_contacts"][0]["contact_id"], current["raw_contacts"][1]["contact_id"] = 11, 10
        for row in current["data"]:row["contact_id"] = 11 if row["raw_contact_id"] == 20 else 10
        self.assert_status(current, "false")

    def test_unknown_extra_data_wrong_account_and_duplicate_names_fail(self):
        unknown = snapshot(alex_starred=1); unknown["data"][2]["mimetype"] = "vnd.android.cursor.item/note"
        extra = snapshot(alex_starred=1); extra["data"].append({**extra["data"][2], "_id": 99}); extra["data_count"] += 1
        account = snapshot(alex_starred=1); account["raw_contacts"][1]["account_name"] = "real.user@example.com"
        duplicate = snapshot(alex_starred=1); duplicate["contacts"][1]["display_name"] = "ResumeBench Alex"
        blob = snapshot(alex_starred=1); blob["data"][0]["data15_is_null"] = 0
        for current in (unknown, extra, account, duplicate, blob):self.assert_status(current, "false")

    def test_missing_failed_or_unowned_initial_is_error_and_never_inferred_from_final(self):
        for initial in ({}, {"status": "error", "reason": "permission denied"}, snapshot(alex_starred=1)):
            self.assert_status(snapshot(alex_starred=1), "error", initial)
        result = evaluate_contacts_set(rule(), {"contacts_provider": snapshot(alex_starred=1)})
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["reason"], "initial_contacts_binding_unavailable")

    def test_malformed_counts_types_ids_foreign_keys_and_read_errors_are_errors(self):
        cases = [{"status": "error", "reason": "timeout"}]
        for table, field, value in (("contacts", "_id", 11), ("contacts", "starred", True),
                                    ("raw_contacts", "contact_id", 999), ("data", "raw_contact_id", 999),
                                    ("data", "contact_id", 999), ("data", "data15_is_null", None)):
            current = snapshot(alex_starred=1); current[table][0][field] = value; cases.append(current)
        current = snapshot(alex_starred=1); current["data_count"] = 5; cases.append(current)
        current = snapshot(alex_starred=1); current["data"][0]["unknown_column"] = "x"; cases.append(current)
        for current in cases:self.assert_status(current, "error")

    def test_data_row_replacement_and_row_order_do_not_replace_the_contact(self):
        current = snapshot(alex_starred=1)
        for row in current["data"]:row["_id"] += 100
        for table in provider.TABLES:current[table].reverse()
        self.assert_status(current, "true")

    def test_evaluation_is_pure_and_v4_single_object_keeps_unstarred_semantics(self):
        initial, current, specification = snapshot(), snapshot(alex_starred=1), rule()
        before = deepcopy((initial, current, specification))
        self.assertEqual(evaluate_contacts_set(specification, {"contacts_provider": current, "initial_contacts_provider": initial})["status"], "true")
        self.assertEqual((initial, current, specification), before)
        single = synthetic_snapshot(CONTACTS["alex"])
        self.assertEqual(bind_contacts_identity(single, CONTACTS["alex"])["status"], "true")
        single["contacts"][0]["starred"] = 1
        self.assertEqual(bind_contacts_identity(single, CONTACTS["alex"])["status"], "false")

    def test_existing_read_only_reader_collects_complete_duo_with_31_queries(self):
        expected = snapshot()
        with patch.object(provider.subprocess, "run", side_effect=inventory_outputs(expected)) as execute:
            read = provider.read_contacts_snapshot("/fake/adb", "synthetic-two-contacts")
        self.assertEqual(read["status"], "ok", read)
        self.assertEqual(execute.call_count, 31)
        self.assertEqual(bind_contacts_set(read, CONTACTS)["status"], "true")
        self.assertEqual(read["model_calls"], 0)


class ContactsSetDispatchTests(unittest.TestCase):
    def test_v4_rejects_set_semantics_and_v5_dispatches_its_private_source(self):
        with self.assertRaises(CheckConfigError):
            Checker({"version": 4, "checks": {"duo": rule()}})
        checker = Checker({"version": 5, "checks": {"duo": rule()}})
        self.assertEqual(checker.required_evidence("duo"), {"android_contacts"})
        result = checker.check("duo", {"contacts_provider": snapshot(alex_starred=1), "initial_contacts_provider": snapshot()})
        self.assertEqual(result["status"], "true", result)
        self.assertEqual(result["provider_status"], "true")

    def test_v5_does_not_reinterpret_legacy_single_contact_as_a_set_or_allow_favorites(self):
        contact = {k: v for k, v in CONTACTS["alex"].items() if k != "starred"}
        legacy = {"source": "android_contacts", "package": "com.android.contacts", "expectation": "contact", "contact": contact}
        checker = Checker({"version": 5, "checks": {"legacy": legacy}})
        saved = synthetic_snapshot(contact)
        self.assertEqual(checker.check("legacy", {"contacts_provider": saved})["status"], "true")
        saved["contacts"][0]["starred"] = 1
        self.assertEqual(checker.check("legacy", {"contacts_provider": saved})["status"], "false")

    def test_ui_guard_cannot_override_provider_failure_or_missing_initial_identity(self):
        home = {**rule(goal=False), "ui_check": "home_ui"}
        ui = {"activity": "com.android.contacts/.Home", "package": "com.android.contacts",
              "conditions": [{"name": "home", "equals": {"text": "Contacts"}, "exactly": 1}]}
        checker = Checker({"version": 5, "checks": {"home": home, "home_ui": ui, "goal": rule()}})
        visible = {"activity": ["com.android.contacts/.Home"], "xml": '<hierarchy><node package="com.android.contacts" text="Contacts"/></hierarchy>'}
        bad = snapshot(alex_starred=1)
        verdict = checker.check("home", {**visible, "contacts_provider": bad})
        self.assertEqual(verdict["ui_check"]["status"], "true")
        self.assertEqual(verdict["provider_status"], "false")
        self.assertEqual(verdict["status"], "false")
        self.assertEqual(checker.check("home", {**visible, "contacts_provider": {"status": "error"}})["status"], "error")
        self.assertEqual(checker.check("goal", {**visible, "contacts_provider": bad})["status"], "error")

    def test_provider_and_ui_results_stay_separate_for_an_alternative_entry(self):
        home = {**rule(goal=False), "ui_check": "home_ui"}
        ui = {"activity": "com.android.contacts/.Home", "package": "com.android.contacts",
              "conditions": [{"name": "home", "equals": {"text": "Contacts"}, "exactly": 1}]}
        checker = Checker({"version": 5, "checks": {"home": home, "home_ui": ui}})
        state = {"contacts_provider": snapshot(), "activity": ["com.android.contacts/.Home"],
                 "xml": '<hierarchy><node package="com.android.contacts" text="Alex detail"/></hierarchy>'}
        result = checker.check("home", state)
        self.assertEqual(result["provider_status"], "true")
        self.assertEqual(result["ui_check"]["status"], "false")
        self.assertEqual(result["status"], "false")


if __name__ == "__main__":
    unittest.main()

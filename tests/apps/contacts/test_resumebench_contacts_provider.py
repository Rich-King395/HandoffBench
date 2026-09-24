"""ContactsProvider recording replay and explicitly synthetic counterexamples.

The counterexamples cover permissions/truncation/races, object replacement and
false positives from extra rows or field/type confusion. No ADB is contacted.
"""

from tests.paths import TESTS_ROOT
from copy import deepcopy
import json
from pathlib import Path
import shlex
import subprocess
import types
import unittest
from unittest.mock import patch

from resumebench.evaluation.apps import contacts_provider as provider
from resumebench.evaluation.apps.contacts_checks import (ContactsCheckConfigError, EMAIL_MIME, NAME_MIME, PHONE_MIME,
                                         bind_contacts_identity, evaluate_contacts, validate_contacts_rule)

INITIAL_CONTACT = {"display_name": "ResumeBench Alex", "given_name": "ResumeBench", "family_name": "Alex",
                   "phone": "2025550147", "email": "alex.old@example.com", "phone_type": 2, "email_type": 1}
FINAL_CONTACT = {**INITIAL_CONTACT, "phone": "2025550158", "email": "alex.new@example.com"}


def synthetic_snapshot(contact=None):
    contact = INITIAL_CONTACT if contact is None else contact
    rows = []
    for index, (mime, values) in enumerate([
        (NAME_MIME, {"data1": contact["display_name"], "data2": contact["given_name"], "data3": contact["family_name"]}),
        (PHONE_MIME, {"data1": contact["phone"], "data2": "2", "data4": "+1" + contact["phone"]}),
        (EMAIL_MIME, {"data1": contact["email"], "data2": "1"}),
    ], start=30):
        rows.append({**{name: None for name in provider.DATA_SCHEMA}, "_id": index, "raw_contact_id": 20,
                     "contact_id": 10, "mimetype": mime, "data15_is_null": 1, **values})
    return {"fixture_scope": "synthetic_contacts_provider_inventory", "status": "ok",
            "source_authority": provider.AUTHORITY, "scope": "contacts_provider_readonly_evidence", "model_calls": 0,
            "contacts": [{"_id": 10, "display_name": contact["display_name"], "starred": 0, "has_phone_number": 1}],
            "raw_contacts": [{"_id": 20, "contact_id": 10, "account_name": None, "account_type": None, "deleted": 0}],
            "data": rows, "contact_count": 1, "raw_contact_count": 1, "data_count": 3}


def rule(*, preserve=False):
    result = {"source": "android_contacts", "package": "com.android.contacts", "expectation": "contact",
              "account": {"account_name": None, "account_type": None}, "contact": deepcopy(FINAL_CONTACT)}
    if preserve:
        result.update(preserve_initial_identity=True, initial_contact=deepcopy(INITIAL_CONTACT))
    return result


def plain(rows, schema):
    if not rows:
        return "No result found.\n"
    lines = []
    for index, row in enumerate(rows):
        values = []
        for name in schema:
            column = "data15" if name == "data15_is_null" else name
            value = row[name]
            text = ("NULL" if value == 1 else "unexpected blob") if name == "data15_is_null" else (
                "NULL" if value is None else str(value))
            values.append(f"{column}={text}")
        lines.append(f"Row: {index} " + ", ".join(values))
    return "\n".join(lines) + "\n"


def result(stdout, *, stderr="", returncode=0):
    return types.SimpleNamespace(stdout=stdout, stderr=stderr, returncode=returncode)


def inventory_outputs(snapshot):
    ids = [result(plain(snapshot[table], {"_id": "int"})) for table in provider.TABLES]
    full = []
    for table, schema in provider.TABLES.items():
        full.append(result(plain(snapshot[table], schema)))
        for row in snapshot[table]:
            if any(value is None for value in row.values()) or row.get("data15_is_null") == 1:
                full.append(result(f"Row: 0 _id={row['_id']}\n"))
    return ids + full + ids + full + ids


class ContactsProviderReaderTests(unittest.TestCase):
    def test_actual_provider_recording_replays_plain_columns_and_null_proofs(self):
        path = TESTS_ROOT / "fixtures/contacts_2004/provider_initial_recording.json"
        recording = json.loads(path.read_text())
        self.assertEqual(recording["fixture_scope"], "recorded_device_evidence")
        original = recording["snapshot"]
        outputs = [result(op["stdout"], stderr=op["stderr"], returncode=op["returncode"])
                   for op in original["operations"]]
        with patch.object(provider.subprocess, "run", side_effect=outputs) as execute:
            snapshot = provider.read_contacts_snapshot("/fake/adb", "recording-replay")
        self.assertEqual(snapshot["status"], "ok", snapshot)
        for table in provider.TABLES:
            self.assertEqual(snapshot[table], original[table])
            self.assertEqual(snapshot[provider.COUNTS[table]], original[provider.COUNTS[table]])
        for operation, call in zip(original["operations"], execute.call_args_list):
            self.assertEqual(shlex.split(call.args[0][4]), operation["arguments"])
        binding = bind_contacts_identity(snapshot, INITIAL_CONTACT)
        self.assertEqual(binding["status"], "true", binding)
        self.assertEqual(binding["binding"], {"contact_id": 4, "raw_contact_id": 4})

    def test_synthetic_inventory_has_independent_ids_double_reads_and_null_proofs(self):
        fixture = synthetic_snapshot()
        with patch.object(provider.subprocess, "run", side_effect=inventory_outputs(fixture)) as execute:
            snapshot = provider.read_contacts_snapshot("/fake/adb", "emulator-5554")
        self.assertEqual(snapshot["status"], "ok", snapshot)
        for table in provider.TABLES:
            self.assertEqual(snapshot[table], fixture[table])
            self.assertEqual(snapshot[provider.COUNTS[table]], fixture[provider.COUNTS[table]])
        self.assertEqual(len(snapshot["operations"]), 23)
        self.assertEqual(snapshot["model_calls"], 0)
        null_proofs = 0
        for call in execute.call_args_list:
            argv = call.args[0]
            self.assertEqual(argv[:4], ["/fake/adb", "-s", "emulator-5554", "shell"])
            command = shlex.split(argv[4])
            provider.ContactsProviderReader._validate_query(command)
            self.assertEqual(command[:2], ["content", "query"])
            if "--where" in command:
                null_proofs += 1
                self.assertEqual(command[5], "_id")
                self.assertIn(" IS NULL", command[-1])
            self.assertNotIn("shell", call.kwargs)
            self.assertLessEqual(call.kwargs["timeout"], 30)
        self.assertEqual(null_proofs, 8)

    def test_permission_stderr_exit_and_timeout_are_not_empty_inventories(self):
        failures = [result("java.lang.SecurityException: Permission Denial"),
                    result("No result found.", stderr="permission denied"), result("No result found.", returncode=1),
                    subprocess.TimeoutExpired(["adb"], 1)]
        for failure in failures:
            with self.subTest(failure=failure), patch.object(provider.subprocess, "run", side_effect=[failure]):
                snapshot = provider.read_contacts_snapshot("/fake/adb", "serial")
            self.assertEqual(snapshot["status"], "error")
            self.assertNotIn("contacts", snapshot)
            self.assertEqual(len(snapshot["operations"]), 1)

    def test_deadline_bounds_commands_and_expired_or_invalid_deadline_executes_nothing(self):
        with patch.object(provider.time, "monotonic", return_value=100), patch.object(provider.subprocess, "run") as execute:
            for deadline in (99, 100, True, float("nan"), float("inf")):
                with self.subTest(deadline=deadline):
                    self.assertEqual(provider.read_contacts_snapshot("/fake/adb", "serial", deadline=deadline)["status"], "error")
            execute.assert_not_called()
        with patch.object(provider.time, "monotonic", return_value=100), patch.object(
                provider.subprocess, "run", side_effect=inventory_outputs(synthetic_snapshot())) as execute:
            self.assertEqual(provider.read_contacts_snapshot("/fake/adb", "serial", deadline=101)["status"], "ok")
        self.assertTrue(all(call.kwargs["timeout"] == 1 for call in execute.call_args_list))

    def test_arbitrary_filtered_mutating_or_expression_queries_never_execute(self):
        reader = provider.ContactsProviderReader("serial", "/fake/adb")
        prefix = ["content", "query", "--uri", provider.AUTHORITY + "/contacts", "--projection"]
        commands = [["content", "delete", "--uri", provider.AUTHORITY + "/contacts"],
                    prefix + ["data1"], prefix + ["_id", "--where", "_id=10"],
                    prefix + ["_id", "--where", "_id=10 AND arbitrary IS NULL"],
                    prefix + ["_id", "--where", "_id=10 OR display_name IS NULL"],
                    prefix + ["count(*) AS count"], ["sh", "-c", "echo test"]]
        with patch.object(provider.subprocess, "run") as execute:
            for command in commands:
                with self.subTest(command=command), self.assertRaises(provider.ContactsProviderReadError):
                    reader.shell(command)
            execute.assert_not_called()

    def test_id_list_truncation_drift_and_same_count_value_edit_invalidate_snapshot(self):
        for position, replacement in [(0, "Row: 0 _id=10\nRow: 1 _id=11\n"),
                                       (10, "No result found."), (22, "Row: 0 _id=30\nRow: 1 _id=31\n")]:
            outputs = inventory_outputs(synthetic_snapshot())
            outputs[position] = result(replacement)
            with self.subTest(position=position), patch.object(provider.subprocess, "run", side_effect=outputs):
                self.assertEqual(provider.read_contacts_snapshot("/fake/adb", "serial")["status"], "error")
        outputs = inventory_outputs(synthetic_snapshot())
        changed = synthetic_snapshot()
        changed["data"][1]["data1"] = "2025550199"
        outputs[16] = result(plain(changed["data"], provider.DATA_SCHEMA))
        with patch.object(provider.subprocess, "run", side_effect=outputs):
            self.assertEqual(provider.read_contacts_snapshot("/fake/adb", "serial")["status"], "error")

    def test_literal_null_missing_row_or_wrong_identity_cannot_prove_sql_null(self):
        for replacement in ("No result found.", "Row: 0 _id=999", "Row: 0 _id=20\nRow: 1 _id=21"):
            outputs = inventory_outputs(synthetic_snapshot())
            outputs[5] = result(replacement)
            with self.subTest(replacement=replacement), patch.object(provider.subprocess, "run", side_effect=outputs):
                snapshot = provider.read_contacts_snapshot("/fake/adb", "serial")
            self.assertEqual(snapshot["status"], "error")
            self.assertIn("Literal NULL", snapshot["reason"])
            self.assertNotIn("raw_contacts", snapshot)

    def test_oversized_inventory_fails_before_full_projection(self):
        excessive = "\n".join(f"Row: {i} _id={i+1}" for i in range(1001))
        with patch.object(provider.subprocess, "run", return_value=result(excessive)) as execute:
            self.assertEqual(provider.read_contacts_snapshot("/fake/adb", "serial")["status"], "error")
        self.assertEqual(execute.call_count, 1)

    def test_duplicate_ids_and_reordered_ids_are_not_complete_evidence(self):
        for ids in ((30, 30, 32), (32, 31, 30)):
            fixture = synthetic_snapshot()
            for row, identity in zip(fixture["data"], ids):
                row["_id"] = identity
            with self.subTest(ids=ids), patch.object(provider.subprocess, "run", side_effect=inventory_outputs(fixture)):
                self.assertEqual(provider.read_contacts_snapshot("/fake/adb", "serial")["status"], "error")

    def test_empty_text_and_whitespace_survive_plain_parser_but_null_needs_proof(self):
        rows, masks = provider.parse_plain_rows("Row: 0 value=\nRow: 1 value=NULL\nRow: 2 value=  ☃ \n", {"value": "scalar"})
        self.assertEqual(rows, [{"value": ""}, {"value": None}, {"value": "  ☃ "}])
        self.assertEqual(masks, [[], ["value"], []])

    def test_malformed_multiline_comma_or_ambiguous_fields_fail_closed(self):
        examples = ["", "No result found.\nError: missing permission", "Row: 1 value=a",
                    "Row: 0 other=a", "Row: 0 value=a, value=b", "Row: 0 value=a,b",
                    "Row: 0 value=a\nb", "Row: 0 value=a\n\n", "Row: 0 value=a\rb"]
        for text in examples:
            with self.subTest(text=text), self.assertRaises(provider.ContactsProviderReadError):
                provider.parse_plain_rows(text, {"value": "scalar"})
        for value in ("01", "1.0", "9223372036854775808"):
            with self.assertRaises(provider.ContactsProviderReadError):
                provider.parse_plain_rows("Row: 0 _id=" + value, {"_id": "int"})


class ContactsExistingIdentityTests(unittest.TestCase):
    def evaluate(self, current, initial=None, **rule_changes):
        source = rule(preserve=True)
        source.update(rule_changes)
        return evaluate_contacts(source, {"contacts_provider": current,
                                          "initial_contacts_provider": synthetic_snapshot() if initial is None else initial})

    def test_original_contact_edit_passes_and_binds_initial_identity_privately(self):
        initial = synthetic_snapshot()
        binding = bind_contacts_identity(initial, INITIAL_CONTACT)
        self.assertEqual(binding["status"], "true", binding)
        self.assertEqual(binding["binding"], {"contact_id": 10, "raw_contact_id": 20})
        actual = self.evaluate(synthetic_snapshot(FINAL_CONTACT), initial)
        self.assertEqual(actual["status"], "true", actual)
        self.assertEqual(initial, synthetic_snapshot())

    def test_deleted_and_recreated_lookalike_is_false_even_when_all_visible_fields_match(self):
        for change_contact, change_raw in ((True, False), (False, True), (True, True)):
            current = synthetic_snapshot(FINAL_CONTACT)
            if change_contact:
                current["contacts"][0]["_id"] = 11
                current["raw_contacts"][0]["contact_id"] = 11
                for row in current["data"]:
                    row["contact_id"] = 11
            if change_raw:
                current["raw_contacts"][0]["_id"] = 21
                for row in current["data"]:
                    row["raw_contact_id"] = 21
            actual = self.evaluate(current)
            self.assertEqual(actual["status"], "false", actual)
            self.assertEqual(actual["conditions"][-1]["name"], "same_initial_contact_and_raw_identity")

    def test_initial_or_partial_values_do_not_pass_terminal_goal(self):
        for contact in (INITIAL_CONTACT, {**INITIAL_CONTACT, "phone": FINAL_CONTACT["phone"]},
                        {**INITIAL_CONTACT, "email": FINAL_CONTACT["email"]}):
            with self.subTest(contact=contact):
                self.assertEqual(self.evaluate(synthetic_snapshot(contact))["status"], "false")

    def test_same_contact_may_replace_field_rows_without_replacing_aggregate_or_raw(self):
        current = synthetic_snapshot(FINAL_CONTACT)
        for row in current["data"]:
            row["_id"] += 100
        self.assertEqual(self.evaluate(current)["status"], "true")

    def test_duplicate_phone_email_unknown_mime_or_blob_content_is_false(self):
        for kind in ("phone", "email", "unknown", "blob"):
            current = synthetic_snapshot(FINAL_CONTACT)
            if kind == "blob":
                current["data"][0]["data15_is_null"] = 0
            else:
                extra = deepcopy(current["data"][1 if kind == "phone" else 2])
                extra["_id"] = 33
                if kind == "unknown":
                    extra["mimetype"] = "vnd.android.cursor.item/note"
                    extra["data1"] = "unexpected data"
                current["data"].append(extra)
                current["data_count"] += 1
            with self.subTest(kind=kind):
                self.assertEqual(self.evaluate(current)["status"], "false")

    def test_hidden_extra_contact_or_merged_raw_contact_is_false(self):
        for merged in (False, True):
            current = synthetic_snapshot(FINAL_CONTACT)
            raw = {**current["raw_contacts"][0], "_id": 21}
            if not merged:
                current["contacts"].append({**current["contacts"][0], "_id": 11, "display_name": "Another Person"})
                current["contact_count"] += 1
                raw["contact_id"] = 11
            current["raw_contacts"].append(raw)
            current["raw_contact_count"] += 1
            with self.subTest(merged=merged):
                self.assertEqual(self.evaluate(current)["status"], "false")

    def test_phone_and_email_types_are_bound_to_their_own_row(self):
        current = synthetic_snapshot(FINAL_CONTACT)
        current["data"][1]["data2"], current["data"][2]["data2"] = "1", "2"
        self.assertEqual(self.evaluate(current)["status"], "false")
        for phone_type, email_type in ((2, 1), ("2", "1")):
            current = synthetic_snapshot(FINAL_CONTACT)
            current["data"][1]["data2"] = phone_type
            current["data"][2]["data2"] = email_type
            self.assertEqual(self.evaluate(current)["status"], "true")

    def test_phone_display_format_is_allowed_but_extensions_wrong_country_and_labels_are_not(self):
        for value, expected in (("(202) 555-0158", "true"), ("2025550158 ext 1", "false"),
                                ("+442025550158", "false"), ("202CALL5550158", "false")):
            current = synthetic_snapshot(FINAL_CONTACT)
            current["data"][1]["data1"] = value
            with self.subTest(value=value):
                self.assertEqual(self.evaluate(current)["status"], expected)

    def test_changed_name_account_star_or_unexpected_fields_is_false(self):
        changes = [lambda s: s["contacts"][0].update(display_name="Alex ResumeBench"),
                   lambda s: s["data"][0].update(data2="Someone else"),
                   lambda s: s["data"][0].update(data5="Extra middle name"),
                   lambda s: s["data"][1].update(data3="Custom label"),
                   lambda s: s["data"][1].update(data4="+442025550158"),
                   lambda s: s["raw_contacts"][0].update(account_name="someone@example.com", account_type="google"),
                   lambda s: s["contacts"][0].update(starred=1)]
        for change in changes:
            current = synthetic_snapshot(FINAL_CONTACT)
            change(current)
            self.assertEqual(self.evaluate(current)["status"], "false")

    def test_deleted_raw_tombstone_is_not_counted_as_live_but_is_outside_fixture_scope(self):
        current = synthetic_snapshot(FINAL_CONTACT)
        current["raw_contacts"].append({"_id": 21, "contact_id": None, "account_name": None,
                                         "account_type": None, "deleted": 1})
        current["raw_contact_count"] += 1
        verdict = self.evaluate(current)
        self.assertEqual(verdict["status"], "false")
        self.assertEqual(next(row for row in verdict["conditions"] if row["name"] == "live_raw_contact_count")["matches"], 1)

    def test_missing_or_failed_initial_binding_is_error_not_rebound_to_final_identity(self):
        for initial in ({}, {"status": "error"}, synthetic_snapshot(FINAL_CONTACT)):
            actual = self.evaluate(synthetic_snapshot(FINAL_CONTACT), initial)
            self.assertEqual(actual["status"], "error", actual)
            self.assertEqual(actual["reason"], "initial_contact_binding_unavailable")

    def test_missing_rows_counts_types_authority_and_orphan_data_are_errors(self):
        mutations = [lambda s: s.pop("data"), lambda s: s.update(contact_count=2),
                     lambda s: s.update(source_authority="content://elsewhere"),
                     lambda s: s["data"][0].update(raw_contact_id=999),
                     lambda s: s["data"][0].update(contact_id=999),
                     lambda s: s["contacts"][0].update(starred=True),
                     lambda s: s["data"][0].update(data1=1.0),
                     lambda s: s["raw_contacts"][0].update(contact_id=999),
                     lambda s: s["data"][1].update(_id=30)]
        for mutate in mutations:
            current = synthetic_snapshot(FINAL_CONTACT)
            mutate(current)
            self.assertEqual(self.evaluate(current)["status"], "error")

    def test_empty_complete_inventory_is_false_not_unknown(self):
        current = synthetic_snapshot(FINAL_CONTACT)
        for table, count in provider.COUNTS.items():
            current[table], current[count] = [], 0
        self.assertEqual(self.evaluate(current)["status"], "false")

    def test_rule_contract_rejects_unknown_fields_unsupported_accounts_and_unbound_identity(self):
        changes = [lambda r: r.update(query="select arbitrary"), lambda r: r.update(expectation="empty"),
                   lambda r: r.update(preserve_initial_identity=True), lambda r: r.update(initial_contact=INITIAL_CONTACT),
                   lambda r: r["contact"].update(phone_type=1), lambda r: r["contact"].update(email_type=True),
                   lambda r: r["account"].update(account_name="somebody"), lambda r: r["contact"].update(phone="++1"),
                   lambda r: r.update(ui_check=""), lambda r: r.update(preserve_initial_identity=1)]
        for change in changes:
            source = rule()
            change(source)
            with self.assertRaises(ContactsCheckConfigError):
                validate_contacts_rule(source)
        source = rule(preserve=True)
        source["initial_contact"]["family_name"] = "Other Person"
        with self.assertRaises(ContactsCheckConfigError):
            validate_contacts_rule(source)


if __name__ == "__main__":
    unittest.main()

"""Calendar provider parsing/cleanup contracts without any device or model."""

from tests.paths import PROJECT_ROOT
from copy import deepcopy
import importlib.util
from pathlib import Path
import shlex
import sys
import types
import unittest
from unittest.mock import Mock, patch

ROOT = PROJECT_ROOT
SPEC = importlib.util.spec_from_file_location("calendar_fixture", ROOT / "scripts/calendar/calendar_fixture.py")
fixture = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = fixture
SPEC.loader.exec_module(fixture)


def owned_inventory(*, event=True):
    expected = fixture.ExpectedEvent.from_local()
    calendar = {"_id": 41, **fixture.CALENDAR_IDENTITY}
    row = {"_id": 97, "calendar_id": 41, "title": fixture.TITLE, "description": fixture.DESCRIPTION,
           "dtstart": expected.start_ms, "dtend": expected.end_ms, "eventTimezone": expected.timezone,
           "eventEndTimezone": expected.timezone, "allDay": 0, "rrule": None, "rdate": None,
           "exrule": None, "exdate": None, "duration": None, "original_id": None, "deleted": 0}
    return {"calendars": [calendar], "events": [row] if event else [], "calendar_count": 1,
            "event_count": 1 if event else 0}


def encode_rows(rows, schema):
    result = []
    for index, row in enumerate(rows):
        parts = []
        for name, kind in schema.items():
            value = row[name]
            encoded = "N" if value is None else "I" + str(value) if kind == "int" else "S" + value.encode().hex().upper()
            parts.append(f"rb_{name}={encoded}")
        result.append(f"Row:{index} " + ", ".join(parts))
    return "\n".join(result) if result else "No result found."


class CalendarFixtureTests(unittest.TestCase):
    def setUp(self):
        self.expected = fixture.ExpectedEvent.from_local()

    def test_nullable_text_roundtrip_preserves_delimiters_newlines_literal_null_and_empty(self):
        schema = {"value": "text", "number": "int"}
        rows = [{"value": value, "number": number} for value, number in
                [(None, None), ("", 0), ("NULL", -1), ("a, rb_number=I2\nRow:1 counterfeit", 7), ("议程 📅", 42)]]
        self.assertEqual(fixture.parse_encoded_rows(encode_rows(rows, schema), schema), rows)
        projection = fixture.encoded_projection(schema)
        self.assertIn("hex(CAST(value AS BLOB))", projection)
        self.assertIn("typeof(number)='integer'", projection)

    def test_ambiguous_malformed_incomplete_or_wrongly_typed_output_is_refused(self):
        schema = {"name": "text", "number": "int"}
        malformed = ["", "Row:0 rb_name=NULL, rb_number=I1", "Row:0 rb_name=X, rb_number=I1",
                     "Row:0 rb_name=SFF, rb_number=I1", "Row:0 rb_name=S1, rb_number=I1",
                     "Row:0 rb_name=S, rb_number=I01", "Row:0 rb_name=S, rb_number=I-0",
                     "Row:0 rb_name=S, rb_number=I9223372036854775808", "Row:0 rb_name=S",
                     "Row:0 rb_number=I1, rb_name=S", "Row:1 rb_name=S, rb_number=I1",
                     "Row:0 rb_name=S, rb_number=I1\nRow:0 rb_name=S, rb_number=I2",
                     "Row:0 rb_name=S, rb_number=I1\nRow:2 rb_name=S, rb_number=I2",
                     "No result found.\nRow:0 rb_name=S, rb_number=I1"]
        for output in malformed:
            with self.subTest(output=output), self.assertRaises(fixture.FixtureError):
                fixture.parse_encoded_rows(output, schema)

    def test_provider_errors_are_rejected_even_with_zero_exit_status(self):
        for code, stdout, stderr in [(1, "", ""), (0, "java.lang.SecurityException: denied", ""),
                                     (0, "Error while accessing provider", ""), (0, "No result found.", "warning")]:
            with self.subTest(code=code, stdout=stdout, stderr=stderr):
                provider = fixture.CalendarFixture(adb="/fake/adb")
                result = types.SimpleNamespace(returncode=code, stdout=stdout, stderr=stderr)
                with patch.object(fixture.subprocess, "run", return_value=result), self.assertRaises(fixture.FixtureError):
                    provider.shell(["content", "query", "--uri", fixture.AUTHORITY + "/events"])
                self.assertEqual(len(provider.report["operations"]), 1)

    def test_remote_tokens_are_shell_quoted_once_without_local_shell_execution(self):
        arguments = ["content", "query", "--uri", fixture.AUTHORITY + "/events?x=1&y=2",
                     "--projection", fixture.encoded_projection({"description": "text"}),
                     "--where", "description='literal $(do_not_execute) `text`'"]
        result = types.SimpleNamespace(returncode=0, stdout="No result found.", stderr="")
        with patch.object(fixture.subprocess, "run", return_value=result) as process:
            fixture.CalendarFixture("emulator-5554", "/fake/adb").shell(arguments)
        command = process.call_args.args[0]
        self.assertEqual(command[:4], ["/fake/adb", "-s", "emulator-5554", "shell"])
        self.assertEqual(shlex.split(command[4]), arguments)
        self.assertNotIn("shell", process.call_args.kwargs)

    def test_missing_rows_or_changed_counts_never_form_a_verified_inventory(self):
        provider = fixture.CalendarFixture(adb="/fake/adb")
        provider.shell = Mock(side_effect=["Row:0 rb_count=1", "No result found.", "Row:0 rb_count=1"])
        with self.assertRaisesRegex(fixture.FixtureError, "counts changed or rows are missing"):
            provider._query("events", fixture.EVENT_SCHEMA)
        self.assertTrue(all("--where" not in call.args[0] for call in provider.shell.call_args_list))

    def test_cleanup_requires_authorization_before_provider_access(self):
        provider = fixture.CalendarFixture(adb="/fake/adb")
        provider.inventory = Mock()
        with self.assertRaisesRegex(fixture.FixtureError, "Explicit"):
            provider.remove_test_event(self.expected)
        provider.inventory.assert_not_called()

    def test_unknown_identity_duplicates_recurrence_dates_types_or_counts_block_deletion(self):
        mutations = [
            lambda inv: inv["calendars"][0].update(account_name="private.account"),
            lambda inv: inv["calendars"][0].update(visible=False),
            lambda inv: inv["calendars"][0].update(calendar_access_level=500),
            lambda inv: inv["events"][0].update(calendar_id=999),
            lambda inv: inv["events"][0].update(description="Private note"),
            lambda inv: inv["events"][0].update(title="Another event"),
            lambda inv: inv["events"][0].update(dtstart=self.expected.start_ms + 86_400_000),
            lambda inv: inv["events"][0].update(dtstart=float(self.expected.start_ms)),
            lambda inv: inv["events"][0].update(allDay=True),
            lambda inv: inv["events"][0].update(rrule="FREQ=WEEKLY;BYDAY=MO,TU"),
            lambda inv: inv["events"][0].update(rrule="NULL"),
            lambda inv: inv["events"][0].update(original_id=5),
            lambda inv: inv["events"][0].pop("dtend"),
            lambda inv: inv.update(event_count=2),
            lambda inv: (inv["events"].append(deepcopy(inv["events"][0])), inv.update(event_count=2)),
        ]
        for mutate in mutations:
            inventory = owned_inventory()
            mutate(inventory)
            with self.subTest(inventory=inventory):
                provider = fixture.CalendarFixture(adb="/fake/adb")
                provider.inventory, provider.shell = Mock(return_value=inventory), Mock()
                with self.assertRaises(fixture.FixtureError):
                    provider.remove_test_event(self.expected, authorized=True)
                provider.shell.assert_not_called()

    def test_null_empty_and_known_description_allowed_but_literal_null_is_not(self):
        for text in (None, "", fixture.DESCRIPTION):
            inventory = owned_inventory()
            inventory["events"][0]["description"] = text
            self.assertEqual(fixture.assert_owned_fixture(inventory, self.expected)[1]["description"], text)
        inventory["events"][0]["description"] = "NULL"
        with self.assertRaises(fixture.FixtureError):
            fixture.assert_owned_fixture(inventory, self.expected)

    def test_requery_change_blocks_delete_even_when_both_snapshots_individually_match(self):
        before, changed = owned_inventory(), owned_inventory()
        changed["events"][0]["description"] = ""
        provider = fixture.CalendarFixture(adb="/fake/adb")
        provider.inventory, provider.shell = Mock(side_effect=[before, changed]), Mock()
        with self.assertRaisesRegex(fixture.FixtureError, "changed before deletion"):
            provider.remove_test_event(self.expected, authorized=True)
        provider.shell.assert_not_called()

    def test_cleanup_discovers_nondefault_ids_and_preserves_container_with_exact_predicate(self):
        before, after = owned_inventory(), owned_inventory(event=False)
        provider = fixture.CalendarFixture(adb="/fake/adb")
        provider.inventory = Mock(side_effect=[before, deepcopy(before), after])
        provider.shell = Mock(return_value="Deleted 1 rows.\n")
        self.assertEqual(provider.remove_test_event(self.expected, authorized=True), after)
        arguments = provider.shell.call_args.args[0]
        self.assertEqual(arguments[:2], ["content", "delete"])
        self.assertIn("/events?", arguments[3])
        self.assertIn("_id=97", arguments[5])
        self.assertIn("calendar_id=41", arguments[5])
        self.assertIn("rrule IS NULL", arguments[5])
        self.assertIn("dtstart=" + str(self.expected.start_ms), arguments[5])
        self.assertEqual(provider.report["initial_inventory"]["event_count"], 1)
        self.assertEqual(provider.report["final_inventory"]["calendar_count"], 1)
        provider.shell.assert_called_once()

    def test_zero_deletion_never_retries_or_reports_success(self):
        provider = fixture.CalendarFixture(adb="/fake/adb")
        before = owned_inventory()
        provider.inventory = Mock(side_effect=[before, deepcopy(before)])
        provider.shell = Mock(return_value="Deleted 0 rows.")
        with self.assertRaisesRegex(fixture.FixtureError, "exactly one"):
            provider.remove_test_event(self.expected, authorized=True)
        provider.shell.assert_called_once()

    def test_seed_refuses_existing_calendar_and_only_creates_container_on_empty_provider(self):
        provider = fixture.CalendarFixture(adb="/fake/adb")
        provider.inventory, provider.shell = Mock(return_value=owned_inventory(event=False)), Mock()
        with self.assertRaisesRegex(fixture.FixtureError, "not empty"):
            provider.seed_local_calendar(self.expected, authorized=True)
        provider.shell.assert_not_called()
        empty = {"calendars": [], "events": [], "calendar_count": 0, "event_count": 0}
        provider.inventory = Mock(side_effect=[empty, deepcopy(empty), owned_inventory(event=False)])
        provider.shell = Mock(side_effect=["Asia/Shanghai\n", ""])
        provider.seed_local_calendar(self.expected, authorized=True)
        insertion = provider.shell.call_args.args[0]
        self.assertEqual(insertion[:2], ["content", "insert"])
        self.assertIn("/calendars?", insertion[3])
        self.assertTrue(all("delete" not in call.args[0] for call in provider.shell.call_args_list))
        self.assertEqual(provider.report["seed"], {"status": "created", "calendar_id": 41})


if __name__ == "__main__":
    unittest.main()

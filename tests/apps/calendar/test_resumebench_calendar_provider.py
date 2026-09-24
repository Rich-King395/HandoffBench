"""Read-only evaluator reader: replay recorded provider output without ADB."""

from tests.paths import PROJECT_ROOT
from copy import deepcopy
import json
from pathlib import Path
import shlex
import subprocess
import types
import unittest
from unittest.mock import patch

from resumebench.evaluation.apps import calendar_provider as provider

ROOT = PROJECT_ROOT
RECORDING = ROOT / "tests/fixtures/calendar_2003/provider_recording.json"


class CalendarProviderTests(unittest.TestCase):
    def setUp(self):
        self.recording = json.loads(RECORDING.read_text())
        self.operations = self.recording["operations"]

    def response(self, operation):
        return types.SimpleNamespace(returncode=operation["returncode"],
                                     stdout=operation["stdout"], stderr=operation["stderr"])

    def test_recorded_device_projection_is_preserved_and_only_full_queries_execute(self):
        with patch.object(provider.subprocess, "run", side_effect=[self.response(op) for op in self.operations]) as execute:
            snapshot = provider.read_calendar_snapshot("/fake/adb", "emulator-5554")
        self.assertEqual(snapshot["status"], "ok", snapshot)
        self.assertEqual(snapshot["source_authority"], "content://com.android.calendar")
        for key in ("calendars", "events", "calendar_count", "event_count"):
            self.assertEqual(snapshot[key], self.recording["inventory"][key])
        self.assertEqual(execute.call_count, 6)
        self.assertEqual(len(snapshot["operations"]), 6)
        for call, recorded in zip(execute.call_args_list, self.operations):
            command = call.args[0]
            self.assertEqual(command[:4], ["/fake/adb", "-s", "emulator-5554", "shell"])
            remote = shlex.split(command[4])
            self.assertEqual(remote, recorded["arguments"])
            self.assertEqual(remote[:2], ["content", "query"])
            self.assertNotIn("--where", remote)
            self.assertNotIn("shell", call.kwargs)
            self.assertLessEqual(call.kwargs["timeout"], 30)

    def test_reader_rejects_nonquery_filtered_arbitrary_or_system_commands_before_subprocess(self):
        commands = [["content", "delete", "--uri", provider.AUTHORITY + "/events"],
                    ["content", "insert", "--uri", provider.AUTHORITY + "/calendars"],
                    ["getprop", "persist.sys.timezone"], ["sh", "-c", "echo unsafe"],
                    ["content", "query", "--uri", provider.AUTHORITY + "/events", "--projection", "title"],
                    ["content", "query", "--uri", "content://other/provider", "--projection", "count(*) AS rb_count"]]
        reader = provider.CalendarProviderReader("emulator-5554", "/fake/adb")
        with patch.object(provider.subprocess, "run") as execute:
            for command in commands:
                with self.subTest(command=command), self.assertRaises(provider.ProviderReadError):
                    reader.shell(command)
            execute.assert_not_called()

    def test_provider_exception_is_structured_error_without_partial_valid_data(self):
        failure = types.SimpleNamespace(returncode=0, stdout="java.lang.SecurityException: permission denied", stderr="")
        with patch.object(provider.subprocess, "run", return_value=failure) as execute:
            result = provider.read_calendar_snapshot("/fake/adb", "emulator-5554")
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["error_type"], "ProviderReadError")
        self.assertIn("operation failed", result["reason"])
        self.assertNotIn("events", result)
        self.assertEqual(len(result["operations"]), 1)
        execute.assert_called_once()

    def test_truncated_encoded_row_is_structured_error_and_never_scores_as_empty(self):
        operations = deepcopy(self.operations)
        operations[1]["stdout"] = operations[1]["stdout"].split(", ", 1)[0]
        with patch.object(provider.subprocess, "run", side_effect=[self.response(op) for op in operations]):
            result = provider.read_calendar_snapshot("/fake/adb", "emulator-5554")
        self.assertEqual(result["status"], "error")
        self.assertIn("missing", result["reason"])
        self.assertNotIn("events", result)
        self.assertNotIn("event_count", result)

    def test_subprocess_timeout_is_structured_and_query_audit_is_retained(self):
        with patch.object(provider.subprocess, "run", side_effect=subprocess.TimeoutExpired("adb", 1)):
            result = provider.read_calendar_snapshot("/fake/adb", "emulator-5554")
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["operations"][0]["error_type"], "TimeoutExpired")

    def test_invalid_or_expired_deadline_never_contacts_device(self):
        with patch.object(provider.time, "monotonic", return_value=1000), patch.object(provider.subprocess, "run") as execute:
            for deadline in (999, 0, float("nan"), float("inf"), True):
                with self.subTest(deadline=deadline):
                    result = provider.read_calendar_snapshot("/fake/adb", "emulator-5554", deadline=deadline)
                    self.assertEqual(result["status"], "error")
            execute.assert_not_called()

    def test_supplied_total_deadline_limits_each_query_timeout(self):
        with patch.object(provider.time, "monotonic", return_value=1000), patch.object(
                provider.subprocess, "run", side_effect=[self.response(op) for op in self.operations]) as execute:
            result = provider.read_calendar_snapshot("/fake/adb", "emulator-5554", deadline=1002)
        self.assertEqual(result["status"], "ok")
        self.assertTrue(all(call.kwargs["timeout"] == 2 for call in execute.call_args_list))


if __name__ == "__main__":
    unittest.main()

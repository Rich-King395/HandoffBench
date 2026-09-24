"""Supplemental Calendar inventory and explicitly authorized fixture cleanup.

This tool never acts as the GUI Agent, runs a takeover, or supplies a task score.
Default operation is read-only. Text is queried as tagged UTF-8 hex so commas,
newlines, empty strings and literal 'NULL' cannot be confused with SQL NULL.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import time
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from resumebench.evaluation.apps.calendar_provider import (
    AUTHORITY, CALENDAR_SCHEMA, EVENT_SCHEMA, CalendarProviderReader,
    ProviderReadError as FixtureError, encoded_projection, parse_encoded_rows,
)

ACCOUNT = "resumebench.local"
TITLE = "ResumeBench project review"
DESCRIPTION = "Bring the draft agenda."
CALENDAR_IDENTITY = {
    "account_name": ACCOUNT, "account_type": "LOCAL", "name": ACCOUNT,
    "calendar_displayName": "ResumeBench", "calendar_access_level": 700,
    "calendar_timezone": "Asia/Shanghai", "ownerAccount": ACCOUNT,
    "visible": 1, "sync_events": 1,
}
@dataclass(frozen=True)
class ExpectedEvent:
    start_ms: int
    end_ms: int
    timezone: str = "Asia/Shanghai"

    def __post_init__(self):
        if type(self.start_ms) is not int or type(self.end_ms) is not int or self.end_ms <= self.start_ms:
            raise ValueError("Expected event requires explicit ordered integer timestamps")
        if self.timezone != CALENDAR_IDENTITY["calendar_timezone"]:
            raise ValueError("Expected event timezone is outside the calibrated local fixture")

    @classmethod
    def from_local(cls, date="2026-09-21", start="10:00", end="10:30"):
        zone = ZoneInfo("Asia/Shanghai")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date) or any(
                not re.fullmatch(r"\d{2}:\d{2}", value) for value in (start, end)):
            raise ValueError("Expected date/time must use YYYY-MM-DD and HH:MM")
        begin = datetime.fromisoformat(date + "T" + start).replace(tzinfo=zone)
        finish = datetime.fromisoformat(date + "T" + end).replace(tzinfo=zone)
        return cls(int(begin.timestamp() * 1000), int(finish.timestamp() * 1000))

    def evidence(self):
        zone = ZoneInfo(self.timezone)
        return {"start_ms": self.start_ms, "end_ms": self.end_ms, "timezone": self.timezone,
                "start_local": datetime.fromtimestamp(self.start_ms / 1000, zone).isoformat(),
                "end_local": datetime.fromtimestamp(self.end_ms / 1000, zone).isoformat(),
                "recurrence": None, "allowed_descriptions": [None, "", DESCRIPTION]}


def assert_owned_fixture(inventory, expected, *, allow_empty_calendar=False):
    """Fail closed on all unknown calendars, events, duplicates and timestamps."""
    if not isinstance(expected, ExpectedEvent):
        raise TypeError("ExpectedEvent with explicit timestamp/date evidence is required")
    calendars, events = inventory.get("calendars"), inventory.get("events")
    if not isinstance(calendars, list) or not isinstance(events, list):
        raise FixtureError("Complete calendars and events inventories are required")
    for name, records, schema in (("calendar", calendars, CALENDAR_SCHEMA), ("event", events, EVENT_SCHEMA)):
        count = inventory.get(name + "_count")
        if type(count) is not int or count != len(records):
            raise FixtureError("Verified inventory counts are missing or disagree with returned rows")
        for record in records:
            if not isinstance(record, dict) or set(record) != set(schema):
                raise FixtureError("Inventory record schema is incomplete")
            if any(value is not None and type(value) is not (int if schema[key] == "int" else str)
                   for key, value in record.items()):
                raise FixtureError("Inventory record contains unexpected scalar types")
    if not calendars and not events and allow_empty_calendar:
        return None, None
    if len(calendars) != 1:
        raise FixtureError("Expected exactly one known local calendar; refusing mutation")
    calendar = calendars[0]
    if set(calendar) != set(CALENDAR_SCHEMA) or type(calendar.get("_id")) is not int or calendar["_id"] <= 0:
        raise FixtureError("Owned calendar ID/schema evidence is incomplete")
    if any(calendar.get(key) != value for key, value in CALENDAR_IDENTITY.items()):
        raise FixtureError("Calendar identity, owner, access, visibility or sync settings differ from the fixture")
    if len(events) > 1:
        raise FixtureError("Multiple or duplicate events exist; refusing deletion")
    if not events:
        return calendar, None
    event = events[0]
    if set(event) != set(EVENT_SCHEMA) or type(event.get("_id")) is not int or event["_id"] <= 0:
        raise FixtureError("Event ID/schema evidence is incomplete")
    exact = {"calendar_id": calendar["_id"], "title": TITLE,
             "dtstart": expected.start_ms, "dtend": expected.end_ms, "eventTimezone": expected.timezone,
             "allDay": 0, "rrule": None, "rdate": None, "exrule": None, "exdate": None,
             "duration": None, "original_id": None, "deleted": 0}
    if any(event.get(key) != value for key, value in exact.items()):
        raise FixtureError("Event ownership, date/time, all-day or recurrence evidence differs from the fixture")
    if event["description"] not in (None, "", DESCRIPTION):
        raise FixtureError("Event contains an unknown description")
    if event["eventEndTimezone"] not in (None, expected.timezone):
        raise FixtureError("Event end timezone differs from the calibrated fixture")
    return calendar, event


def _sql_literal(value):
    if type(value) is int:
        return str(value)
    if isinstance(value, str):
        return "'" + value.replace("'", "''") + "'"
    raise ValueError("Unexpected SQL comparison value")


def exact_event_where(event):
    if set(event) != set(EVENT_SCHEMA):
        raise FixtureError("Full event evidence is required for an exact deletion predicate")
    return " AND ".join(name + " IS NULL" if event[name] is None else
                         name + "=" + _sql_literal(event[name]) for name in EVENT_SCHEMA)


class CalendarFixture(CalendarProviderReader):
    """Provider access for external fixture setup/audit only; no GUI imports."""

    def __init__(self, device="emulator-5554", adb=None, *, report=None, deadline=None):
        super().__init__(device, adb or ROOT / ".runtime/android-sdk/platform-tools/adb",
                         report=report, deadline=time.monotonic() + 180 if deadline is None else deadline)

    def shell(self, arguments):
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise FixtureError("Fixture operation deadline expired")
        record = {"arguments": list(arguments), "started_at": datetime.now(timezone.utc).isoformat()}
        self.report["operations"].append(record)
        try:
            result = subprocess.run([self.adb, "-s", self.device, "shell", shlex.join(arguments)],
                                    capture_output=True, text=True, timeout=min(30, remaining), check=False)
        except (OSError, subprocess.SubprocessError) as exc:
            record["error_type"] = type(exc).__name__
            raise FixtureError("ADB fixture operation failed; inspect recorded operation") from exc
        record.update(returncode=result.returncode, stdout=result.stdout, stderr=result.stderr,
                      finished_at=datetime.now(timezone.utc).isoformat())
        if result.returncode or result.stderr.strip() or re.search(
                r"(?:Exception|Error while accessing provider|Permission Denial|Unknown URI|Error:|Failure)", result.stdout):
            raise FixtureError("Calendar provider operation failed; output must not be parsed as records")
        if time.monotonic() > self.deadline:
            raise FixtureError("Fixture operation exceeded its deadline")
        return result.stdout

    def remove_test_event(self, expected, *, authorized=False):
        if authorized is not True:
            raise FixtureError("Explicit --remove-test-event authorization is required")
        before = self.inventory()
        self.report["initial_inventory"] = before
        calendar, event = assert_owned_fixture(before, expected)
        self.report["expected_event"] = expected.evidence()
        if event is None:
            self.report["cleanup"] = {"status": "already_empty", "calendar_id": calendar["_id"]}
            return before
        verification = self.inventory()
        self.report["predelete_inventory"] = verification
        assert_owned_fixture(verification, expected)
        if any(before[key] != verification[key] for key in ("calendars", "events")):
            raise FixtureError("Fixture changed before deletion; refusing mutation")
        uri = (AUTHORITY + '/events?caller_is_syncadapter=true&account_name='
               + ACCOUNT + "&account_type=LOCAL")
        output = self.shell(["content", "delete", "--uri", uri, "--where", exact_event_where(event)]).strip()
        if output and not re.fullmatch(r"Deleted 1 rows?\.?", output):
            raise FixtureError("Provider did not confirm deletion of exactly one event; never retry automatically")
        after = self.inventory()
        self.report["final_inventory"] = after
        remaining_calendar, remaining_event = assert_owned_fixture(after, expected)
        if remaining_event is not None or remaining_calendar != calendar:
            raise FixtureError("Cleanup did not preserve the calendar and remove exactly the test event")
        self.report["cleanup"] = {"status": "removed", "event_id": event["_id"], "calendar_id": calendar["_id"]}
        return after

    def seed_local_calendar(self, expected, *, authorized=False):
        if authorized is not True:
            raise FixtureError("Explicit --seed-local-calendar authorization is required")
        before = self.inventory()
        self.report["initial_inventory"] = before
        calendar, event = assert_owned_fixture(before, expected, allow_empty_calendar=True)
        if calendar is not None:
            raise FixtureError("Calendar provider is not empty; seed creation is permitted only on an empty fixture")
        if self.shell(["getprop", "persist.sys.timezone"]).strip() != expected.timezone:
            raise FixtureError("Device timezone differs from the local Calendar fixture")
        verification = self.inventory()
        if verification["calendars"] or verification["events"]:
            raise FixtureError("Provider changed before seed creation")
        uri = AUTHORITY + "/calendars?caller_is_syncadapter=true&account_name=" + ACCOUNT + "&account_type=LOCAL"
        arguments = ["content", "insert", "--uri", uri]
        bindings = {**CALENDAR_IDENTITY, "calendar_color": -16738680, "allowedReminders": "0,1",
                    "allowedAvailability": "0,1", "allowedAttendeeTypes": "0,1,2", "maxReminders": 5}
        for name, value in bindings.items():
            arguments.extend(["--bind", name + (":i:" if type(value) is int else ":s:") + str(value)])
        output = self.shell(arguments).strip()
        # API 31's `content insert` emits no success text on this device. The
        # before/after full inventories provide the insertion and identity proof.
        if output and not re.fullmatch(r"Inserted row content://com\.android\.calendar/calendars/[1-9]\d*", output):
            raise FixtureError("Provider did not confirm one calendar insertion; never retry automatically")
        after = self.inventory()
        self.report["final_inventory"] = after
        calendar, event = assert_owned_fixture(after, expected)
        if event is not None:
            raise FixtureError("Unexpected event appeared during calendar setup")
        self.report["seed"] = {"status": "created", "calendar_id": calendar["_id"]}
        return after


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mutation = parser.add_mutually_exclusive_group()
    mutation.add_argument("--remove-test-event", action="store_true")
    mutation.add_argument("--seed-local-calendar", action="store_true")
    parser.add_argument("--expected-date", default="2026-09-21")
    parser.add_argument("--expected-start", default="10:00")
    parser.add_argument("--expected-end", default="10:30")
    parser.add_argument("--device", default="emulator-5554")
    parser.add_argument("--adb", default=str(ROOT / ".runtime/android-sdk/platform-tools/adb"))
    parser.add_argument("--output-dir", type=Path, default=ROOT / "artifacts/calendar-2003-fixture")
    args = parser.parse_args(argv)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="provider-", dir=args.output_dir.resolve()))
    report = {"scope": "supplemental_calendar_fixture_not_agent_evaluation", "model_calls": 0,
              "remove_test_event_authorized": args.remove_test_event,
              "seed_local_calendar_authorized": args.seed_local_calendar, "passed": False}
    try:
        expected = ExpectedEvent.from_local(args.expected_date, args.expected_start, args.expected_end)
        provider = CalendarFixture(args.device, args.adb, report=report)
        report["expected_event"] = expected.evidence()
        if args.remove_test_event:
            provider.remove_test_event(expected, authorized=True)
        elif args.seed_local_calendar:
            provider.seed_local_calendar(expected, authorized=True)
        else:
            report["inventory"] = provider.inventory()
        report["passed"] = True
    except Exception as exc:
        report["error"] = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        (directory / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"directory": str(directory), "passed": report["passed"], "error": report.get("error")}))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

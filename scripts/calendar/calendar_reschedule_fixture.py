"""Owned task-2006 Calendar fixtures; external setup, never evaluator mutation.

The shared reader supplies complete typed inventories. This module deliberately
does not broaden task 2003's ownership rules. Unknown rows stop preparation.
"""
from __future__ import annotations

from copy import deepcopy
import re

from scripts.calendar.calendar_fixture import (
    ACCOUNT, AUTHORITY, CALENDAR_IDENTITY, CALENDAR_SCHEMA, EVENT_SCHEMA,
    CalendarFixture, ExpectedEvent, FixtureError, exact_event_where,
)

TASK_ID = 2006
TITLE = "ResumeBench planning meeting"
DESCRIPTION = "Bring the planning checklist."
ORIGINAL = ExpectedEvent.from_local("2026-09-21", "10:00", "10:30")
TARGET = ExpectedEvent.from_local("2026-09-21", "15:00", "16:00")
# A task-owned partial result may be cleaned, but it is not task success.
# Whether Calendar produces this state automatically is a calibration question.
PARTIAL = ExpectedEvent.from_local("2026-09-21", "15:00", "15:30")
KNOWN_TIMES = {
    "original": (ORIGINAL.start_ms, ORIGINAL.end_ms),
    "partial": (PARTIAL.start_ms, PARTIAL.end_ms),
    "target": (TARGET.start_ms, TARGET.end_ms),
}


def assert_reschedule_fixture(inventory, *, states=("original",), allow_empty_calendar=False):
    """Return the sole owned calendar/event, refusing unproven cleanup scope."""
    if not states or any(state not in KNOWN_TIMES for state in states):
        raise ValueError("Only explicit known task-2006 timestamp states are allowed")
    calendars, events = inventory.get("calendars"), inventory.get("events")
    for name, records, schema in (("calendar", calendars, CALENDAR_SCHEMA),
                                  ("event", events, EVENT_SCHEMA)):
        if not isinstance(records, list) or type(inventory.get(name + "_count")) is not int:
            raise FixtureError("Complete typed provider inventories and counts are required")
        if inventory[name + "_count"] != len(records):
            raise FixtureError("Verified inventory counts disagree with returned rows")
        for record in records:
            if not isinstance(record, dict) or set(record) != set(schema):
                raise FixtureError("Inventory record schema is incomplete")
            if any(value is not None and type(value) is not (int if schema[key] == "int" else str)
                   for key, value in record.items()):
                raise FixtureError("Inventory record contains unexpected scalar types")
    if not calendars and not events and allow_empty_calendar:
        return None, None
    if len(calendars) != 1 or len(events) > 1:
        raise FixtureError("Expected one owned local calendar and at most one task-2006 event")
    calendar = calendars[0]
    if type(calendar["_id"]) is not int or calendar["_id"] <= 0 or any(
            calendar[key] != value for key, value in CALENDAR_IDENTITY.items()):
        raise FixtureError("Calendar identity differs from the dedicated LOCAL fixture")
    if not events:
        return calendar, None
    event = events[0]
    exact = {"calendar_id": calendar["_id"], "title": TITLE, "description": DESCRIPTION,
             "eventTimezone": ORIGINAL.timezone, "allDay": 0, "rrule": None,
             "rdate": None, "exrule": None, "exdate": None, "duration": None,
             "original_id": None, "deleted": 0}
    if type(event["_id"]) is not int or event["_id"] <= 0 or any(
            event[key] != value for key, value in exact.items()):
        raise FixtureError("Event identity, description, ownership or recurrence differs from task 2006")
    if event["eventEndTimezone"] not in (None, ORIGINAL.timezone):
        raise FixtureError("Unknown event end timezone")
    if (event["dtstart"], event["dtend"]) not in {KNOWN_TIMES[state] for state in states}:
        raise FixtureError("Event timestamps are outside explicitly known task-2006 states")
    return calendar, event


def fixture_manifest(inventory):
    """Private preparation provenance; runner must independently bind its initial ID."""
    calendar, event = assert_reschedule_fixture(inventory)
    if event is None:
        raise FixtureError("A persisted original event is required for the fixture manifest")
    return {"schema_version": 1, "task_id": TASK_ID,
            "scope": "private_preparation_provenance_not_agent_input",
            "recipe": "calendar_existing_planning_meeting_v1",
            "calendar_id": calendar["_id"], "event_id": event["_id"],
            "original_event": deepcopy(event), "calendar": deepcopy(calendar),
            "target": {"dtstart": TARGET.start_ms, "dtend": TARGET.end_ms},
            "preserved_event_fields": [key for key in EVENT_SCHEMA if key not in ("dtstart", "dtend", "eventEndTimezone")],
            "cleanup_scope": "one_exact_owned_event_row_only; calendar_container_preserved"}


class CalendarRescheduleFixture(CalendarFixture):
    """Setup-only insertion/deletion with complete before/after evidence."""

    def seed_test_event(self, *, authorized=False):
        if authorized is not True:
            raise FixtureError("Explicit --seed-test-event authorization is required")
        before = self.inventory()
        self.report["seed_initial_inventory"] = before
        calendar, event = assert_reschedule_fixture(before)
        if event is not None:
            raise FixtureError("Only an empty owned calendar may receive the initial task-2006 event")
        if self.shell(["getprop", "persist.sys.timezone"]).strip() != ORIGINAL.timezone:
            raise FixtureError("Device timezone differs from the Calendar fixture")
        verification = self.inventory()
        self.report["seed_preinsert_inventory"] = verification
        assert_reschedule_fixture(verification)
        if any(before[key] != verification[key] for key in ("calendars", "events")):
            raise FixtureError("Calendar inventory changed before insertion")
        arguments = ["content", "insert", "--uri", AUTHORITY + "/events"]
        bindings = {"calendar_id": calendar["_id"], "title": TITLE, "description": DESCRIPTION,
                    "dtstart": ORIGINAL.start_ms, "dtend": ORIGINAL.end_ms,
                    "eventTimezone": ORIGINAL.timezone, "eventEndTimezone": ORIGINAL.timezone,
                    "allDay": 0}
        for name, value in bindings.items():
            kind = "l" if name in ("dtstart", "dtend") else "i" if type(value) is int else "s"
            arguments.extend(["--bind", f"{name}:{kind}:{value}"])
        output = self.shell(arguments).strip()
        if output and not re.fullmatch(r"Inserted row content://com\.android\.calendar/events/[1-9]\d*", output):
            raise FixtureError("Unexpected insertion response; preserve evidence and do not retry")
        after = self.inventory()
        self.report["seed_final_inventory"] = after
        remaining_calendar, inserted = assert_reschedule_fixture(after)
        if inserted is None or remaining_calendar != calendar:
            raise FixtureError("Insertion did not produce exactly one original event in the unchanged calendar")
        if output and int(output.rsplit("/", 1)[1]) != inserted["_id"]:
            raise FixtureError("Insertion response ID differs from the complete resulting inventory")
        self.report["seed_event"] = {"status": "created", "event_id": inserted["_id"],
                                     "calendar_id": calendar["_id"]}
        return after

    def remove_reschedule_event(self, *, authorized=False):
        if authorized is not True:
            raise FixtureError("Explicit --remove-test-event authorization is required")
        before = self.inventory()
        self.report["cleanup_initial_inventory"] = before
        calendar, event = assert_reschedule_fixture(before, states=tuple(KNOWN_TIMES))
        if event is None:
            self.report["cleanup"] = {"status": "already_empty", "calendar_id": calendar["_id"]}
            return before
        verification = self.inventory()
        self.report["cleanup_predelete_inventory"] = verification
        assert_reschedule_fixture(verification, states=tuple(KNOWN_TIMES))
        if any(before[key] != verification[key] for key in ("calendars", "events")):
            raise FixtureError("Calendar inventory changed before deletion")
        uri = AUTHORITY + "/events?caller_is_syncadapter=true&account_name=" + ACCOUNT + "&account_type=LOCAL"
        output = self.shell(["content", "delete", "--uri", uri, "--where", exact_event_where(event)]).strip()
        if output and not re.fullmatch(r"Deleted 1 rows?\.?", output):
            raise FixtureError("Provider did not confirm deletion of exactly one event; never retry automatically")
        after = self.inventory()
        self.report["cleanup_final_inventory"] = after
        remaining_calendar, remaining_event = assert_reschedule_fixture(after)
        if remaining_event is not None or remaining_calendar != calendar:
            raise FixtureError("Cleanup did not preserve the calendar and remove exactly the owned event")
        self.report["cleanup"] = {"status": "removed", "event_id": event["_id"], "calendar_id": calendar["_id"]}
        return after

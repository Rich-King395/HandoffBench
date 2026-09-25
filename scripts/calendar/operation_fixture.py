"""Exact-owned single Calendar instance setup; writes occur only outside evaluation."""

from copy import deepcopy
import re
from scripts.calendar.calendar_fixture import (
    ACCOUNT,
    AUTHORITY,
    TITLE,
    DESCRIPTION,
    CalendarFixture,
    FixtureError,
    assert_owned_fixture,
    exact_event_where,
)


def assert_fixture(inventory, contract, *, allow_empty_calendar=False):
    normalized = deepcopy(inventory)
    for event in normalized.get("events", []):
        if event.get("title") != contract["title"]:
            raise FixtureError("Event title is not the declared instance identity")
        allowed_descriptions = (
            (contract["note"],)
            if contract["source_task_id"] == 2006
            else (None, "", contract["note"])
        )
        if event.get("description") not in allowed_descriptions:
            raise FixtureError("Event description is not an owned instance value")
        event["title"] = TITLE
        if event.get("description") == contract["note"]:
            event["description"] = DESCRIPTION
    variants = list(contract["known"].values())
    matches = []
    for expected in variants:
        try:
            calendar, event = assert_owned_fixture(
                normalized, expected, allow_empty_calendar=allow_empty_calendar
            )
        except (ValueError, TypeError, FixtureError):
            continue
        if (
            contract["source_task_id"] == 2006
            and event is not None
            and event["description"] != DESCRIPTION
        ):
            continue
        matches.append((calendar, event))
    if not matches:
        raise FixtureError(
            "Calendar inventory is not the exact declared synthetic operation fixture"
        )
    calendar, event = matches[0]
    # Return the original bytes, never the normalization used by the schema checker.
    return (
        deepcopy(inventory["calendars"][0]) if calendar else None,
        deepcopy(inventory["events"][0]) if event else None,
    )


class CalendarOperationFixture(CalendarFixture):
    def __init__(self, *args, contract, **kwargs):
        super().__init__(*args, **kwargs)
        self.contract = contract

    def seed_operation_event(self, *, authorized=False):
        if not authorized:
            raise FixtureError("Creating the owned event requires --seed-test-event")
        before = self.inventory()
        calendar, event = assert_fixture(before, self.contract)
        if event is not None or self.contract["initial"] is None:
            raise FixtureError("Only an empty edit fixture may be seeded")
        verified = self.inventory()
        if any(verified[key] != before[key] for key in ("calendars", "events")):
            raise FixtureError("Provider changed before insertion")
        expected = self.contract["initial"]
        uri = (
            AUTHORITY
            + "/events?caller_is_syncadapter=true&account_name="
            + ACCOUNT
            + "&account_type=LOCAL"
        )
        fields = {
            "calendar_id": calendar["_id"],
            "title": self.contract["title"],
            "description": self.contract["note"],
            "dtstart": expected.start_ms,
            "dtend": expected.end_ms,
            "eventTimezone": expected.timezone,
            "eventEndTimezone": expected.timezone,
            "allDay": 0,
        }
        argv = ["content", "insert", "--uri", uri]
        for key, value in fields.items():
            kind = (
                "l"
                if key in ("dtstart", "dtend")
                else "i"
                if type(value) is int
                else "s"
            )
            argv += ["--bind", key + ":" + kind + ":" + str(value)]
        result = self.shell(argv).strip()
        if result and not re.fullmatch(
            r"Inserted row content://com\.android\.calendar/events/[1-9]\d*", result
        ):
            raise FixtureError(
                "Event insertion did not return its expected single-row result"
            )
        after = self.inventory()
        saved_calendar, saved_event = assert_fixture(after, self.contract)
        if (
            saved_calendar != calendar
            or saved_event is None
            or (saved_event["dtstart"], saved_event["dtend"])
            != (expected.start_ms, expected.end_ms)
        ):
            raise FixtureError(
                "Seed did not preserve the calendar and create exactly one original event"
            )
        self.report["seed"] = {
            "event_id": saved_event["_id"],
            "calendar_id": calendar["_id"],
        }
        return after

    def remove_operation_event(self, *, authorized=False):
        if not authorized:
            raise FixtureError("Removing an owned event requires --remove-test-event")
        before = self.inventory()
        calendar, event = assert_fixture(before, self.contract)
        if event is None:
            return before
        verified = self.inventory()
        if any(verified[key] != before[key] for key in ("calendars", "events")):
            raise FixtureError("Provider changed before exact deletion")
        uri = (
            AUTHORITY
            + "/events?caller_is_syncadapter=true&account_name="
            + ACCOUNT
            + "&account_type=LOCAL"
        )
        result = self.shell(
            ["content", "delete", "--uri", uri, "--where", exact_event_where(event)]
        ).strip()
        if result and not re.fullmatch(r"Deleted 1 rows?\.?", result):
            raise FixtureError("Deletion did not confirm exactly one row")
        after = self.inventory()
        remaining, event = assert_fixture(after, self.contract)
        if remaining != calendar or event is not None:
            raise FixtureError(
                "Cleanup did not preserve the calendar and remove only the owned event"
            )
        return after

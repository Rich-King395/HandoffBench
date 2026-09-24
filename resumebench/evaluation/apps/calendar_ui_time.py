"""Strict saved-event time labels, bound to observed Android clock evidence.

Legacy absolute labels omit the year; the Calendar provider remains responsible
for binding that year and the saved event identity. Relative labels additionally
require clock evidence from the same device and XML capture, never the host date.
"""

from datetime import date, datetime, timedelta, timezone
import hashlib
import re
from zoneinfo import ZoneInfo


_ZONE = "Asia/Shanghai"
_SPEC_KEYS = {"date", "start", "end", "timezone"}
_TIME = re.compile(r"([1-9]|1[0-2]):([0-5][0-9]) (AM|PM)")
_WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August",
           "September", "October", "November", "December")


def _minutes(value):
    match = _TIME.fullmatch(value) if isinstance(value, str) else None
    if match is None:
        raise ValueError("Calendar saved time requires canonical 12-hour time")
    hour, minute, period = match.groups()
    return (int(hour) % 12 + (12 if period == "PM" else 0)) * 60 + int(minute)


def validate_saved_time_spec(spec):
    """Validate an exact, single-day timed event display specification."""
    if not isinstance(spec, dict) or set(spec) != _SPEC_KEYS:
        raise ValueError("Calendar saved time requires date, start, end and timezone")
    value = spec["date"]
    if not isinstance(value, str) or re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) is None:
        raise ValueError("Calendar saved time requires a YYYY-MM-DD date")
    try:
        date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("Calendar saved time date is invalid") from exc
    if spec["timezone"] != _ZONE:
        raise ValueError("Calendar saved time requires Asia/Shanghai")
    if _minutes(spec["end"]) <= _minutes(spec["start"]):
        raise ValueError("Calendar saved time end must follow start on the same day")


def saved_time_spec_from_event(event):
    """Derive the visible minute-precision label from a validated provider row.

    This validates the temporal fields only. The caller must already bind the
    row's event/calendar identity and exact provider values to its owned task.
    """
    if not isinstance(event, dict) or not {"dtstart", "dtend", "eventTimezone"} <= set(event):
        raise ValueError("Calendar event requires dtstart, dtend and eventTimezone")
    if event["eventTimezone"] != _ZONE:
        raise ValueError("Calendar event timezone must be Asia/Shanghai")
    timestamps = [event["dtstart"], event["dtend"]]
    if any(type(value) is not int or value < 0 for value in timestamps):
        raise ValueError("Calendar event timestamps must be nonnegative integer milliseconds")
    if timestamps[1] <= timestamps[0]:
        raise ValueError("Calendar event end must follow start")
    try:
        origin = datetime(1970, 1, 1, tzinfo=timezone.utc)
        local = [(origin + timedelta(milliseconds=value)).astimezone(ZoneInfo(_ZONE)) for value in timestamps]
    except (OverflowError, OSError, ValueError) as exc:
        raise ValueError("Calendar event timestamp cannot be represented") from exc
    if local[0].date() != local[1].date():
        raise ValueError("Calendar saved time supports only events on one local date")

    def text(value):
        return f'{value.hour % 12 or 12}:{value.minute:02d} {"AM" if value.hour < 12 else "PM"}'

    spec = {"date": local[0].date().isoformat(), "start": text(local[0]), "end": text(local[1]), "timezone": _ZONE}
    validate_saved_time_spec(spec)
    return spec


def _observed_date(state, expected_timezone):
    if not isinstance(state, dict):
        raise ValueError("Missing Calendar device clock capture")
    evidence = state.get("calendar_device_time")
    required = {"source", "serial", "directory", "xml_sha256", "before", "after"}
    if not isinstance(evidence, dict) or not required <= set(evidence):
        raise ValueError("Missing or malformed Calendar device clock evidence")
    if evidence["source"] != "android_device_clock":
        raise ValueError("Calendar clock source must be android_device_clock")
    for key in ("serial", "directory"):
        if not isinstance(state.get(key), str) or not state[key].strip() or evidence[key] != state[key]:
            raise ValueError("Calendar clock evidence belongs to another device or capture")
    xml = state.get("xml")
    if not isinstance(xml, str) or not xml or evidence["xml_sha256"] != hashlib.sha256(xml.encode("utf-8")).hexdigest():
        raise ValueError("Calendar clock evidence is not bound to this XML")
    readings = []
    for key in ("before", "after"):
        reading = evidence[key]
        if not isinstance(reading, dict) or not {"epoch_seconds", "timezone"} <= set(reading):
            raise ValueError("Malformed Calendar clock reading")
        epoch = reading["epoch_seconds"]
        if type(epoch) is not int or epoch < 0:
            raise ValueError("Calendar clock epoch must be a nonnegative integer")
        if reading["timezone"] != expected_timezone:
            raise ValueError("Calendar clock timezone differs from the event timezone")
        readings.append(epoch)
    before, after = readings
    if not 0 <= after - before <= 90:
        raise ValueError("Calendar clock readings must be ordered and at most 90 seconds apart")
    try:
        observed_dates = [datetime.fromtimestamp(epoch, timezone.utc).astimezone(
            ZoneInfo(expected_timezone)).date() for epoch in readings]
    except (OverflowError, OSError, ValueError) as exc:
        raise ValueError("Calendar clock epoch cannot be represented") from exc
    if observed_dates[0] != observed_dates[1]:
        raise ValueError("Calendar capture crossed the device's local midnight")
    return observed_dates[0]


def saved_time_matches(description, state, spec):
    """Match an absolute label or a clock-bound Today/Tomorrow variant.

    Unknown labels are ordinary mismatches. A Tomorrow label with unusable clock
    evidence is an evidence error, even if its displayed time is also incorrect.
    Absolute labels preserve compatibility with recordings predating clock data.
    """
    validate_saved_time_spec(spec)
    if not isinstance(description, str):
        return False
    target = date.fromisoformat(spec["date"])
    times = f'{spec["start"]} – {spec["end"]}'
    absolute = f"{_WEEKDAYS[target.weekday()]}, {_MONTHS[target.month - 1]} {target.day}, {times}"
    if description == absolute:
        # If clock data is supplied, reject stale/cross-capture evidence rather
        # than silently ignoring a broken binding. Old fixtures need no clock.
        if isinstance(state, dict) and "calendar_device_time" in state:
            _observed_date(state, spec["timezone"])
        return True
    relative = next((label for label in ("Today", "Tomorrow") if description.startswith(label + ",")), None)
    if relative is None:
        return False
    observed = _observed_date(state, spec["timezone"])
    offset = 0 if relative == "Today" else 1
    return description == f"{relative}, {times}" and target - observed == timedelta(days=offset)

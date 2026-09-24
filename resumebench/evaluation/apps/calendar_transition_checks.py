"""Pure private checks for two local Calendar events and one declared deletion.

Provider acquisition, UI guards and activation of user effects belong to the
runner. This module never reads a device, mutates evidence or infers an effect
from the final contents. Typed but incorrect targets return false; unusable
evidence raises ValueError for Checker to report as error.
"""
from __future__ import annotations

import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from resumebench.evaluation.apps.calendar_provider import AUTHORITY, CALENDAR_SCHEMA, EVENT_SCHEMA

CALENDAR_FIELDS = {"account_name", "account_type", "name", "calendar_displayName", "calendar_timezone"}
EVENT_FIELDS = {"title", "start_ms", "end_ms", "timezone", "all_day", "recurring", "description"}
RECURRENCE_FIELDS = ("rrule", "rdate", "exrule", "exdate", "duration")
EFFECT_FIELDS = {"source", "target", "field", "value"}


class CalendarTransitionCheckConfigError(ValueError):
    pass


def _object(value, allowed, required, label):
    if not isinstance(value, dict) or set(value) - allowed or required - set(value):
        raise CalendarTransitionCheckConfigError(f"{label}: unknown or missing fields")


def _text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise CalendarTransitionCheckConfigError(f"{label}: nonempty text required")


def _description(value, label, *, policy=False):
    if not isinstance(value, dict):
        raise CalendarTransitionCheckConfigError(f"{label}: description object required")
    if policy and value.get("policy") == "initial_or_valid_takeover":
        keys = {"policy", "effect_id", "allowed_value"}
        _object(value, keys, keys, label)
        for key in ("effect_id", "allowed_value"):
            _text(value[key], f"{label}.{key}")
        return
    if value.get("kind") == "blank":
        _object(value, {"kind"}, {"kind"}, label)
    elif value.get("kind") == "exact":
        _object(value, {"kind", "value"}, {"kind", "value"}, label)
        _text(value["value"], f"{label}.value")
    else:
        raise CalendarTransitionCheckConfigError(f"{label}: unsupported description policy")


def _events(value, label, timezone):
    if not isinstance(value, dict) or len(value) != 2:
        raise CalendarTransitionCheckConfigError(f"{label}: exactly two event aliases required")
    for alias, event in value.items():
        if not isinstance(alias, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,31}", alias):
            raise CalendarTransitionCheckConfigError(f"{label}: invalid alias")
        _object(event, EVENT_FIELDS, EVENT_FIELDS, f"{label}.{alias}")
        _text(event["title"], f"{label}.{alias}.title")
        if event["timezone"] != timezone:
            raise CalendarTransitionCheckConfigError(f"{label}.{alias}: calendar timezone must match")
        if any(type(event[k]) is not int or event[k] < 0 for k in ("start_ms", "end_ms")):
            raise CalendarTransitionCheckConfigError(f"{label}.{alias}: integer millisecond timestamps required")
        if event["end_ms"] <= event["start_ms"]:
            raise CalendarTransitionCheckConfigError(f"{label}.{alias}: end must follow start")
        if event["all_day"] is not False or event["recurring"] is not False:
            raise CalendarTransitionCheckConfigError(f"{label}.{alias}: only timed nonrecurring events supported")
        _description(event["description"], f"{label}.{alias}.description")
    if list(value.values())[0] == list(value.values())[1]:
        raise CalendarTransitionCheckConfigError(f"{label}: aliases cannot specify identical events")


def validate_calendar_transition_rule(rule, name="calendar transition check"):
    required = {"source", "package", "calendar", "expectation"}
    expectation = rule.get("expectation") if isinstance(rule, dict) else None
    if expectation == "events":
        required |= {"events"}
    elif expectation == "event_transition":
        required |= {"initial_events", "transitions"}
    else:
        raise CalendarTransitionCheckConfigError(f"{name}: expectation must be events or event_transition")
    _object(rule, required | {"ui_check"}, required, name)
    if rule["source"] != "android_calendar":
        raise CalendarTransitionCheckConfigError(f"{name}: android_calendar source required")
    _text(rule["package"], f"{name}.package")
    if "ui_check" in rule:
        _text(rule["ui_check"], f"{name}.ui_check")
    _object(rule["calendar"], CALENDAR_FIELDS, CALENDAR_FIELDS, f"{name}.calendar")
    for key, value in rule["calendar"].items():
        _text(value, f"{name}.calendar.{key}")
    if rule["calendar"]["account_type"] != "LOCAL":
        raise CalendarTransitionCheckConfigError(f"{name}: only LOCAL calendars supported")
    try:
        ZoneInfo(rule["calendar"]["calendar_timezone"])
    except (ValueError, ZoneInfoNotFoundError) as exc:
        raise CalendarTransitionCheckConfigError(f"{name}: invalid IANA timezone") from exc
    key = "events" if expectation == "events" else "initial_events"
    _events(rule[key], f"{name}.{key}", rule["calendar"]["calendar_timezone"])
    if expectation == "events":
        return
    aliases = set(rule["initial_events"])
    _object(rule["transitions"], aliases, aliases, f"{name}.transitions")
    states = []
    for alias, transition in rule["transitions"].items():
        if not isinstance(transition, dict):
            raise CalendarTransitionCheckConfigError(f"{name}.{alias}: transition object required")
        states.append(transition.get("state"))
        if transition.get("state") == "deleted":
            fields = {"state", "deleted_form"}
            _object(transition, fields, fields, f"{name}.{alias}")
            if transition["deleted_form"] != "absent_or_tombstone":
                raise CalendarTransitionCheckConfigError(f"{name}.{alias}: explicit deletion forms required")
        elif transition.get("state") == "kept":
            fields = {"state", "description"}
            _object(transition, fields, fields, f"{name}.{alias}")
            _description(transition["description"], f"{name}.{alias}.description", policy=True)
        else:
            raise CalendarTransitionCheckConfigError(f"{name}.{alias}: unsupported transition")
    if sorted(states) != ["deleted", "kept"]:
        raise CalendarTransitionCheckConfigError(f"{name}: one deleted and one kept event required")


def validate_inventory(snapshot):
    """Validate complete typed rows independently of this task's target values."""
    if not isinstance(snapshot, dict):
        raise ValueError("missing_calendar_provider_evidence")
    if snapshot.get("status") != "ok":
        raise ValueError("calendar_provider_read_error")
    if snapshot.get("source_authority") != AUTHORITY:
        raise ValueError("calendar_provider_authority_mismatch")
    tables = []
    for table, count, schema in (("calendars", "calendar_count", CALENDAR_SCHEMA),
                                 ("events", "event_count", EVENT_SCHEMA)):
        rows = snapshot.get(table)
        if not isinstance(rows, list) or type(snapshot.get(count)) is not int or snapshot[count] != len(rows):
            raise ValueError("malformed_calendar_provider_inventory")
        identities = set()
        for row in rows:
            if not isinstance(row, dict) or set(row) != set(schema):
                raise ValueError("malformed_calendar_provider_row")
            if any(v is not None and type(v) is not (int if schema[k] == "int" else str) for k, v in row.items()):
                raise ValueError("malformed_calendar_provider_column")
            if type(row["_id"]) is not int or row["_id"] <= 0 or row["_id"] in identities:
                raise ValueError("malformed_calendar_provider_identity")
            identities.add(row["_id"])
        tables.append(rows)
    calendars, events = tables
    calendar_ids = {row["_id"] for row in calendars}
    if any(type(row["calendar_id"]) is not int or row["calendar_id"] not in calendar_ids
           or type(row["deleted"]) is not int or row["deleted"] not in (0, 1) for row in events):
        raise ValueError("malformed_calendar_event_membership")
    return calendars, events


def _blank(value):
    return value is None or value == ""


def _description_matches(spec, value):
    return _blank(value) if spec["kind"] == "blank" else value == spec["value"]


def _event_matches(spec, row):
    fields = {"title": spec["title"], "dtstart": spec["start_ms"], "dtend": spec["end_ms"],
              "eventTimezone": spec["timezone"], "allDay": 0, "deleted": 0, "original_id": None}
    return (all(row[k] == v for k, v in fields.items())
            and row["eventEndTimezone"] in (None, spec["timezone"])
            and all(_blank(row[k]) for k in RECURRENCE_FIELDS)
            and _description_matches(spec["description"], row["description"]))


def bind_initial_events(calendar_spec, event_specs, snapshot):
    """Return a joint binding, or None for a complete but mismatching initial set."""
    calendars, events = validate_inventory(snapshot)
    if len(calendars) != 1 or len(events) != 2:
        return None
    calendar = calendars[0]
    if any(calendar[k] != v for k, v in calendar_spec.items()):
        return None
    bindings = {}
    for alias, spec in event_specs.items():
        matches = [row for row in events if row["calendar_id"] == calendar["_id"] and _event_matches(spec, row)]
        if len(matches) != 1:
            return None
        bindings[alias] = matches[0]
    if len({row["_id"] for row in bindings.values()}) != 2:
        return None
    return calendar, bindings


def _active_effect(rule, state, alias, description):
    effects = state.get("active_user_effects", {})
    if not isinstance(effects, dict) or len(effects) > 1:
        raise ValueError("malformed_active_user_effects")
    for effect_id, effect in effects.items():
        if not isinstance(effect_id, str) or not effect_id.strip() or not isinstance(effect, dict) or set(effect) != EFFECT_FIELDS:
            raise ValueError("malformed_active_user_effects")
        if effect["source"] != "android_calendar" or effect["target"] != alias or effect["field"] != "description":
            raise ValueError("unauthorized_calendar_user_effect_scope")
        expected = description.get("allowed_value", description.get("value"))
        if not isinstance(effect["value"], str) or not effect["value"].strip() or effect["value"] != expected:
            raise ValueError("unauthorized_calendar_user_effect_value")
        if "policy" in description and effect_id != description["effect_id"]:
            raise ValueError("unauthorized_calendar_user_effect_id")
    return bool(effects)


def _condition(name, passed):
    return {"name": name, "status": "true" if passed else "false"}


def evaluate_calendar_transition(rule, state):
    if not isinstance(state, dict):
        raise ValueError("missing_calendar_provider_evidence")
    snapshot = state.get("calendar_provider")
    if rule["expectation"] == "events":
        bound = bind_initial_events(rule["calendar"], rule["events"], snapshot)
        result = {"status": "true" if bound else "false", "source": "android_calendar",
                  "conditions": [_condition("exact_two_original_events", bound is not None)]}
        if bound:
            result.update(calendar_id=bound[0]["_id"], event_ids={k: v["_id"] for k, v in bound[1].items()})
        return result
    initial = state.get("initial_calendar_provider")
    if not isinstance(initial, dict):
        raise ValueError("missing_initial_calendar_identity_evidence")
    bound = bind_initial_events(rule["calendar"], rule["initial_events"], initial)
    if bound is None:
        raise ValueError("invalid_initial_calendar_event_binding")
    old_calendar, old_events = bound
    calendars, events = validate_inventory(snapshot)
    rows = {row["_id"]: row for row in events}
    # A complete replacement/missing container is a target failure, not a read error.
    details = [_condition("same_initial_calendar", calendars == [old_calendar]),
               _condition("closed_event_identity_set", set(rows) <= {e["_id"] for e in old_events.values()})]
    for alias, transition in rule["transitions"].items():
        old = old_events[alias]
        row = rows.get(old["_id"])
        if transition["state"] == "deleted":
            deleted = row is None or (row["calendar_id"] == old_calendar["_id"] and row["deleted"] == 1)
            details.append(_condition(f"{alias}.deleted_original", deleted))
            continue
        description = transition["description"]
        active = _active_effect(rule, state, alias, description)
        alive = row is not None and row["deleted"] == 0 and row["calendar_id"] == old_calendar["_id"]
        details.append(_condition(f"{alias}.same_live_identity", alive))
        if not alive:
            continue
        fields = ("title", "dtstart", "dtend", "eventTimezone", "allDay", "original_id")
        unchanged = all(row[k] == old[k] for k in fields)
        unchanged = unchanged and row["eventEndTimezone"] in (None, old["eventTimezone"])
        unchanged = unchanged and all(_blank(row[k]) for k in RECURRENCE_FIELDS)
        details.append(_condition(f"{alias}.preserved_core_fields", unchanged))
        if "policy" in description:
            matches = row["description"] == description["allowed_value"] if active else (
                _blank(row["description"]) if _blank(old["description"]) else row["description"] == old["description"])
        else:
            matches = _description_matches(description, row["description"])
        details.append(_condition(f"{alias}.authorized_description", matches))
    return {"status": "true" if all(d["status"] == "true" for d in details) else "false",
            "source": "android_calendar", "calendar_id": old_calendar["_id"], "conditions": details,
            "initial_event_ids": {k: v["_id"] for k, v in old_events.items()}}

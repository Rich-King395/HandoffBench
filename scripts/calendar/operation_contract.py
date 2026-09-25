"""Contracts for one-event creation/rescheduling at frozen target-device D+1."""

from copy import deepcopy
from datetime import date, datetime, timedelta
import re
from zoneinfo import ZoneInfo
from scripts.calendar.calendar_fixture import CALENDAR_IDENTITY, ExpectedEvent
from scripts.calendar.instance_contract import ui_time
from scripts.calendar.prepare_calendar_2010 import ENVIRONMENT
from resumebench.evaluation.apps.calendar_instance_date import DECLARATION

DATE_POLICY = {
    "source": "android_device_clock",
    "offset_days": 1,
    "timezone": "Asia/Shanghai",
    "freeze": "once_per_trial_before_prepare",
}
SCENARIOS = {2003: "add_description", 2006: "set_start"}


def validate_record(record):
    if (
        not isinstance(record, dict)
        or record.get("source_task_id") not in SCENARIOS
        or record.get("app") != "com.google.android.calendar"
        or type(record.get("task_id")) is not int
        or record["task_id"] <= 2033
    ):
        raise ValueError("Not a Calendar create/reschedule parameter instance")
    tid, source = record["task_id"], record["source_task_id"]
    p = record.get("parameters", {})
    keys = {"environment", "date", "event", "note", "proposed_scenario_id"} | (
        {"initial_time"} if source == 2006 else set()
    )
    if (
        set(p) != keys
        or p["environment"] != ENVIRONMENT
        or p["date"] != DATE_POLICY
        or type(p["date"].get("offset_days")) is not int
        or record.get("template_id") != f"task_{source}.v1"
        or record.get("source_scenario_id") != f"calendar_{source}_{SCENARIOS[source]}"
        or record.get("scenario_id") != f"calendar_{tid}_{SCENARIOS[source]}"
        or p["proposed_scenario_id"] != record["scenario_id"]
    ):
        raise ValueError(
            "Calendar instance identity/date/environment differs from its contract"
        )
    event = p["event"]
    if (
        not isinstance(event, dict)
        or set(event) != {"title", "start", "end"}
        or not re.fullmatch(r"ResumeBench [A-Za-z ]+", event["title"])
        or not isinstance(p["note"], str)
        or not re.fullmatch(r"[A-Za-z .]+", p["note"])
    ):
        raise ValueError("Calendar synthetic fields are invalid")
    ExpectedEvent.from_local("2026-09-21", event["start"], event["end"])
    if source == 2006:
        if set(p["initial_time"]) != {"start", "end"}:
            raise ValueError("Invalid initial time")
        ExpectedEvent.from_local("2026-09-21", **p["initial_time"])
        # The measured clock selection switches an AM whole hour to PM.
        if not (
            int(p["initial_time"]["start"][:2]) < 12 <= int(event["start"][:2])
            and p["initial_time"]["start"].endswith(":00")
            and event["start"].endswith(":00")
        ):
            raise ValueError("Reschedule requires calibrated AM-to-PM whole-hour start")
    return record


def contract_for_date(record, device_date):
    validate_record(record)
    p = record["parameters"]
    event_date = (date.fromisoformat(device_date) + timedelta(days=1)).isoformat()
    goal = ExpectedEvent.from_local(event_date, p["event"]["start"], p["event"]["end"])
    initial = (
        ExpectedEvent.from_local(event_date, **p["initial_time"])
        if record["source_task_id"] == 2006
        else None
    )
    known = {"goal": goal}
    if initial:
        known.update(
            initial=initial,
            partial=ExpectedEvent(
                goal.start_ms, goal.start_ms + initial.end_ms - initial.start_ms
            ),
        )
    return {
        "task_id": record["task_id"],
        "source_task_id": record["source_task_id"],
        "device_date": device_date,
        "event_date": event_date,
        "title": p["event"]["title"],
        "note": p["note"],
        "goal": goal,
        "initial": initial,
        "known": known,
        "ui_times": {
            key: (
                ui_time(
                    datetime.fromtimestamp(
                        v.start_ms / 1000, ZoneInfo(v.timezone)
                    ).strftime("%H:%M")
                ),
                ui_time(
                    datetime.fromtimestamp(
                        v.end_ms / 1000, ZoneInfo(v.timezone)
                    ).strftime("%H:%M")
                ),
            )
            for key, v in known.items()
        },
    }


def read_device_contract(provider, record):
    zone = provider.shell(["getprop", "persist.sys.timezone"]).strip()
    epochs = [provider.shell(["date", "+%s"]).strip() for _ in range(2)]
    if zone != "Asia/Shanghai" or any(
        not re.fullmatch(r"[0-9]{1,12}", e) for e in epochs
    ):
        raise ValueError("Device clock unavailable")
    epochs = list(map(int, epochs))
    dates = [
        datetime.fromtimestamp(e, ZoneInfo(zone)).date().isoformat() for e in epochs
    ]
    if not 0 <= epochs[1] - epochs[0] <= 90 or len(set(dates)) != 1:
        raise ValueError("Device clock crosses midnight or changes unexpectedly")
    contract = contract_for_date(record, dates[0])
    contract["clock"] = {
        "source": "android_device_clock",
        "device": provider.device,
        "timezone": zone,
        "before_epoch_seconds": epochs[0],
        "after_epoch_seconds": epochs[1],
        "local_date": dates[0],
    }
    return contract

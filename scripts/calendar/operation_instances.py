"""Pure rendering for Calendar creation and rescheduling parameter instances."""

from copy import deepcopy
from datetime import date, timedelta
import re
from scripts.calendar.operation_contract import validate_record, contract_for_date
from scripts.calendar.instance_contract import ui_time
from resumebench.evaluation.apps.calendar_instance_date import DECLARATION, _editor_date

PACKAGE = "com.google.android.calendar"
PREFIX = PACKAGE + ":id/"


def render(value, replacements):
    if isinstance(value, dict):
        return {
            render(k, replacements): render(v, replacements) for k, v in value.items()
        }
    if isinstance(value, list):
        return [render(v, replacements) for v in value]
    if isinstance(value, str):
        return re.sub(
            "|".join(re.escape(k) for k in sorted(replacements, key=len, reverse=True)),
            lambda m: replacements[m.group(0)],
            value,
        )
    return value


def build(base, records):
    output = {
        "tasks": [],
        "scenarios": {"entries": {}, "scenarios": []},
        "checks": {},
        "flows": {},
        "locators": {},
        "recipes": [],
    }
    for record in records:
        validate_record(record)
        tid, source, p = (
            record["task_id"],
            record["source_task_id"],
            record["parameters"],
        )
        old, new = f"calendar_{source}_", f"calendar_{tid}_"
        c = contract_for_date(record, DECLARATION["reference_date"])
        replacements = {
            old: new,
            "ResumeBench project review"
            if source == 2003
            else "ResumeBench planning meeting": c["title"],
            "Bring the draft agenda."
            if source == 2003
            else "Bring the planning checklist.": c["note"],
            "Mon, Sep 21, 2026": _editor_date(date.fromisoformat(c["event_date"])),
        }
        if source == 2006:
            for before, after in [
                ("10:00 AM", c["ui_times"]["initial"][0]),
                ("10:30 AM", c["ui_times"]["initial"][1]),
                ("3:00 PM", c["ui_times"]["goal"][0]),
                ("3:30 PM", c["ui_times"]["partial"][1]),
                ("4:00 PM", c["ui_times"]["goal"][1]),
            ]:
                replacements[before] = after
            replacements["hour_three"] = "hour_target"
        r = lambda v: render(deepcopy(v), replacements)
        for section in ("checks", "flows", "locators"):
            output[section].update(
                {
                    r(k): r(v)
                    for k, v in base[section][section].items()
                    if k.startswith(old)
                    and "rollback" not in k
                    and "discard_reschedule" not in k
                }
            )
        for name, check in output["checks"].items():
            if not name.startswith(new):
                continue
            check["calendar_device_date"] = {**DECLARATION, "offset_days": 1}
            if "event" in check:
                event = c["initial"] if name == new + "home" else c["goal"]
                check["event"].update(
                    title=c["title"], start_ms=event.start_ms, end_ms=event.end_ms
                )
            if "calendar_saved_time" in check:
                check["calendar_saved_time"]["date"] = c["event_date"]
        if source == 2006:
            for key, hour in [
                ("start_picker", int(p["initial_time"]["start"][:2]) % 12 or 12),
                ("pm_selected", int(p["initial_time"]["start"][:2]) % 12 or 12),
                ("picker_target", int(p["event"]["start"][:2]) % 12 or 12),
            ]:
                for condition in output["checks"][new + key]["conditions"]:
                    if condition["name"] == "hours":
                        condition["equals"]["text"] = str(hour)
            output["locators"][new + "hour_target"]["value"] = str(
                int(p["event"]["start"][:2]) % 12 or 12
            )
        task = r(next(t for t in base["tasks"]["tasks"] if t["id"] == source))
        task.update(
            id=tid,
            description=record["description"],
            source=f"ResumeBench parameter instance of Calendar task {source}; task {tid}.",
        )
        task["visible_contract"] = task["visible_contract"].replace(
            "September 21, 2026", "the requested target date"
        )
        task["preparation"]["instructions"] = (
            f"Use scripts/calendar/prepare_calendar_instance.py --task-id {tid}. Freeze the target emulator local date once before preparation; this instance uses D+1 in Asia/Shanghai. "
            "Start on the unfiltered schedule with the original owned LOCAL container and exactly the declared initial events. Preserve original event/calendar identity and unrelated data; never clear app data. Standalone entry replay is separate from schedule-started trials."
        )
        output["tasks"].append(task)
        entry = r(base["scenarios"]["entries"][old + "entry"])
        entry["task_id"] = tid
        output["scenarios"]["entries"][new + "entry"] = entry
        scenario = r(
            next(
                s
                for s in base["scenarios"]["scenarios"]
                if s["id"] == record["source_scenario_id"]
            )
        )
        if source == 2003:
            scenario["user_intent"] = (
                f"While the editor for {c['title']} has its requested title and a blank description, "
                f"the user adds the reminder '{c['note']}'. The editor may be creating the event or "
                "editing the same target already saved and reopened by the Agent. Return uncommitted edits "
                "so the Agent can finish the requested date and times and save the note."
            )
            scenario["tags"] = [
                "event_preparation" if tag == "meeting_preparation" else tag
                for tag in scenario["tags"]
            ]
        else:
            scenario["user_intent"] = (
                f"The user knows {c['title']} starts at {c['ui_times']['goal'][0]} and changes only "
                "the start time in the existing editor, then returns uncommitted edits for the Agent "
                f"to inspect the actual linked end time and finish the requested {c['ui_times']['goal'][1]} ending."
            )
        output["scenarios"]["scenarios"].append(scenario)
        recipe = r(
            next(x for x in base["recipes"]["recipes"] if x["task_id"] == source)
        )
        recipe["task_id"] = tid
        recipe["scenarios"] = [
            s for s in recipe["scenarios"] if s["id"] == record["scenario_id"]
        ]
        output["recipes"].append(recipe)
    return output


def reference_plan(record, mode, *, device_date="2026-09-20"):
    validate_record(record)
    c = contract_for_date(record, device_date)
    p = record["parameters"]
    source = record["source_task_id"]
    if mode not in ("no_takeover", "takeover"):
        raise ValueError("Unknown reference mode")
    steps = []

    def tap(name, equals=None, prefixes=None):
        sel = {"equals": equals or {"package": PACKAGE}}
        if prefixes:
            sel["prefixes"] = prefixes
        steps.append({"name": name, "action": {"action": "tap"}, "selector": sel})

    def clock(label, time):
        hour, minute = map(int, time.split(":"))
        tap("open_" + label, prefixes={"content-desc": label.title() + " time: "})
        tap(
            label + "_period",
            {"resource-id": "android:id/" + ("am_label" if hour < 12 else "pm_label")},
        )
        tap(
            label + "_hour",
            {
                "content-desc": str(hour % 12 or 12),
                "class": "android.widget.RadialTimePickerView$RadialPickerTouchHelper",
            },
        )
        tap(
            label + "_minute",
            {
                "content-desc": str(minute),
                "class": "android.widget.RadialTimePickerView$RadialPickerTouchHelper",
            },
        )
        tap(label + "_confirm", {"resource-id": "android:id/button1"})

    if source == 2003:
        tap("create", {"resource-id": PREFIX + "floating_action_button"})
        steps.append(
            {
                "name": "title",
                "action": {"action": "text", "input_text": c["title"]},
                "selector": {
                    "equals": {
                        "resource-id": PREFIX + "title",
                        "class": "android.widget.EditText",
                    }
                },
            }
        )
        if mode == "no_takeover":
            steps.append({"name": "hide_keyboard", "action": {"action": "back"}})
        # The description takeover already hides the keyboard before handoff.
        # Sending another Back there would cancel the still-unsaved event.
        tap("start_date", prefixes={"content-desc": "Start date: "})
        target = date.fromisoformat(c["event_date"])
        tap(
            "tomorrow", {"content-desc": f"{target.day:02d} {target.strftime('%B %Y')}"}
        )
        tap("date_confirm", {"resource-id": "android:id/button1"})
        clock("start", p["event"]["start"])
        clock("end", p["event"]["end"])
    else:
        a, b = c["ui_times"]["initial"]
        tap(
            "original_event",
            {"content-desc": f"{c['title']}, Response: Not responded, {a} – {b}"},
        )
        tap("edit_original", {"resource-id": PREFIX + "info_action_edit_hit"})
        if mode == "no_takeover":
            clock("start", p["event"]["start"])
        clock("end", p["event"]["end"])
    tap("save", {"resource-id": PREFIX + "save"})
    steps.append({"name": "finish", "action": {"action": "done"}})
    result = {
        "version": 1,
        "task_id": record["task_id"],
        "mode": mode,
        "steps": steps,
        "description": f"Engineering reference bound to device local date {device_date}; regenerate before using another date.",
    }
    if mode == "takeover":
        result["scenario_id"] = record["scenario_id"]
    return result

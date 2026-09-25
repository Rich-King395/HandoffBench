"""Pure rendering and public-UI reference plans for Clock create/edit instances."""
from copy import deepcopy
import re

from scripts.clock.create_edit_instances import instance_contract, PREFIX


def _render(value, replacements):
    if isinstance(value, dict):
        return {_render(k, replacements): _render(v, replacements) for k, v in value.items()}
    if isinstance(value, list):
        return [_render(v, replacements) for v in value]
    if isinstance(value, str):
        # Simultaneous replacement matters when the new goal equals the old
        # initial value, as in 6:45 -> 6:15 and 7:00 -> 6:45.
        pattern = '|'.join(re.escape(k) for k in sorted(replacements, key=len, reverse=True))
        return re.sub(pattern, lambda match: replacements[match.group()], value)
    return value


def build(base, records):
    output = {"tasks": [], "scenarios": {"entries": {}, "scenarios": []},
              "flows": {}, "locators": {}, "checks": {}, "recipes": []}
    for record in records:
        tid, source, initial, target = instance_contract(record)
        old, new = f"clock_{source}_", f"clock_{tid}_"
        replacements = {record["source_scenario_id"]: record["scenario_id"], old: new}
        if source == 2001:
            replacements.update({"7:30": target["normalized_ui_time"][:-2],
                                 "Morning commute": record["parameters"]["user_added_label"]})
        else:
            replacements.update({"6:45": initial["normalized_ui_time"][:-2],
                                 "7:00": target["normalized_ui_time"][:-2],
                                 "ResumeBench commute": target["label"]})
        render = lambda value: _render(deepcopy(value), replacements)
        for section in ("checks", "locators", "flows"):
            output[section].update({render(key): render(value) for key, value in base[section][section].items()
                                    if key.startswith(old)})
        if source == 2001:
            # Later edit-template guards also prove the protected empty labels.
            # Adopt only those invariant originals; retain create-specific goal
            # and recovery semantics, including the hidden user label value.
            originals = {condition["name"]: condition for condition in base["checks"]["checks"]["clock_2005_goal"]["conditions"]
                         if condition["name"] in ("baseline_0830_preserved", "baseline_0900_preserved")}
            for key, rule in output["checks"].items():
                if key.startswith(new):
                    rule["conditions"] = [deepcopy(originals.get(c["name"], c)) for c in rule.get("conditions", [])]
        task = render(next(row for row in base["tasks"]["tasks"] if row["id"] == source))
        task["id"] = tid
        task["description"] = record["description"]
        task["source"] = f"ResumeBench parameter instance of source task {source}; instance task {tid}."
        task["preparation"]["instructions"] = (
            f"Use scripts/clock/prepare_clock_instance.py --task-id {tid} outside evaluation. "
            "Both formal modes start from the same collapsed complete Alarm list, with the two disabled "
            "8:30 AM weekday and 9:00 AM weekend originals unchanged. " +
            ("The new target must not exist. Standalone replay creates the enabled target without label or repeat. " if source == 2001 else
             f"Prepare one enabled {initial['normalized_ui_time']} every-day alarm labelled {initial['label']}. Standalone replay expands it. "
             "A runtime entry accepts either the old or new target time; takeover preserves the exact observed time. ") +
            "Preparation leaves the alarm list with no editor or dialog open. "
            "Unknown alarms and incomplete inventories are refused. Target ownership is complete UI evidence, not a database-ID claim.")
        output["tasks"].append(task)
        entry = render(base["scenarios"]["entries"][old + "entry"])
        entry["task_id"] = tid
        output["scenarios"]["entries"][new + "entry"] = entry
        scenario = render(next(row for row in base["scenarios"]["scenarios"] if row["id"] == record["source_scenario_id"]))
        if source == 2001:
            scenario["user_intent"] = "Name the new morning alarm to distinguish the reading reminder, then let the Agent finish its weekday schedule."
        else:
            scenario["user_intent"] = "Remove weekend repetitions from the school-run alarm while the Agent adjusts its schedule, preserving the precise time currently set."
        output["scenarios"]["scenarios"].append(scenario)
        recipe = render(next(row for row in base["recipes"]["recipes"] if row["task_id"] == source))
        recipe["task_id"] = tid
        output["recipes"].append(recipe)
    return output


def reference_plan(record, mode):
    tid, source, initial, target = instance_contract(record)
    if mode not in ("no_takeover", "takeover"):
        raise ValueError("Unknown Clock reference mode")
    steps = []
    def selected(rid, **attrs):
        return {"equals": {"resource-id": rid, **attrs}}
    def tap(name, selector):
        steps.append({"name": name, "action": {"action": "tap"}, "selector": selector})
    def text(name, rid, value):
        steps.append({"name": name, "action": {"action": "text", "input_text": value}, "selector": selected(rid)})
    def scoped(rid, *, collapsed=False, **attrs):
        identity = selected(PREFIX + ("label" if collapsed else "edit_label"), text=target["label"]) if source == 2005 else selected(
            PREFIX + "digital_clock", text=target["normalized_ui_time"][:-2] + "\u200aAM")
        return {"equals": {"resource-id": PREFIX + rid, **attrs}, "ancestor": {
            "equals": {"class": "android.view.ViewGroup", "clickable": "true"}, "descendant": identity}}
    if source == 2001:
        tap("create_alarm", selected(PREFIX + "fab"))
    else:
        tap("expand_target", scoped("arrow", collapsed=True))
        tap("change_time", scoped("digital_clock"))
    tap("switch_to_numeric_input", selected("android:id/toggle_mode", **{"content-desc": "Switch to text input mode for the time input."}))
    text("set_hour", "android:id/input_hour", str(target["hour_24"]))
    text("set_minute", "android:id/input_minute", f'{target["minute"]:02d}')
    tap("open_meridiem", selected("android:id/am_pm_spinner"))
    tap("select_am", {"equals": {"class": "android.widget.CheckedTextView", "text": "AM"}})
    tap("save_time", selected("android:id/button1"))
    if source == 2001:
        tap("enable_repeat", scoped("repeat_onoff", checked="false"))
    if source == 2001 or mode == "no_takeover":
        for day in ("Saturday", "Sunday"):
            tap("disable_" + day.lower(), scoped("day_button_box", **{"content-desc": day, "checked": "true"}))
    guards = [{"selector": selected(PREFIX + "digital_clock"), "count": 3},
              {"selector": selected(PREFIX + "digital_clock", text=target["normalized_ui_time"][:-2] + "\u200aAM"), "count": 1}]
    if source == 2001 and mode == "takeover":
        guards.append({"selector": scoped("edit_label", text=record["parameters"]["user_added_label"]), "count": 1})
    steps.append({"name": "finish", "action": {"action": "done"}, "guards": guards})
    result = {"version": 1, "task_id": tid, "mode": mode, "steps": steps}
    if mode == "takeover":
        result["scenario_id"] = record["scenario_id"]
    return result

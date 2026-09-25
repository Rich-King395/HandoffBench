"""Pure config/reference rendering for explicit Clock delete instances."""
from copy import deepcopy

from scripts.clock.prepare_clock_2008 import instance_contract, PREFIX


def _render(value, replacements):
    if isinstance(value, dict):
        return {_render(key, replacements): _render(item, replacements) for key, item in value.items()}
    if isinstance(value, list):
        return [_render(item, replacements) for item in value]
    if isinstance(value, str):
        for old, new in sorted(replacements.items(), key=lambda item: -len(item[0])):
            value = value.replace(old, new)
    return value


def build(base, records):
    if records and records[0]["source_task_id"] in (2001, 2005):
        from scripts.clock.create_edit_config import build as build_create_edit
        return build_create_edit(base, records)
    output = {"tasks": [], "scenarios": {"entries": {}, "scenarios": []},
              "flows": {}, "locators": {}, "checks": {}, "recipes": []}
    old_prefix = "clock_2008_"
    for record in records:
        task_id, target = instance_contract(record)
        prefix, scenario_id = f"clock_{task_id}_", record["scenario_id"]
        time = f"{target['hour_24']}:{target['minute']:02d}"
        replacements = {"clock_2008_delete_obsolete_alarm": scenario_id, old_prefix: prefix,
            "ResumeBench old alarm": target["label"], "7:30AM": target["normalized_ui_time"],
            "7:30\u200aAM": time + "\u200aAM", "7:30 AM": time + " AM"}
        render = lambda value: _render(deepcopy(value), replacements)
        for name in ("checks", "locators", "flows"):
            output[name].update({render(key): render(value) for key, value in base[name][name].items()
                                 if key.startswith(old_prefix)})
        source = next(task for task in base["tasks"]["tasks"] if task["id"] == 2008)
        task = render(source)
        task["id"] = task_id
        task["description"] = record["description"]
        task["preparation"]["instructions"] = (f"Use scripts/clock/prepare_clock_instance.py --task-id {task_id} "
            "outside evaluation to prepare exactly three collapsed alarms: the two unchanged disabled originals "
            "and the declared disabled, labelled, nonrepeating target. Both formal modes start from that same list. "
            "Standalone replay expands only the target. Unknown or incomplete inventories are refused; evidence "
            "proves complete visible Clock records and declared fields, not database IDs.")
        task["source"] = f"ResumeBench parameter instance of clock_delete_obsolete_alarm (source task 2008); instance task {task_id}."
        output["tasks"].append(task)
        entry = render(base["scenarios"]["entries"][old_prefix + "entry"])
        entry["task_id"] = task_id
        output["scenarios"]["entries"][prefix + "entry"] = entry
        scenario = render(next(s for s in base["scenarios"]["scenarios"] if s["id"] == "clock_2008_delete_obsolete_alarm"))
        scenario["user_intent"] = (f"The user notices the obsolete alarm labelled {target['label']} while its {time} AM "
            "card is open, deletes it and hands back control to verify the requested cleanup is complete.")
        output["scenarios"]["scenarios"].append(scenario)
        recipe = render(next(r for r in base["recipes"]["recipes"] if r["task_id"] == 2008))
        recipe["task_id"] = task_id
        output["recipes"].append(recipe)
    return output


def reference_plan(record, mode):
    if record["source_task_id"] in (2001, 2005):
        from scripts.clock.create_edit_config import reference_plan as create_edit_plan
        return create_edit_plan(record, mode)
    task_id, target = instance_contract(record)
    if mode not in {"no_takeover", "takeover"}:
        raise ValueError("Unknown reference mode")
    def scoped(control, expanded=False):
        return {"equals": {"resource-id": PREFIX + control}, "ancestor": {
            "equals": {"class": "android.view.ViewGroup", "clickable": "true"},
            "descendant": {"equals": {"resource-id": PREFIX + ("edit_label" if expanded else "label"),
                                         "text": target["label"]}}}}
    steps = [{"name": "expand_target", "action": {"action": "tap"}, "selector": scoped("arrow")}]
    if mode == "no_takeover":
        steps.append({"name": "delete_only_target", "action": {"action": "tap"}, "selector": scoped("delete", True)})
    steps.append({"name": "finish", "action": {"action": "done"}, "guards": [
        {"selector": {"equals": {"resource-id": PREFIX + "digital_clock"}}, "count": 2},
        {"selector": {"equals": {"resource-id": PREFIX + "label", "text": target["label"]}}, "count": 0},
        {"selector": {"equals": {"resource-id": PREFIX + "edit_label", "text": target["label"]}}, "count": 0}]})
    plan = {"version": 1, "task_id": task_id, "mode": mode, "steps": steps}
    if mode == "takeover":
        plan["scenario_id"] = record["scenario_id"]
    return plan

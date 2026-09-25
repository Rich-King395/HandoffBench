"""Creation and note-preserving completion variants of existing Tasks templates."""
from copy import deepcopy
from pathlib import Path
import json

PACKAGE = "org.tasks"
ACTIVITY = PACKAGE + "/com.todoroo.astrid.activity.TaskListActivity"


def render(value, source, tid, replacements):
    if type(value) is int:
        return tid if value == source else value
    if isinstance(value, str):
        for old, new in replacements:
            value = value.replace(old, new)
        return value.replace(f"tasks_{source}_", f"tasks_{tid}_")
    if isinstance(value, list):
        return [render(v, source, tid, replacements) for v in value]
    if isinstance(value, dict):
        return {render(k, source, tid, replacements): render(v, source, tid, replacements) for k, v in value.items()}
    return deepcopy(value)


def fragment(base, record):
    tid, src, p = record["task_id"], record["source_task_id"], record["parameters"]
    prefix = f"tasks_{tid}_"
    if src == 2016:
        replacements = [("ResumeBench submit travel request", p["target_title"]),
            ("ResumeBench check travel policy", p["protected_task"]["title"]),
            ("ResumeBench 2016", p["list_title"])]
    else:
        replacements = [("ResumeBench book airport transfer", p["targets"][0]["title"]),
            ("ResumeBench pack travel adapter", p["targets"][1]["title"]),
            ("ResumeBench renew passport", p["protected_task"]["title"]),
            ("ResumeBench 2017", p["list_title"])]
    tr = lambda v: render(v, src, tid, replacements)
    output = {"tasks": [], "scenarios": {"entries": {}, "scenarios": []},
        "flows": {}, "locators": {}, "checks": {}, "recipes": []}
    for section in ("flows", "locators", "checks"):
        output[section] = {tr(k): tr(v) for k, v in base[section][section].items() if k.startswith(f"tasks_{src}_")}
    task = tr(next(t for t in base["tasks"]["tasks"] if t["id"] == src))
    task["description"] = record["description"]
    task["source"] = f"Parameter instance {tid} of existing Tasks operation {src}; takeover variants are declared explicitly."
    task["preparation"]["instructions"] = (f"Use scripts/tasks/prepare_tasks.py --task-id {tid} to prepare its exact owned local list "
        "outside evaluation; preserve all original IDs and unrelated business data. Timestamps come from the target device. "
        "Normal trials begin at the list, while standalone replay alone uses --state entry.")
    scenario = tr(next(s for s in base["scenarios"]["scenarios"] if s["id"] == record["source_scenario_id"]))
    scenario["id"] = record["scenario_id"]
    entry = tr(base["scenarios"]["entries"][f"tasks_{src}_entry"])
    output["scenarios"]["entries"][prefix + "entry"] = entry
    recipe = tr(next(r for r in base["recipes"]["recipes"] if r["task_id"] == src))
    recipe["scenarios"] = [{"id": record["scenario_id"], "takeover_type": ["3_partial_completion" if src == 2016 else "5_additional_user_edit"]}]
    if src == 2016:
        task["visible_contract"] = ("Create only the requested pending task with High priority and the declared date-only deadline. "
            "Do not add a due time, notes, recurrence, or other fields. Preserve the original protected task and list; "
            "reuse an existing unsaved draft without creating duplicates. Keep the date fixed as stated for this trial.")
        scenario["user_intent"] = "Supply tomorrow's known library-request deadline in the new unsaved draft, leaving priority and saving to the Agent."
        scenario["goal_policy"] = "The original pending High-priority task remains the goal; reuse the date already supplied and preserve the protected task."
        output["checks"][prefix + "goal"]["due_date_policy"] = "device_tomorrow"
        for name in ("picker_empty", "picker_selected"):
            rule = output["checks"][prefix + name]
            rule["conditions"] = [c for c in rule["conditions"] if c["name"] != "exact_day"]
            rule["conditions"].append({"name": "tomorrow_shortcut", "equals": {
                "resource-id": "org.tasks:id/tomorrow_button", "text": "Tomorrow"}, "exactly": 1})
        output["locators"][prefix + "tomorrow"] = {"by": "id", "value": "org.tasks:id/tomorrow_button"}
        output["flows"][prefix + "set_due_date"]["states"]["picker"]["action"]["target"] = prefix + "tomorrow"
    else:
        first = p["targets"][0]["title"]
        note = p["user_added_note"]
        effect = {"effect_id": p["effect_id"], "target": first, "value": note}
        task["visible_contract"] = ("Complete only the two specified original tasks. Preserve the protected third task pending and unchanged. "
            "Preserve any existing or user-added description on the first named task; do not add or edit descriptions yourself. "
            "Keep all other fields, original object identities and list memberships unchanged. Do not delete or recreate tasks.")
        def cond(name, attrs): return {"name": name, "equals": attrs, "exactly": 1}
        def ui(conditions): return {"activity": ACTIVITY, "package": PACKAGE, "conditions": conditions}
        common = [cond("original_target", {"resource-id": "org.tasks:id/title", "class": "android.widget.EditText", "text": first}),
            cond("saved_object", {"resource-id": "org.tasks:id/menu_delete", "content-desc": "Delete task"}),
            cond("save", {"content-desc": "Save", "class": "android.widget.ImageButton", "enabled": "true"}),
            cond("owned_list", {"text": p["list_title"]}), cond("no_due_date", {"text": "No due date"}),
            cond("no_start_date", {"text": "No start date"}), cond("no_repeat", {"text": "Does not repeat"})]
        # The Description input is a Compose EditText with no resource ID.
        blank = cond("blank_description", {"class": "android.widget.EditText", "hint": "Description", "text": "Description", "showing-hint": "true"})
        filled = cond("exact_user_description", {"class": "android.widget.EditText", "text": note})
        output["checks"][prefix + "entry_ui"] = ui(common + [blank])
        output["checks"][prefix + "note_input"] = ui(common[:3] + [filled])
        output["checks"][prefix + "noted_draft"] = ui(common + [filled])
        output["checks"][prefix + "handoff_ui"] = ui(common + [filled])
        for name, kind in (("entry", "note_entry"), ("handoff", "note_handoff"), ("goal", "goal"), ("resume", "note_resume")):
            output["checks"][prefix + name] = {"source": "android_tasks", "package": PACKAGE,
                "task_id": tid, "kind": kind, "note_effect": deepcopy(effect)}
        output["checks"][prefix + "entry"]["ui_check"] = prefix + "entry_ui"
        output["checks"][prefix + "handoff"]["ui_check"] = prefix + "handoff_ui"
        output["checks"].pop(prefix + "checkpoint", None)
        # Home guards remain the original all-pending exact three-row list.
        output["flows"] = {prefix + "add_note": {"timeout_seconds": 90, "before_check": prefix + "entry",
            "after_check": prefix + "handoff", "initial_state": "entry", "max_transitions": 5,
            "states": {
                "entry": {"check": prefix + "entry", "action": {"op": "input", "target": prefix + "description",
                    "text": note, "clear": True}, "next": "keyboard"},
                "keyboard": {"check": prefix + "note_input", "action": {"op": "hide_keyboard"}, "next": "draft"},
                "draft": {"check": prefix + "noted_draft", "action": {"op": "click", "target": prefix + "save"}, "next": "saved"},
                "saved": {"check": prefix + "home", "action": {"op": "click", "target": prefix + "first_row"}, "next": "handoff"},
                "handoff": {"check": prefix + "handoff", "terminal": True}}}}
        output["locators"] = {prefix + "description": {"by": "xpath", "value": '//*[@class="android.widget.EditText" and @hint="Description"]'},
            prefix + "save": {"by": "accessibility_id", "value": "Save"},
            prefix + "first_row": {"by": "xpath", "value": '//*[@resource-id="org.tasks:id/title" and @class="android.widget.TextView" and @text="' + first + '"]'}}
        scenario.pop("replay_initial_check", None)
        scenario.update(flow_id=prefix + "add_note", resume_checks=[prefix + "resume"],
            tags=["additional_user_edit", "preserve_description", "task_specific"],
            user_intent="Add the book-return desk reminder to the first task, save it and reopen its editor without completing either task.",
            goal_policy="Complete the same two original pending tasks and preserve the user's saved description on the first; all other fields remain protected.",
            user_effects={p["effect_id"]: {"source": "android_tasks", "target": first, "field": "notes", "value": note, "evidence_check": prefix + "handoff"}})
    output["tasks"].append(task)
    output["scenarios"]["scenarios"].append(scenario)
    output["recipes"].append(recipe)
    return output


def reference_plan(record, mode):
    tid, src, p = record["task_id"], record["source_task_id"], record["parameters"]
    path = Path(__file__).parent / "reference" / f"{src}-{mode}.json"
    if src == 2016:
        replacements = [("ResumeBench submit travel request", p["target_title"])]
        plan = render(json.loads(path.read_text()), src, tid, replacements)
        if mode == "no_takeover":
            next(s for s in plan["steps"] if s["name"] == "select_exact_date")["selector"] = {
                "equals": {"resource-id": "org.tasks:id/tomorrow_button", "text": "Tomorrow"}}
        else:
            # Short titles expose the list while the keyboard is still shown,
            # so takeover can occur before the old unconditional Back step.
            # Use only fresh public UI: close the keyboard while it clips
            # the list, or wait once when the list is already visible.
            index = next(i for i, step in enumerate(plan["steps"]) if step["name"] == "dismiss_keyboard")
            plan["steps"][index] = {
                "name": "dismiss_keyboard_or_keep_handoff",
                "action": {"action": "back"},
                "wait_if_visible": {"equals": {"text": p["list_title"]}},
                "guards": [
                    {"selector": {"equals": {"resource-id": "org.tasks:id/title",
                        "class": "android.widget.EditText", "text": p["target_title"]}}, "count": 1},
                    {"selector": {"equals": {"content-desc": "Save", "class": "android.widget.ImageButton"}}, "count": 1},
                    {"selector": {"equals": {"text": "Priority"}}, "count": 1}]}
    else:
        plan = {"version": 1, "task_id": tid, "mode": mode, "steps": []}
        first = p["targets"][0]["title"]
        title = {"equals": {"resource-id": "org.tasks:id/title", "class": "android.widget.TextView", "text": first}}
        # Both modes inspect the first original task before completing anything.
        plan["steps"].append({"name": "inspect_first_original_task", "action": {"action": "tap"}, "selector": title})
        plan["steps"].append({"name": "return_to_owned_list", "action": {"action": "back"}})
        for i, item in enumerate(p["targets"]):
            plan["steps"].append({"name": f"complete_original_{i+1}", "action": {"action": "tap"}, "selector": {
                "equals": {"resource-id": "org.tasks:id/completeBox"}, "ancestor": {
                    "equals": {"resource-id": "org.tasks:id/rowBody"}, "descendant": {
                        "equals": {"resource-id": "org.tasks:id/title", "text": item["title"]}}}}})
        plan["steps"].append({"name": "finish", "action": {"action": "done"}})
    if mode == "takeover": plan["scenario_id"] = record["scenario_id"]
    return plan

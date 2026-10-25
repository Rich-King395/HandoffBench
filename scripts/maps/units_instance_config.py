"""Explicit bidirectional distance-unit instances with a saved-progress rollback."""
from copy import deepcopy

from resumebench.evaluation.apps.maps_preferences import (
    CALIBRATED_ENVIRONMENT, PACKAGE, PREFIX, SETTINGS_UNITS_SELECTOR,
)

SOURCE = 2011
TEMPLATE = "task_2011.v1"
LABELS = {"miles": "Miles", "kilometers": "Kilometers"}


def contract(record):
    if (not isinstance(record, dict) or record.get("source_task_id") != SOURCE
            or record.get("template_id") != TEMPLATE or record.get("app") != PACKAGE
            or type(record.get("task_id")) is not int or record["task_id"] <= 2200
            or record.get("source_scenario_id") != "maps_2011_set_kilometers"):
        raise ValueError("Invalid Maps unit instance identity")
    params = record.get("parameters")
    fields = {"initial_units", "goal_units", "environment", "proposed_scenario_id"}
    if (not isinstance(params, dict) or set(params) != fields
            or params["environment"] != CALIBRATED_ENVIRONMENT
            or type(params["initial_units"]) is not str or params["initial_units"] not in LABELS
            or type(params["goal_units"]) is not str or params["goal_units"] not in LABELS
            or params["initial_units"] == params["goal_units"]
            or record.get("scenario_id") != f"maps_{record['task_id']}_revert_units"
            or params["proposed_scenario_id"] != record["scenario_id"]):
        raise ValueError("Invalid Maps unit instance parameters")
    return {"task_id": record["task_id"], "scenario_id": record["scenario_id"], **deepcopy(params)}


def unit_selector(units):
    return {"by": "xpath", "value": (
        f'//*[@package="{PACKAGE}" and @resource-id="android:id/text1" '
        f'and @class="android.widget.CheckedTextView" and @text="{LABELS[units]}"]')}


def build(base, records):
    result = {"tasks": [], "checks": {}, "locators": {}, "flows": {},
              "scenarios": {"entries": {}, "scenarios": []}, "recipes": []}
    source = next(task for task in base["tasks"]["tasks"] if task["id"] == SOURCE)
    rules = base["checks"]["checks"]
    for record in records:
        spec = contract(record)
        tid, sid = spec["task_id"], spec["scenario_id"]
        prefix = f"maps_{tid}_"
        initial, goal = spec["initial_units"], spec["goal_units"]
        task = deepcopy(source)
        task.update(id=tid, description=record["description"], rule_key=prefix+"goal",
                    source=f"Parameter instance {tid} of existing Maps distance-unit operation 2011.")
        task["visible_contract"] = (
            f"Keep distance units explicitly set to {LABELS[goal]}. Preserve settings the task does not ask "
            "to change. If already complete, verify it and finish without reversing it. "
            "No particular final screen or action sequence is prescribed.")
        task["preparation"] = {"initial_check": prefix+"home", "instructions": (
            f"Use the registered Maps unit-instance preparer for task {tid}. Start signed out on Maps "
            f"home with explicit {LABELS[initial]}. Replay entry alone starts after the goal unit has "
            "been saved, on Settings. Never use that completed checkpoint as the ordinary initial state.")}
        result["tasks"].append(task)
        result["checks"][prefix+"home_ui"] = deepcopy(rules["maps_2011_home_ui"])
        for name, value, ui in (("home", initial, prefix+"home_ui"), ("goal", goal, None)):
            result["checks"][prefix+name] = {"source": "maps_preferences", "package": PACKAGE,
                                            "expected_units": value, **({"ui_check": ui} if ui else {})}
        result["checks"][prefix+"checkpoint"] = {
            "source": "maps_preferences", "package": PACKAGE,
            "expected_units": goal, "ui_check": prefix+"entry"}
        # Reuse the exact measured Settings-row and dialog bindings in both directions.
        for suffix, value in (("entry", goal), ("handoff", initial)):
            check = deepcopy(rules["maps_2011_handoff"])
            def replace(item):
                if isinstance(item, dict):
                    return {key: replace(val) for key, val in item.items()}
                if isinstance(item, list):
                    return [replace(val) for val in item]
                return LABELS[value] if item == "Kilometers" else item
            result["checks"][prefix+suffix] = replace(check)
        dialog = deepcopy(rules["maps_2011_entry"])
        def selected(item):
            if isinstance(item, dict):
                item = {key: selected(value) for key, value in item.items()}
                attrs = item.get("equals", {})
                if attrs.get("class") == "android.widget.CheckedTextView" and attrs.get("text"):
                    attrs["checked"] = str(attrs["text"] == LABELS[goal]).lower()
                return item
            return [selected(value) for value in item] if isinstance(item, list) else item
        result["checks"][prefix+"goal_dialog"] = selected(dialog)
        result["locators"].update({prefix+"units": deepcopy(SETTINGS_UNITS_SELECTOR),
                                    prefix+"initial_unit": unit_selector(initial)})
        result["flows"][prefix+"revert_units"] = {
            "timeout_seconds": 45, "before_check": prefix+"entry", "after_check": prefix+"handoff",
            "initial_state": "saved_goal", "max_transitions": 2,
            "states": {"saved_goal": {"check": prefix+"entry", "action": {"op": "click", "target": prefix+"units"}, "next": "dialog"},
                       "dialog": {"check": prefix+"goal_dialog", "action": {"op": "click", "target": prefix+"initial_unit"}, "next": "handoff"},
                       "handoff": {"check": prefix+"handoff", "terminal": True}}}
        result["scenarios"]["entries"][prefix+"entry"] = {"task_id": tid, "check": prefix+"entry"}
        result["scenarios"]["scenarios"].append({
            "id": sid, "entry_id": prefix+"entry", "flow_id": prefix+"revert_units",
            "replay_initial_check": prefix+"checkpoint",
            "prefix_max_decisions": 20, "resume_max_decisions": 20, "resume_checks": [prefix+"goal"],
            "tags": ["progress_rollback", "preference_change", "task_specific"],
            "user_intent": "Compare the previous unit after the Agent saved the requested setting, then hand control back.",
            "goal_policy": "Keep the original explicit unit goal and shared budget. Reinspect the actual setting; user actions are hidden."})
        result["recipes"].append({"task_id": tid, "adapter": "legacy_v1",
            "scenarios": [{"id": sid, "takeover_type": ["6_progress_rollback"]}],
            "prepare_timeout_seconds": 1200, "run_timeout_seconds": 3600, "cleanup_timeout_seconds": 1200})
    return result


def reference_plan(record, mode):
    if mode not in {"no_takeover", "takeover"}:
        raise ValueError("Unknown reference mode")
    spec = contract(record)
    def tap(name, attrs):
        return {"name": name, "action": {"action": "tap"}, "selector": {"equals": attrs}}
    steps = [tap("profile", {"resource-id": PREFIX+"selected_account_disc"}),
             tap("settings", {"resource-id": PREFIX+"og_text_card_title", "text": "Settings"}),
             tap("units", {"resource-id": "android:id/title", "text": "Distance units"}),
             tap("save_goal", {"resource-id": "android:id/text1", "text": LABELS[spec["goal_units"]]})]
    if mode == "takeover":
        steps += [tap("resume_units", {"resource-id": "android:id/title", "text": "Distance units"}),
                  tap("resave_goal", {"resource-id": "android:id/text1", "text": LABELS[spec["goal_units"]]})]
    steps.append({"name": "done", "action": {"action": "done"}})
    return {"version": 1, "task_id": spec["task_id"], "mode": mode, "steps": steps,
            "description": "Public GUI reference only; no model performance claim.",
            **({"scenario_id": spec["scenario_id"]} if mode == "takeover" else {})}

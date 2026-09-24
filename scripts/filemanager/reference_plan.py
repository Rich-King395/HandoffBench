"""Public-UI reference paths for declared rename-file instances."""
from scripts.file_fixture import instance_file_spec


def build(record, mode):
    instance_file_spec(record, source_task_id=2015)
    if mode not in {"no_takeover", "takeover"}:
        raise ValueError("Reference mode must be no_takeover or takeover")
    task_id, p = record["task_id"], record["parameters"]
    package = record["app"]

    def selector(suffix, **attributes):
        return {"equals": {"package": package, "resource-id": package + ":id/" + suffix, **attributes}}

    def guard(suffix, count=1, **attributes):
        return {"selector": selector(suffix, **attributes), "count": count}

    steps = [{"name": "open_instance_directory", "action": {"action": "tap"},
              "selector": selector("item_name", text=str(task_id))}]
    if mode == "no_takeover":
        select_all = {"equals": {"resource-id": "android:id/floating_toolbar_menu_item_text", "text": "Select all"}}
        steps.extend([
            {"name": "select_original_file", "action": {"action": "long_press", "duration_ms": 600},
             "selector": selector("item_name", text=p["source_filename"])},
            {"name": "open_rename_dialog", "action": {"action": "tap"},
             "selector": selector("cab_rename", **{"content-desc": "Rename"})},
            {"name": "select_basename_word", "action": {"action": "long_press", "duration_ms": 1000},
             "selector": selector("rename_item_name", text=p["source_basename"])},
            {"name": "select_entire_basename", "action": {"action": "tap"}, "selector": select_all},
            {"name": "replace_selected_basename", "action": {"action": "text", "input_text": p["target_basename"]},
             "guards": [guard("rename_item_name", text=p["source_basename"]),
                        {"selector": {"equals": {"resource-id": "android:id/floating_toolbar_menu_item_text", "text": "Cut"}}, "count": 1}]},
            {"name": "save_rename", "action": {"action": "tap"},
             "selector": {"equals": {"resource-id": "android:id/button1", "text": "OK"}},
             "guards": [guard("rename_item_name", text=p["target_basename"]),
                        guard("rename_item_extension", text=p["extension"])]},
        ])
    steps.append({"name": "recognize_completed_rename", "action": {"action": "done"},
                  "guards": [guard("item_name", text=p["target_filename"]),
                             guard("item_name", text=p["source_filename"], count=0),
                             guard("item_name", text=p["protected_filename"]),
                             guard("breadcrumb_text", text=str(task_id)),
                             guard("action_mode_bar", count=0)]})
    result = {"version": 1, "task_id": task_id, "mode": mode, "steps": steps,
              "include_system_windows": True,
              "description": "Deterministic public-UI engineering reference; not model evaluation."}
    if mode == "takeover":
        result["scenario_id"] = record["scenario_id"]
    return result

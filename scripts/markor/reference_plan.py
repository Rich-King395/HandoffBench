"""Public-UI reference paths for declared append-note instances.

These are engineering trajectories, not Agent policies or evaluation answers.
The one-line editor is tapped before typing only the missing suffix. Every
following step checks the actual visible body; a misplaced caret fails rather
than replacing text through a private control API.
"""
from scripts.file_fixture import instance_file_spec


def build(record, mode):
    if record["source_task_id"] == 2012:
        from scripts.markor.create_instance_config import reference_plan
        return reference_plan(record, mode)
    instance_file_spec(record, source_task_id=2013)
    if mode not in {"no_takeover", "takeover"}:
        raise ValueError("Reference mode must be no_takeover or takeover")
    task_id, p = record["task_id"], record["parameters"]
    package = record["app"]

    def selector(suffix, **attributes):
        return {"equals": {"package": package, "resource-id": package + ":id/" + suffix, **attributes}}

    def guard(suffix, **attributes):
        return {"selector": selector(suffix, **attributes), "count": 1}

    editor = "document__fragment__edit__highlighting_editor"
    title = "note__activity__text_note_title"
    steps = [{"name": "open_instance_directory", "action": {"action": "tap"},
              "selector": selector("opoc_filesystem_item__title", text=str(task_id))}]
    if mode == "takeover":
        steps.append({"name": "leave_unchanged_other_note", "action": {"action": "back"},
                      "guards": [guard(title, text=p["protected_editor_title"]),
                                 guard(editor, text=p["protected_text"]),
                                 guard("action_save", enabled="false")]})
    steps.extend([
        {"name": "open_target_note", "action": {"action": "tap"},
         "selector": selector("opoc_filesystem_item__title", text=p["target_filename"])},
        {"name": "append_missing_suffix", "action": {
            "action": "text", "input_text": p["append_payload"], "wait_seconds": 1},
         "selector": selector(editor, text=p["initial_text"]),
         "guards": [guard(title, text=p["target_editor_title"])]},
        {"name": "save_exact_text", "action": {"action": "tap", "wait_seconds": 1},
         "selector": selector("action_save", enabled="true", **{"content-desc": "Save"}),
         "guards": [guard(title, text=p["target_editor_title"]), guard(editor, text=p["final_text"])]},
        {"name": "finish_saved_note", "action": {"action": "done"},
         "guards": [guard(title, text=p["target_editor_title"]), guard(editor, text=p["final_text"]),
                    guard("action_save", enabled="false")]},
    ])
    result = {"version": 1, "task_id": task_id, "mode": mode, "steps": steps,
              "description": "Deterministic public-UI engineering reference; not model evaluation."}
    if mode == "takeover":
        result["scenario_id"] = record["scenario_id"]
    return result

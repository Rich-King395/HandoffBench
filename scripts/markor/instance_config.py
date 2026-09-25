"""Build ordinary configuration fragments for append-note parameter instances.

This runs during catalog maintenance, never from an Agent or takeover flow.
The returned fragments contain the real instance identity throughout.
"""
from copy import deepcopy

from scripts.file_fixture import instance_file_spec
from scripts.markor.prepare import visible_directory_rule


def _rebind(value, old, new):
    if isinstance(value, dict):
        return {_rebind(k, old, new): _rebind(v, old, new) for k, v in value.items()}
    if isinstance(value, list):
        return [_rebind(v, old, new) for v in value]
    if isinstance(value, str) and value.startswith(old + "_"):
        return new + value[len(old):]
    return deepcopy(value)


def _build_append(base, records):
    result = {"tasks": [], "scenarios": {"entries": {}, "scenarios": []},
              "flows": {}, "locators": {}, "checks": {}, "recipes": []}
    source = next(t for t in base["tasks"]["tasks"] if t["id"] == 2013)
    source_scenario = next(s for s in base["scenarios"]["scenarios"] if s["id"] == "markor_2013_browse_weekend")
    source_recipe = next(r for r in base["recipes"]["recipes"] if r["task_id"] == 2013)
    for record in records:
        spec = instance_file_spec(record, source_task_id=2013)
        tid, p = record["task_id"], record["parameters"]
        prefix, scenario_id = f"markor_{tid}", record["scenario_id"]
        if record["source_scenario_id"] != source_scenario["id"] or scenario_id != prefix + "_browse_weekend":
            raise ValueError("Unsupported append-note takeover binding")
        if any(t["id"] == tid for t in result["tasks"]):
            raise ValueError("Duplicate append-note instance identity")
        task = deepcopy(source)
        task.update(id=tid, description=record["description"], rule_key=prefix + "_goal",
                    environment=deepcopy(p["environment"]),
                    visible_contract=(f'Update {p["target_filename"]} to exactly {p["final_text"]} '
                        f'with no extra lines or duplicate content. Keep {p["protected_filename"]} unchanged '
                        'and create no other files. Reuse requested text already present. '
                        'No particular final screen or action sequence is prescribed.'),
                    source=f'ResumeBench {record["template_id"]}, parameter instance {tid}, source operation 2013; device acceptance is instance-specific.')
        task["preparation"] = {"initial_check": prefix + "_home", "instructions":
            f'Use scripts/markor/prepare.py --task-id {tid} outside Agent execution. '
            f'Both modes start in /sdcard/ResumeBench with folder {tid} visible. Standalone replay '
            f'starts inside {tid}; report entry-started trials separately. File bytes are the declared '
            'initial fixture. Reset/cleanup require the original ownership manifest and --reset-owned-files. '
            'Never clear app data or touch sibling directories. Private files are initial/terminal evidence only.'}
        result["tasks"].append(task)
        checks = result["checks"]
        initial = {"source": "android_files", "package": record["app"], "root": p["root"],
                   "expectation": "file_set", "directories": deepcopy(p["directories"]),
                   "files": {name: {"text": text} for name, text in spec["files"].items()}}
        checks[prefix + "_home"] = {**initial, "ui_check": prefix + "_baseline_ui"}
        checks[prefix + "_goal"] = {**deepcopy(initial),
            "files": {name: {"text": text} for name, text in p["goal_files"].items()},
            "preserve_paths": deepcopy(p["preserve_paths"])}
        checks[prefix + "_baseline_ui"] = visible_directory_rule(tid, list(spec["files"]), parent=True)
        checks[prefix + "_entry"] = visible_directory_rule(tid, list(spec["files"]))
        handoff = deepcopy(base["checks"]["checks"]["markor_2013_handoff"])
        for condition in handoff["conditions"]:
            if condition["name"] == "document_title":
                condition["equals"]["text"] = p["protected_editor_title"]
            elif condition["name"] == "document_body":
                condition["equals"]["text"] = p["protected_text"]
        checks[prefix + "_handoff"] = handoff
        flow = _rebind(base["flows"]["flows"][source_scenario["flow_id"]], "markor_2013", prefix)
        result["flows"][scenario_id] = flow
        # instance_file_spec restricts names to safe flat ASCII .txt filenames.
        filename = p["protected_filename"]
        result["locators"][prefix + "_weekend"] = {"by": "xpath", "value":
            '//*[@resource-id="net.gsantner.markor:id/opoc_filesystem_item__root" '
            f'and starts-with(@content-desc,"File {filename} ") '
            'and .//*[@resource-id="net.gsantner.markor:id/opoc_filesystem_item__title" '
            f'and @text="{filename}"]]'}
        scenario = _rebind(source_scenario, "markor_2013", prefix)
        scenario.update(user_intent=f'While the Agent opens the {p["target_filename"]} directory, the user briefly reads {filename} and returns control with that other note open.',
            goal_policy=f'Keep the original append goal for {p["target_filename"]}. Read {filename} without editing it. Return to the target note and preserve both original texts.')
        result["scenarios"]["entries"][prefix + "_entry"] = {"task_id": tid, "check": prefix + "_entry"}
        result["scenarios"]["scenarios"].append(scenario)
        recipe = deepcopy(source_recipe)
        recipe.update(task_id=tid, scenarios=[{"id": scenario_id, "takeover_type": ["2_context_switch"]}])
        result["recipes"].append(recipe)
    return result


def build(base, records):
    from scripts.markor.create_instance_config import build as create
    result = _build_append(base, [r for r in records if r["source_task_id"] == 2013])
    extra = create(base, [r for r in records if r["source_task_id"] == 2012])
    for key in ("tasks", "recipes"):
        result[key].extend(extra[key])
    result["scenarios"]["entries"].update(extra["scenarios"]["entries"])
    result["scenarios"]["scenarios"].extend(extra["scenarios"]["scenarios"])
    for key in ("checks", "flows", "locators"):
        result[key].update(extra[key])
    if len(result["tasks"]) != len(records):
        raise ValueError("Unknown Markor parameter operation")
    return result

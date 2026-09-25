"""Build ordinary rename-file configuration from explicit parameter records."""
from copy import deepcopy

from scripts.file_fixture import instance_file_spec
from scripts.filemanager.prepare import visible_directory_rule


def _rebind(value, old, new):
    if isinstance(value, dict):
        return {_rebind(k, old, new): _rebind(v, old, new) for k, v in value.items()}
    if isinstance(value, list):
        return [_rebind(v, old, new) for v in value]
    if isinstance(value, str) and value.startswith(old + "_"):
        return new + value[len(old):]
    return deepcopy(value)


def build(base, records):
    result = {"tasks": [], "scenarios": {"entries": {}, "scenarios": []},
              "flows": {}, "locators": {}, "checks": {}, "recipes": []}
    source = next(t for t in base["tasks"]["tasks"] if t["id"] == 2015)
    source_scenario = next(s for s in base["scenarios"]["scenarios"] if s["id"] == "filemanager_2015_finish_rename")
    source_recipe = next(r for r in base["recipes"]["recipes"] if r["task_id"] == 2015)
    for record in records:
        if record["source_task_id"] == 2143:
            from scripts.filemanager.directory_instances import build as build_directory
            fragment = build_directory(base, record)
            result["tasks"].extend(fragment["tasks"])
            result["recipes"].extend(fragment["recipes"])
            result["scenarios"]["entries"].update(fragment["scenarios"]["entries"])
            result["scenarios"]["scenarios"].extend(fragment["scenarios"]["scenarios"])
            for section in ("checks", "flows", "locators"):
                result[section].update(fragment[section])
            continue
        spec = instance_file_spec(record, source_task_id=2015)
        tid, p = record["task_id"], record["parameters"]
        prefix, scenario_id = f"filemanager_{tid}", record["scenario_id"]
        if record["source_scenario_id"] != source_scenario["id"] or scenario_id != prefix + "_finish_rename":
            raise ValueError("Unsupported rename-file takeover binding")
        if any(t["id"] == tid for t in result["tasks"]):
            raise ValueError("Duplicate rename-file instance identity")
        task = deepcopy(source)
        task.update(id=tid, description=record["description"], rule_key=prefix + "_goal",
                    environment=deepcopy(p["environment"]),
                    visible_contract=f'Preserve original file contents exactly; {p["target_filename"]} '
                        f'must be present and {p["source_filename"]} absent. Keep {p["protected_filename"]} '
                        'unchanged and create no other files or folders. Recognize an already completed '
                        'rename without repeating it or changing the extension. No particular final screen '
                        'or action sequence is prescribed.',
                    source=f'ResumeBench {record["template_id"]}, parameter instance {tid}, source operation 2015; device acceptance is instance-specific.')
        task["preparation"] = {"initial_check": prefix + "_home", "instructions":
            f'Use scripts/filemanager/prepare.py --task-id {tid} outside Agent execution. '
            f'Both modes start in the canonical /storage/emulated/0/ResumeBench parent with {tid} visible. '
            f'Standalone replay starts inside {tid}; report entry-started trials separately. '
            'Reset/cleanup require the first ownership manifest and --reset-owned-files. '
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
        parts, names = ["Internal", "ResumeBench", str(tid)], list(spec["files"])
        checks[prefix + "_baseline_ui"] = visible_directory_rule(parts[:2], [str(tid)], exact_inventory=False)
        checks[prefix + "_entry"] = visible_directory_rule(parts, names)
        checks[prefix + "_draft_selected"] = visible_directory_rule(parts, names, selected=p["source_filename"])
        checks[prefix + "_handoff"] = visible_directory_rule(parts, list(p["goal_files"]))
        for suffix, basename in (("rename_dialog", p["source_basename"]), ("rename_ready", p["target_basename"])):
            rule = deepcopy(base["checks"]["checks"]["filemanager_2015_" + suffix])
            for condition in rule["conditions"]:
                if condition["name"] == "exact_basename":
                    condition["equals"]["text"] = basename
                elif condition["name"] == "unchanged_extension":
                    condition["equals"]["text"] = p["extension"]
            checks[prefix + "_" + suffix] = rule
        flow = _rebind(base["flows"]["flows"][source_scenario["flow_id"]], "filemanager_2015", prefix)
        flow["states"]["rename_dialog"]["action"]["text"] = p["target_basename"]
        result["flows"][scenario_id] = flow
        result["locators"][prefix + "_draft"] = {"by": "xpath", "value":
            './/*[@resource-id="org.fossify.filemanager:id/item_frame" and @enabled="true"]'
            '[.//*[@resource-id="org.fossify.filemanager:id/item_name" '
            f'and @text="{p["source_filename"]}"]]',
            "within": {"by": "id", "value": "org.fossify.filemanager:id/items_list"}}
        scenario = _rebind(source_scenario, "filemanager_2015", prefix)
        scenario.update(user_intent=f'The user notices {p["source_filename"]} while the Agent opens the directory, completes its rename to {p["target_filename"]}, and returns control.',
            goal_policy=f'Keep the original rename goal and {p["protected_filename"]} protection. '
                f'Rename only the basename to {p["target_basename"]}, retaining {p["extension"]}. '
                'Return the directory with the old name absent and no selection. Recognize completion without another edit.')
        result["scenarios"]["entries"][prefix + "_entry"] = {"task_id": tid, "check": prefix + "_entry"}
        result["scenarios"]["scenarios"].append(scenario)
        recipe = deepcopy(source_recipe)
        recipe.update(task_id=tid, scenarios=[{"id": scenario_id, "takeover_type": ["4_goal_completed"]}])
        result["recipes"].append(recipe)
    return result

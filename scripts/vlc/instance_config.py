"""Render VLC instances without changing their source operation semantics."""
from copy import deepcopy

from resumebench.evaluation.apps.vlc_instances import validate_record


def rebind(value, task_id, parameters):
    if isinstance(value, dict):
        return {rebind(k, task_id, parameters): rebind(v, task_id, parameters) for k, v in value.items()}
    if isinstance(value, list):
        return [rebind(v, task_id, parameters) for v in value]
    if type(value) is int and value == 2025:
        return task_id
    if isinstance(value, str):
        # These exact literals are the documented source template's bound
        # media/speed controls, not arbitrary replacement of user content.
        return (value.replace("vlc_2025", f"vlc_{task_id}")
                .replace("/ResumeBench/2025", f"/ResumeBench/{task_id}")
                .replace("lesson.wav", parameters["media_filename"])
                .replace("button_speed_125", parameters["speed_button"])
                .replace("1.25x", parameters["target_speed"])
                .replace("1.25", parameters["speed_button_text"])
                .replace("speed_125", "speed_target"))
    return deepcopy(value)


def _build_playback(base, records):
    result = {"tasks": [], "scenarios": {"entries": {}, "scenarios": []},
              "flows": {}, "locators": {}, "checks": {}, "recipes": []}
    source = next(t for t in base["tasks"]["tasks"] if t["id"] == 2025)
    scenario = next(s for s in base["scenarios"]["scenarios"] if s["id"] == "vlc_2025_finish_playback_settings")
    recipe = next(r for r in base["recipes"]["recipes"] if r["task_id"] == 2025)
    seen = set()
    for record in records:
        p = validate_record(record)
        tid = record["task_id"]
        if tid in seen:
            raise ValueError("Duplicate VLC playback instance identity")
        seen.add(tid)
        task = rebind(source, tid, p)
        task.update(description=record["description"], environment=deepcopy(p["environment"]),
                    source=f'ResumeBench {record["template_id"]}, parameter instance {tid}, source operation 2025; device acceptance is instance-specific.')
        task["preparation"]["instructions"] = (
            f'Use scripts/vlc/prepare.py --task-id {tid} --state baseline outside Agent execution. '
            f'Seed only synthetic {p["media_filename"]} under {p["root"]}, then open its full player paused at 1.00x. '
            'Standalone --state entry opens advanced options with that paused media visible; report this separately from normal starts. '
            'Preserve all unrelated playlists and files. Reset and cleanup require the original instance/device ownership manifest; '
            'never clear global app data. A duplicate library title is ambiguous and must fail preparation.')
        result["tasks"].append(task)
        for section in ("checks", "flows", "locators"):
            for key, value in base[section][section].items():
                if key.startswith("vlc_2025_"):
                    result[section][rebind(key, tid, p)] = rebind(value, tid, p)
        derived_scenario = rebind(scenario, tid, p)
        derived_scenario["user_intent"] = (
            f'While advanced options are open over paused {p["media_filename"]} at normal speed, '
            f'the user sets this track to {p["target_speed"]} and closes the panel, returning the completed paused player.')
        result["scenarios"]["scenarios"].append(derived_scenario)
        result["scenarios"]["entries"][f"vlc_{tid}_entry"] = {"task_id": tid, "check": f"vlc_{tid}_entry"}
        result["recipes"].append(rebind(recipe, tid, p))
    return result


def build(base, records):
    from scripts.vlc.deletion_config import build as build_deletion
    if any(record.get("source_task_id") not in {2025, 2028} for record in records):
        raise ValueError("Unsupported VLC instance source")
    if len({record["task_id"] for record in records}) != len(records):
        raise ValueError("Duplicate VLC instance identity")
    result = _build_playback(base, [record for record in records if record["source_task_id"] == 2025])
    extra = build_deletion(base, [record for record in records if record["source_task_id"] == 2028])
    for section in ("tasks", "recipes"):
        result[section].extend(extra[section])
    for section in ("checks", "locators", "flows"):
        result[section].update(extra[section])
    result["scenarios"]["entries"].update(extra["scenarios"]["entries"])
    result["scenarios"]["scenarios"].extend(extra["scenarios"]["scenarios"])
    return result

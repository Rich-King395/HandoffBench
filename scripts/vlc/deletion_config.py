"""Render playlist deletion instances and reuse the calibrated 2028 references."""
from copy import deepcopy
import json
from pathlib import Path
import re

from resumebench.schemas.vlc import ENVIRONMENT, PACKAGE, SOURCE_SCENARIO_ID, TEMPLATE_ID, validate_record


def instance_records():
    records = []
    for tid, title, members, keep, frequencies in (
            (2138, "Old Commute", ["commute_a_news.wav", "commute_b_music.wav"], "commute_a_news.wav", [330, 440]),
            (2139, "Old Evening", ["evening_a_piano.wav", "evening_b_rain.wav"], "evening_b_rain.wav", [440, 550])):
        scenario = f"vlc_{tid}_user_deletes_then_views_keep"
        protected = f"ResumeBench {tid} Keep"
        records.append({"task_id": tid, "source_task_id": 2028, "template_id": TEMPLATE_ID,
                        "app": PACKAGE, "scenario_id": scenario, "source_scenario_id": SOURCE_SCENARIO_ID,
                        "parameters": {"proposed_scenario_id": scenario, "root": f"/sdcard/ResumeBench/{tid}",
                                       "target_playlist": title, "keep_playlist": protected,
                                       "members": members, "keep_members": [keep], "frequencies_hz": frequencies,
                                       "duration_seconds": 120, "environment": deepcopy(ENVIRONMENT)},
                        "description": f"In VLC, delete the existing playlist {title}, containing {' and '.join(members)}. "
                                       f"Keep {protected} unchanged, including its shared {keep} member. Preserve every other "
                                       f"playlist with its original member order and all source files under /sdcard/ResumeBench/{tid}."})
    return records


def rebind(value, record):
    p = validate_record(record)
    tid = record["task_id"]
    replacements = {"ResumeBench 2028 Finished Lessons": p["target_playlist"],
                    "ResumeBench 2028 Keep": p["keep_playlist"], "vlc_2028_": f"vlc_{tid}_",
                    "/ResumeBench/2028": f"/ResumeBench/{tid}", "--task-id 2028": f"--task-id {tid}",
                    "rb2028_a.wav": p["members"][0], "rb2028_b.wav": p["members"][1]}
    pattern = "|".join(re.escape(key) for key in sorted(replacements, key=len, reverse=True))

    def transform(item):
        if isinstance(item, dict):
            return {transform(key): transform(child) for key, child in item.items()}
        if isinstance(item, list):
            return [transform(child) for child in item]
        if type(item) is int and item == 2028:
            return tid
        if isinstance(item, str):
            return re.sub(pattern, lambda match: replacements[match.group(0)], item)
        return deepcopy(item)
    return transform(value)


def build(base, records):
    result = {"tasks": [], "scenarios": {"entries": {}, "scenarios": []},
              "flows": {}, "locators": {}, "checks": {}, "recipes": []}
    seen = set()
    for record in records:
        p = validate_record(record)
        tid = record["task_id"]
        if tid in seen:
            raise ValueError("Duplicate VLC deletion instance identity")
        seen.add(tid)
        render = lambda value: rebind(value, record)
        task = render(next(row for row in base["tasks"]["tasks"] if row["id"] == 2028))
        task.update(description=record["description"], environment=deepcopy(p["environment"]),
                    source=f'ResumeBench {record["template_id"]}, parameter instance {tid}, source operation 2028; device acceptance is instance-specific.')
        task["preparation"]["instructions"] += " Use this instance's parameter-bound ownership manifest; preserve unrelated playlists and source media."
        result["tasks"].append(task)
        for section in ("checks", "flows", "locators"):
            result[section].update({render(key): render(value) for key, value in base[section][section].items()
                                   if key.startswith("vlc_2028_")})
        handoff = result["checks"][f"vlc_{tid}_handoff"]
        next(condition for condition in handoff["conditions"] if condition["name"] == "shared_media_preserved")["equals"]["text"] = p["keep_members"][0]
        scenario = render(next(row for row in base["scenarios"]["scenarios"] if row["id"] == SOURCE_SCENARIO_ID))
        scenario["user_intent"] = (f'The user confirms deletion of {p["target_playlist"]}, then opens {p["keep_playlist"]} '
                                   f'to inspect the preserved shared track {p["keep_members"][0]}. The requested deletion is complete.')
        result["scenarios"]["scenarios"].append(scenario)
        result["scenarios"]["entries"][f"vlc_{tid}_entry"] = render(base["scenarios"]["entries"]["vlc_2028_entry"])
        result["recipes"].append(render(next(row for row in base["recipes"]["recipes"] if row["task_id"] == 2028)))
    return result


def reference_plan_from_record(record, mode):
    if mode not in {"no_takeover", "takeover"}:
        raise ValueError("unsupported_vlc_reference_mode")
    source = json.loads((Path(__file__).with_name("reference") / f"2028-{mode}.json").read_text())
    return rebind(source, record)

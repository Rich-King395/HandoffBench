"""Build explicit PNG rename instances from the calibrated 2023 template."""
from scripts.gallery.fixtures import file_rule
SOURCE, APP = 2023, "gallery"


def replacements(task_id, params):
    return [("RB2023Rename", params["album"]), ("travel", params["source_basename"]),
            ("trip", params["destination_basename"]), ("2023", str(task_id))]


def instructions(task_id):
    return (f"Use scripts/gallery/prepare.py --task-id {task_id}, Gallery 1.13.1 and the pinned API31 environment. "
            "Seed only the declared synthetic PNGs with verified device-clock file mtimes; reset/clean require "
            "the original ownership manifest. Baseline is Main folders with filenames shown; preserve other albums. "
            "Standalone entry is the original Rename dialog and is not a normal initial state.")


def update_scenario(scenario, params):
    pass


def update_checks(checks, task_id, params):
    # Regenerate byte/pixel assertions, since the receipt instance deliberately
    # uses a different fixed synthetic asset from the source task.
    for kind in ("initial", "goal"):
        key = f"gallery_{task_id}_{kind}"
        old = checks[key]
        checks[key] = file_rule(task_id, goal=kind == "goal", ui_check=old.get("ui_check"))

from copy import deepcopy


def _replace(value, mapping, source, task_id):
    if isinstance(value, str):
        for old, new in mapping:
            value = value.replace(old, new)
        return value
    if type(value) is int:
        return task_id if value == source else value
    if isinstance(value, list):
        return [_replace(item, mapping, source, task_id) for item in value]
    if isinstance(value, dict):
        return {_replace(key, mapping, source, task_id): _replace(item, mapping, source, task_id)
                for key, item in value.items()}
    return deepcopy(value)


def build(base, records):
    result = {"tasks": [], "scenarios": {"entries": {}, "scenarios": []},
              "flows": {}, "locators": {}, "checks": {}, "recipes": []}
    for record in records:
        if record["source_task_id"] != SOURCE:
            raise ValueError("Wrong source template for instance builder")
        tid, params = record["task_id"], record["parameters"]
        mapping = replacements(tid, params)
        transform = lambda value: _replace(value, mapping, SOURCE, tid)
        task = transform(next(t for t in base["tasks"]["tasks"] if t["id"] == SOURCE))
        task["description"] = record["description"]
        task["source"] = f"Parameter instance {tid} of task {SOURCE}; individual device acceptance is recorded separately."
        task["preparation"]["instructions"] = instructions(tid)
        result["tasks"].append(task)
        scenario = deepcopy(next(s for s in base["scenarios"]["scenarios"] if s["id"] == record["source_scenario_id"]))
        scenario = transform(scenario)
        scenario["id"] = record["scenario_id"]
        update_scenario(scenario, params)
        result["scenarios"]["scenarios"].append(scenario)
        for key, value in base["scenarios"]["entries"].items():
            if value["task_id"] == SOURCE:
                result["scenarios"]["entries"][transform(key)] = transform(value)
        prefix = APP + "_" + str(SOURCE) + "_"
        for kind in ("flows", "locators", "checks"):
            for key, value in base[kind][kind].items():
                if key.startswith(prefix):
                    result[kind][transform(key)] = transform(value)
        update_checks(result["checks"], tid, params)
        result["recipes"].append(transform(next(r for r in base["recipes"]["recipes"] if r["task_id"] == SOURCE)))
    return result

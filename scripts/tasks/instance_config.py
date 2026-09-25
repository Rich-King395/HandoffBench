"""Build explicit completion instances without modifying shared configuration."""
SOURCE, APP = 2017, "tasks"


def replacements(task_id, params):
    return [("ResumeBench book airport transfer", params["targets"][0]["title"]),
            ("ResumeBench pack travel adapter", params["targets"][1]["title"]),
            ("ResumeBench renew passport", params["protected_task"]["title"]),
            ("ResumeBench 2017", params["list_title"]), ("2017", str(task_id))]


def instructions(task_id):
    return (f"Use scripts/tasks/prepare_tasks.py --task-id {task_id} to seed the exact owned local list "
            "with all three original objects pending and device-clock timestamps. Keep Priority grouping, "
            "Show completed, completed at bottom and all rows visible. Original ownership manifest binds "
            "native list/task/member identities; never clear app data. Standalone replay alone uses "
            "--state checkpoint to visibly complete both targets, followed by independent private and UI audit.")


def update_scenario(scenario, params):
    first, second = [p["title"] for p in params["targets"]]
    scenario["user_intent"] = (f"After both requested tasks are complete, accidentally reopen {first} "
                               "while reviewing the list, then return control with the original goal unchanged.")
    scenario["goal_policy"] = (f"Complete the original {first} again, leave {second} complete, and preserve "
                               f"{params['protected_task']['title']} pending and unchanged.")


def update_checks(checks, task_id, params):
    pass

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


def _legacy_build(base, records):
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


def build(base, records):
    from scripts.tasks.balance_instances import fragment
    special = [r for r in records if r["source_task_id"] == 2016 or r["parameters"].get("takeover_variant") == "additional_note"]
    result = _legacy_build(base, [r for r in records if r not in special])
    for record in special:
        part = fragment(base, record)
        for key in ("tasks", "recipes"):
            result[key].extend(part[key])
        for key in ("flows", "locators", "checks"):
            result[key].update(part[key])
        result["scenarios"]["entries"].update(part["scenarios"]["entries"])
        result["scenarios"]["scenarios"].extend(part["scenarios"]["scenarios"])
    return result

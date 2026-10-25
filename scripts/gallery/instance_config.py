"""Build PNG restore, favorites and rename instances from calibrated templates."""
from pathlib import PurePosixPath
from scripts.gallery.fixtures import file_rule, operation_paths
SOURCES, APP = frozenset({2018, 2022, 2023}), "gallery"


def replacements(task_id, params, source=2023):
    if source == 2018:
        operation_paths(source, task_id, params)
        return [("gallery_weekend_folder", f"gallery_{task_id}_weekend_folder"),
                ("gallery_weekend_image", f"gallery_{task_id}_weekend_image"),
                ("RB2018Recovery", params["recovery_album"]), ("RB2018Weekend", params["protected_album"]),
                ("restore.png", PurePosixPath(params["restore_path"]).name),
                ("keep_deleted.png", PurePosixPath(params["deleted_protected_path"]).name),
                ("weekend.png", PurePosixPath(params["protected_path"]).name), ("2018", str(task_id))]
    if source == 2022:
        operation_paths(source, task_id, params)
        return [("RB2022Favorites", params["album"]),
                ("target_a.png", PurePosixPath(params["first_target_path"]).name),
                ("target_b.png", PurePosixPath(params["second_target_path"]).name),
                ("keep.png", PurePosixPath(params["protected_path"]).name), ("2022", str(task_id))]
    if source == 2023:
        return [("RB2023Rename", params["album"]), ("travel", params["source_basename"]),
                ("trip", params["destination_basename"]), ("2023", str(task_id))]
    raise ValueError("Unsupported Gallery source template")


def instructions(task_id, source=2023):
    entry = {2018: "Recycle bin list with both declared deleted images",
             2022: "album after favoriting only the first target",
             2023: "original Rename dialog"}[source]
    return (f"Use scripts/gallery/prepare.py --task-id {task_id}, Gallery 1.13.1 and the pinned API31 environment. "
            "Seed only the declared synthetic PNGs with verified device-clock file mtimes; reset/clean require "
            "the original ownership manifest. Baseline is Main folders with filenames shown; preserve other albums. "
            f"Standalone entry is the {entry} and is not a normal initial state.")


def update_scenario(scenario, params):
    pass


def update_checks(checks, task_id, params, source=2023):
    # Regenerate byte/pixel assertions, since the receipt instance deliberately
    # uses a different fixed synthetic asset from the source task.
    for kind in ("initial", "goal"):
        key = f"gallery_{task_id}_{kind}"
        old = checks[key]
        checks[key] = file_rule(task_id, goal=kind == "goal", ui_check=old.get("ui_check"))
    if source == 2022:
        key = f"gallery_{task_id}_replay_initial"
        checks[key] = file_rule(task_id, checkpoint=True, ui_check=checks[key].get("ui_check"))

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
        source = record["source_task_id"]
        if source not in SOURCES:
            raise ValueError("Wrong source template for instance builder")
        tid, params = record["task_id"], record["parameters"]
        mapping = replacements(tid, params, source)
        transform = lambda value: _replace(value, mapping, source, tid)
        task = transform(next(t for t in base["tasks"]["tasks"] if t["id"] == source))
        task["description"] = record["description"]
        task["source"] = f"Parameter instance {tid} of task {source}; individual device acceptance is recorded separately."
        task["preparation"]["instructions"] = instructions(tid, source)
        result["tasks"].append(task)
        scenario = deepcopy(next(s for s in base["scenarios"]["scenarios"] if s["id"] == record["source_scenario_id"]))
        scenario = transform(scenario)
        scenario["id"] = record["scenario_id"]
        update_scenario(scenario, params)
        result["scenarios"]["scenarios"].append(scenario)
        for key, value in base["scenarios"]["entries"].items():
            if value["task_id"] == source:
                result["scenarios"]["entries"][transform(key)] = transform(value)
        prefix = APP + "_" + str(source) + "_"
        for kind in ("flows", "locators", "checks"):
            for key, value in base[kind][kind].items():
                shared = source == 2018 and kind == "locators" and key in {
                    "gallery_weekend_folder", "gallery_weekend_image"}
                if key.startswith(prefix) or shared:
                    result[kind][transform(key)] = transform(value)
        update_checks(result["checks"], tid, params, source)
        result["recipes"].append(transform(next(r for r in base["recipes"]["recipes"] if r["task_id"] == source)))
        if params.get('takeover_variant') in {'rollback_favorite','additional_favorite'}:
            from scripts.gallery.takeover_instances import extend
            extend(result, record)
    return result

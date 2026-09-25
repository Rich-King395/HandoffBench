"""Public instance numbers, independent of stable task and fixture identities.

The checked-in mapping is frozen in registry order. Never derive numbers from
a selected/custom suite: the same instance keeps its number in every subset.
"""

import json

from resumebench.paths import CONFIG_DIR


NUMBERING_PATH = CONFIG_DIR / "instance_ids.json"
NUMBERING_VERSION = 1


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate instance numbering key: {key}")
        result[key] = value
    return result


def _mapping():
    document = json.loads(NUMBERING_PATH.read_text(encoding="utf-8"), object_pairs_hook=_unique_pairs)
    if (not isinstance(document, dict) or set(document) != {"version", "instances"}
            or type(document["version"]) is not int or document["version"] != NUMBERING_VERSION
            or not isinstance(document["instances"], list) or not document["instances"]):
        raise ValueError("Invalid instance numbering registry")
    public, legacy = {}, {}
    for row in document["instances"]:
        if (not isinstance(row, dict) or set(row) != {"instance_id", "task_id"}
                or any(type(row[key]) is not int or row[key] <= 0 for key in ("instance_id", "task_id"))
                or row["instance_id"] in public or row["task_id"] in legacy):
            raise ValueError("Instance numbering must contain unique positive instance/task IDs")
        public[row["instance_id"]] = row["task_id"]
        legacy[row["task_id"]] = row["instance_id"]
    if set(public) != set(range(1, len(public) + 1)):
        raise ValueError("Public instance numbers must be consecutive from 1")
    return public, legacy


def instance_id(task_id):
    """Return the fixed public number, or None for an unregistered task ID."""
    if type(task_id) is not int:
        return None
    return _mapping()[1].get(task_id)


def resolve_task_ids(values, id_space="public"):
    """Resolve CLI numbers once; legacy IDs always require an explicit space."""
    if id_space not in {"public", "legacy"}:
        raise ValueError(f"Unknown task ID space: {id_space}")
    values = list(values)
    if any(type(value) is not int or value <= 0 for value in values):
        raise ValueError("Task/instance IDs must be positive integers")
    if id_space == "legacy":
        return values
    public, _ = _mapping()
    unknown = [value for value in values if value not in public]
    if unknown:
        raise ValueError(f"Unknown public instance ID(s): {unknown}; use 1–{len(public)}, "
                         "or --task-id-space legacy for internal task IDs")
    return [public[value] for value in values]


def resolve_task_id(value, id_space="public"):
    """Resolve one public instance number or explicit legacy task ID."""
    return resolve_task_ids([value], id_space)[0]


def numbering_metadata(task_id):
    """Freeze public identity in new results; unknown custom tasks stay legacy."""
    number = instance_id(task_id)
    return {"instance_id": number, "numbering_version": NUMBERING_VERSION} if number is not None else {}

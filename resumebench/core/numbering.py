"""Public instance numbers, independent of stable task and fixture identities.

The checked-in mapping is frozen in registry order. Never derive numbers from
a selected/custom suite: the same instance keeps its number in every subset.
"""

import json
from datetime import date
import re

from resumebench.paths import CONFIG_DIR


NUMBERING_PATH = CONFIG_DIR / "instance_ids.json"
RETIRED_PATH = CONFIG_DIR / "retired_instances.json"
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


def retired_instances():
    """Read the permanent retirement ledger, keyed by stable task identity.

    Numbering remains an append-only identity registry. Retirement never removes
    an old number or makes it available for another task.
    """
    document = json.loads(RETIRED_PATH.read_text(encoding="utf-8"), object_pairs_hook=_unique_pairs)
    if (not isinstance(document, dict) or set(document) != {"version", "instances"}
            or type(document["version"]) is not int or document["version"] != 1
            or not isinstance(document["instances"], list)):
        raise ValueError("Invalid retired instance registry")
    public, _ = _mapping()
    identity_fields = {"instance_id", "task_id", "source_instance_id", "source_task_id"}
    fields = identity_fields | {"scenario_id", "source_scenario_id", "template_id", "app",
                                "parameters_sha256", "retired_on", "reason"}
    result, scenarios = {}, set()
    for row in document["instances"]:
        if (not isinstance(row, dict) or set(row) != fields
                or any(type(row[key]) is not int or row[key] <= 0 for key in identity_fields)
                or any(not isinstance(row[key], str) or not row[key].strip()
                       for key in fields - identity_fields)
                or public.get(row["instance_id"]) != row["task_id"]
                or public.get(row["source_instance_id"]) != row["source_task_id"]
                or row["task_id"] == row["source_task_id"]
                or row["task_id"] in result or row["scenario_id"] in scenarios
                or not re.fullmatch(r"[0-9a-f]{64}", row["parameters_sha256"])):
            raise ValueError("Invalid retired instance identity or metadata")
        try:
            if date.fromisoformat(row["retired_on"]).isoformat() != row["retired_on"]:
                raise ValueError
        except ValueError as exc:
            raise ValueError("Invalid retired instance date") from exc
        result[row["task_id"]] = row
        scenarios.add(row["scenario_id"])
    return result


def is_retired_task(task_id):
    return type(task_id) is int and task_id in retired_instances()


def ensure_active_task_ids(values):
    """Reject new execution of retired stable identities, including old suites."""
    retired = retired_instances()
    selected = [retired[value] for value in values if value in retired]
    if selected:
        detail = "; ".join(f"public {row['instance_id']} / task {row['task_id']} "
                           f"(retired {row['retired_on']})" for row in selected)
        raise ValueError(f"Selected instance(s) are retired and cannot run: {detail}")


def resolve_task_ids(values, id_space="public", *, allow_retired=False):
    """Resolve selections; allow_retired is only for history or range bounds."""
    if id_space not in {"public", "legacy"}:
        raise ValueError(f"Unknown task ID space: {id_space}")
    values = list(values)
    if any(type(value) is not int or value <= 0 for value in values):
        raise ValueError("Task/instance IDs must be positive integers")
    if id_space == "public":
        public, _ = _mapping()
        unknown = [value for value in values if value not in public]
        if unknown:
            raise ValueError(f"Unknown public instance ID(s): {unknown}; use 1–{len(public)}, "
                             "or --task-id-space legacy for internal task IDs")
        values = [public[value] for value in values]
    if not allow_retired:
        ensure_active_task_ids(values)
    return values


def resolve_task_id(value, id_space="public", *, allow_retired=False):
    """Resolve one public instance number or explicit legacy task ID."""
    return resolve_task_ids([value], id_space, allow_retired=allow_retired)[0]


def numbering_metadata(task_id):
    """Freeze public identity in new results; unknown custom tasks stay legacy."""
    number = instance_id(task_id)
    return {"instance_id": number, "numbering_version": NUMBERING_VERSION} if number is not None else {}

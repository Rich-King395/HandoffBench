"""Private transactional evidence for Tasks.org 13.6.3 (database version 88).

All SQL identifiers, database path and projections are fixed by the pinned
schema. Hex framing preserves NULL, empty text, delimiters and Unicode without
SQLite JSON extensions. Evaluation never writes storage or exposes this data
to a GUI Agent. Fixture writes live separately under scripts/tasks/.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
import shlex
import subprocess
import time

from resumebench.paths import SCHEMA_DIR
from resumebench.core.instances import instances_for_source

SOURCE, PACKAGE = "android_tasks", "org.tasks"
DATABASE = "/data/data/org.tasks/databases/database"
SCOPE, CONSISTENCY = "tasks_business_inventory", "single_sqlite_read_transaction"
SCHEMA = json.loads((SCHEMA_DIR / "tasks_schema.json").read_text())
MAX_ROWS, MAX_OUTPUT = 1000, 2_000_000
TASKS = {
    2016: {"list": "ResumeBench 2016", "targets": ["ResumeBench submit travel request"],
           "keeper": "ResumeBench check travel policy"},
    2017: {"list": "ResumeBench 2017", "targets": ["ResumeBench book airport transfer", "ResumeBench pack travel adapter"],
           "keeper": "ResumeBench renew passport"},
    2020: {"list": "ResumeBench 2020", "targets": ["ResumeBench review travel briefing"],
           "keeper": "ResumeBench keep travel receipt", "initial_notes": "Read the draft briefing.",
           "goal_notes": "Review the final briefing with the travel team."},
    2021: {"list": "ResumeBench 2021 Inbox", "destination": "ResumeBench 2021 Trip",
           "targets": ["ResumeBench reserve airport shuttle"],
           "keeper": "ResumeBench check inbox policy", "destination_keeper": "ResumeBench keep hotel address"},
}
# Only explicitly bound instances inherit an operation; no numeric-range inference.
CREATION_TASK_IDS = frozenset({2016, *(r["task_id"] for r in instances_for_source(2016))})
for _record in instances_for_source(2016):
    _p = _record["parameters"]
    if (_p.get("due_offset_days") != 1 or type(_p.get("due_offset_days")) is not int
            or _p.get("timezone") != "Asia/Shanghai"
            or len({_p["target_title"], _p["protected_task"]["title"]}) != 2):
        raise ValueError("Unsupported Tasks creation instance")
    TASKS[_record["task_id"]] = {"list": _p["list_title"], "targets": [_p["target_title"]],
        "keeper": _p["protected_task"]["title"], "due_date_policy": "device_tomorrow"}
NOTE_TASK_IDS = frozenset(r["task_id"] for r in instances_for_source(2017)
    if r["parameters"].get("takeover_variant") == "additional_note")
COMPLETION_TASK_IDS = frozenset({2017, *(r["task_id"] for r in instances_for_source(2017))})
for _record in instances_for_source(2017):
    _params = _record["parameters"]
    _targets = [item["title"] for item in _params["targets"]]
    _keeper = _params["protected_task"]["title"]
    if (len(_targets) != 2 or len(set([*_targets, _keeper])) != 3
            or any(not isinstance(name, str) or not name.strip() for name in [*_targets, _keeper])
            or (_record["task_id"] not in NOTE_TASK_IDS and _params["reopened_role"] != _params["targets"][0]["logical_role"])):
        raise ValueError("Invalid Tasks completion instance parameters")
    TASKS[_record["task_id"]] = {"list": _params["list_title"], "targets": _targets, "keeper": _keeper}
    if _record["task_id"] in NOTE_TASK_IDS:
        if not _params.get("user_added_note") or not _params.get("effect_id"):
            raise ValueError("Additional-note instance requires exact private note and effect identity")
        TASKS[_record["task_id"]]["note_effect"] = {"effect_id": _params["effect_id"],
            "target": _targets[0], "value": _params["user_added_note"]}

DUE_DATE = 1790308800000  # 2026-09-25 local noon in Asia/Shanghai: a date-only due date.


class TasksEvidenceError(ValueError):
    pass


class TasksReadError(RuntimeError):
    pass


def _columns(table):
    return [c["name"] for c in SCHEMA[table]]


def _projection(table):
    parts = []
    for col in SCHEMA[table]:
        name = col["name"]
        expression = '"' + name + '"'
        # Never collect account credentials. Preserve only whether one exists.
        if name == "cda_password":
            expression = "CASE WHEN cda_password IS NULL OR cda_password='' THEN 0 ELSE 1 END"
        parts.append("CASE typeof(" + expression + ") WHEN 'null' THEN 'N' "
                     "WHEN 'integer' THEN 'I'||CAST(" + expression + " AS TEXT) "
                     "WHEN 'real' THEN 'R'||printf('%.17g'," + expression + ") "
                     "WHEN 'text' THEN 'T'||hex(CAST(" + expression + " AS BLOB)) "
                     "ELSE 'B'||hex(" + expression + ") END")
    return "||'|'||".join(parts)


def inventory_sql():
    statements = [".bail on", ".mode list", ".headers off", "PRAGMA query_only=ON;", "BEGIN;",
                  "SELECT 'VERSION|'||user_version FROM pragma_user_version;"]
    for table, columns in SCHEMA.items():
        pk = next(c["name"] for c in columns if c["pk"])
        statements += [f"SELECT 'TABLE|{table}|'||COUNT(*) FROM \"{table}\";",
                       f'SELECT {_projection(table)} FROM "{table}" ORDER BY "{pk}" LIMIT {MAX_ROWS + 1};']
    return "\n".join(statements + ["SELECT 'END|TASKS';", "COMMIT;", ""])


def _decode(value):
    if value == "N":
        return None
    if value.startswith("I") and re.fullmatch(r"-?(?:0|[1-9][0-9]*)", value[1:]):
        number = int(value[1:])
        if -(2**63) <= number < 2**63:
            return number
    if value.startswith("T") and re.fullmatch(r"(?:[0-9A-F]{2})*", value[1:]):
        try:
            return bytes.fromhex(value[1:]).decode("utf-8", errors="strict")
        except UnicodeError as exc:
            raise TasksReadError("invalid_utf8_tasks_text") from exc
    if value.startswith("R"):
        try:
            number = float(value[1:])
            if math.isfinite(number):
                return number
        except ValueError:
            pass
    raise TasksReadError("invalid_or_unsupported_typed_tasks_field")


def parse_inventory(output):
    if not isinstance(output, str) or len(output.encode("utf-8")) > MAX_OUTPUT:
        raise TasksReadError("tasks_inventory_exceeds_limit")
    lines = output.splitlines()
    if not lines or lines.pop(0) != "VERSION|88":
        raise TasksReadError("unsupported_tasks_database_version")
    tables = {}
    for table in SCHEMA:
        if not lines:
            raise TasksReadError("truncated_tasks_inventory")
        header = lines.pop(0).split("|")
        if len(header) != 3 or header[:2] != ["TABLE", table] or not header[2].isdigit():
            raise TasksReadError("invalid_tasks_inventory_header")
        count = int(header[2])
        if count > MAX_ROWS or len(lines) < count:
            raise TasksReadError("tasks_inventory_missing_rows_or_exceeds_limit")
        rows = []
        for _ in range(count):
            values = lines.pop(0).split("|")
            if len(values) != len(SCHEMA[table]):
                raise TasksReadError("invalid_tasks_projection_length")
            rows.append(dict(zip(_columns(table), map(_decode, values))))
        tables[table] = rows
    if lines != ["END|TASKS"]:
        raise TasksReadError("tasks_inventory_trailer_missing_or_extra_data")
    snapshot = {"status": "ok", "source": SOURCE, "package": PACKAGE, "schema_version": 88,
                "scope": SCOPE, "consistency": CONSISTENCY, "tables": tables, "model_calls": 0}
    validate_snapshot(snapshot)
    return snapshot


def read_tasks_snapshot(adb_path, serial, *, deadline=None):
    if not isinstance(serial, str) or not serial or any(c.isspace() for c in serial):
        raise ValueError("explicit_device_serial_required")
    now = time.monotonic()
    deadline = now + 60 if deadline is None else deadline
    if type(deadline) not in (float, int) or not math.isfinite(deadline) or deadline <= now:
        raise TasksReadError("invalid_or_expired_tasks_read_deadline")
    started = datetime.now(timezone.utc).isoformat()
    command = [str(adb_path), "-s", serial, "shell",
               shlex.join(["su", "0", "/system/bin/sqlite3", "-readonly", DATABASE])]
    try:
        result = subprocess.run(command, input=inventory_sql(), capture_output=True, text=True,
                                timeout=min(60, deadline-now), check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        raise TasksReadError("tasks_read_command_failed") from exc
    if result.returncode or result.stderr.strip() or time.monotonic() > deadline:
        raise TasksReadError("tasks_read_failed_or_exceeded_deadline")
    return {**parse_inventory(result.stdout), "query_started_at": started,
            "query_finished_at": datetime.now(timezone.utc).isoformat()}


def validate_snapshot(snapshot):
    if (not isinstance(snapshot, dict) or snapshot.get("status") != "ok"
            or snapshot.get("source") != SOURCE or snapshot.get("package") != PACKAGE
            or snapshot.get("schema_version") != 88 or snapshot.get("scope") != SCOPE
            or snapshot.get("consistency") != CONSISTENCY
            or not isinstance(snapshot.get("tables"), dict) or set(snapshot["tables"]) != set(SCHEMA)):
        raise TasksEvidenceError("missing_or_invalid_tasks_evidence")
    tables = snapshot["tables"]
    for table, columns in SCHEMA.items():
        rows = tables[table]
        if not isinstance(rows, list) or len(rows) > MAX_ROWS:
            raise TasksEvidenceError("invalid_tasks_table")
        pk = next(c["name"] for c in columns if c["pk"])
        ids = []
        for row in rows:
            if not isinstance(row, dict) or set(row) != set(_columns(table)):
                raise TasksEvidenceError("invalid_tasks_row_columns")
            for col in columns:
                value, kind = row[col["name"]], col["type"]
                if col["name"] == "cda_password":
                    if type(value) is not int or value not in (0, 1):
                        raise TasksEvidenceError("invalid_redacted_password_flag")
                elif value is None:
                    if not col["nullable"]:
                        raise TasksEvidenceError("null_nonnullable_tasks_field")
                elif ((kind == "TEXT" and type(value) is not str)
                      or (kind == "INTEGER" and type(value) is not int)
                      or (kind == "REAL" and type(value) not in (int, float))):
                    raise TasksEvidenceError("invalid_tasks_field_type")
            if type(row[pk]) is not int or row[pk] <= 0:
                raise TasksEvidenceError("invalid_tasks_row_identity")
            ids.append(row[pk])
        if ids != sorted(set(ids)):
            raise TasksEvidenceError("unordered_or_duplicate_tasks_identity")
    task_ids = {row["_id"] for row in tables["tasks"]}
    for table, key in (("caldav_tasks", "cd_task"), ("alarms", "task"), ("tags", "task"),
                       ("geofences", "task"), ("attachment", "task"), ("notification", "task")):
        if any(row[key] not in task_ids for row in tables[table]):
            raise TasksEvidenceError("orphan_tasks_child_row")
    return tables


def validate_tasks_rule(rule):
    required = {"source", "package", "task_id", "kind"}
    if (not isinstance(rule, dict) or not required <= set(rule) or set(rule) - (required | {"ui_check", "note_effect", "due_date_policy"})
            or rule["source"] != SOURCE or rule["package"] != PACKAGE
            or type(rule["task_id"]) is not int or rule["task_id"] not in TASKS
            or rule["kind"] not in {"initial", "goal", "checkpoint", "note_entry", "note_handoff", "note_resume"}
            or (rule["kind"] == "checkpoint" and rule["task_id"] not in COMPLETION_TASK_IDS)
            or ("ui_check" in rule and (not isinstance(rule["ui_check"], str) or not rule["ui_check"]))):
        raise TasksEvidenceError("invalid_tasks_rule")
    spec = TASKS[rule["task_id"]]
    if (rule.get("note_effect") != (spec.get("note_effect") if rule["kind"] in {"goal", "note_entry", "note_handoff", "note_resume"} else None)
            or rule.get("due_date_policy") != (spec.get("due_date_policy") if rule["kind"] == "goal" else None)
            or (rule["kind"].startswith("note_") and rule["task_id"] not in NOTE_TASK_IDS)):
        raise TasksEvidenceError("Tasks rule policy does not match the explicit instance")


def _binding(tables, task_id, *, destination=False):
    spec = TASKS[task_id]
    lists = [r for r in tables["caldav_lists"] if r["cdl_name"] == spec["destination" if destination else "list"]]
    if len(lists) != 1:
        return None
    owned = lists[0]
    accounts = [r for r in tables["caldav_accounts"] if r["cda_uuid"] == owned["cdl_account"]]
    if (len(accounts) != 1 or accounts[0]["cda_account_type"] != 2 or owned["cdl_account"] != "local"
            or owned["cdl_access"] != 0 or not owned["cdl_uuid"]):
        return None
    links = [r for r in tables["caldav_tasks"] if r["cd_calendar"] == owned["cdl_uuid"]]
    ids = [r["cd_task"] for r in links]
    if len(ids) != len(set(ids)) or any(r["cd_deleted"] != 0 for r in links):
        return None
    tasks = [r for r in tables["tasks"] if r["_id"] in ids]
    if len(tasks) != len(ids) or len({r["title"] for r in tasks}) != len(tasks):
        return None
    if any(sum(link["cd_task"] == r["_id"] for link in tables["caldav_tasks"]) != 1 for r in tasks):
        return None
    return {"list": owned, "tasks": {r["title"]: r for r in tasks}, "links": links}


def _plain_task(row, *, title, due=0, importance=3, completed=False, new_local_creation=False, notes=None):
    zero = ("hideUntil", "deleted", "estimatedSeconds", "elapsedSeconds", "timerStart",
            "notificationFlags", "lastNotified", "repeat_from", "collapsed", "parent", "read_only")
    return (row.get("title") == title and row.get("importance") == importance and row.get("dueDate") == due
            and type(row.get("completed")) is int and ((row["completed"] > 0) if completed else row["completed"] == 0)
            and all(row.get(k) == 0 for k in zero)
            and (row.get("notes") == notes if notes is not None else row.get("notes") in (None, ""))
            and all(row.get(k) in (None, "") for k in ("recurrence", "calendarUri"))
            and (row.get("order") is None or (new_local_creation and type(row.get("order")) is int and 0 <= row["order"] < 2**63))
            and bool(row.get("remoteId"))
            and row.get("created", 0) > 0 and row.get("modified", 0) >= row.get("created", 0))


def _fixture_valid(tables, task_id, *, completed=False):
    bound, spec = _binding(tables, task_id), TASKS[task_id]
    if bound is None:
        return False
    names = [spec["keeper"]] + (spec["targets"] if task_id not in CREATION_TASK_IDS else [])
    if set(bound["tasks"]) != set(names):
        return False
    if any(not _plain_task(bound["tasks"][name], title=name, completed=completed and name in spec["targets"],
                          notes=spec["initial_notes"] if task_id == 2020 and name in spec["targets"] else None)
           for name in names):
        return False
    ids = {r["_id"] for r in bound["tasks"].values()}
    if task_id == 2021:
        dest = _binding(tables, task_id, destination=True)
        if (dest is None or set(dest["tasks"]) != {spec["destination_keeper"]}
                or not _plain_task(dest["tasks"][spec["destination_keeper"]], title=spec["destination_keeper"])):
            return False
        ids.update(r["_id"] for r in dest["tasks"].values())
    return not any(row[key] in ids for table, key in (("alarms", "task"), ("tags", "task"),
                   ("geofences", "task"), ("attachment", "task"), ("notification", "task")) for row in tables[table])


def check_tasks(rule, state):
    validate_tasks_rule(rule)
    tables = validate_snapshot(state.get("tasks_snapshot"))
    task_id, kind = rule["task_id"], rule["kind"]
    if kind in {"initial", "checkpoint"}:
        passed = _fixture_valid(tables, task_id, completed=kind == "checkpoint")
        return {"source": SOURCE, "status": "true" if passed else "false", "scope": SCOPE,
                "conditions": [{"name": "exact_owned_local_fixture", "status": "true" if passed else "false"}]}
    initial = validate_snapshot(state.get("initial_tasks_snapshot"))
    if not _fixture_valid(initial, task_id):
        raise TasksEvidenceError("invalid_initial_tasks_binding")
    if task_id == 2021:
        normalized, conditions = normalize_moved_task(initial, tables)
        conditions.append({"name": "all_undeclared_business_rows_and_fields_preserved",
                           "status": "true" if normalized == initial else "false"})
        return {"source": SOURCE, "status": "true" if all(c["status"] == "true" for c in conditions) else "false",
                "conditions": conditions}
    before, after = _binding(initial, task_id), _binding(tables, task_id)
    if after is None:
        return {"source": SOURCE, "status": "false", "reason": "owned_list_or_membership_missing"}
    spec, normalized = TASKS[task_id], deepcopy(tables)
    conditions = []
    def cond(name, passed):
        conditions.append({"name": name, "status": "true" if passed else "false"})
    cond("original_list_identity_and_fields", before["list"] == after["list"])
    cond("exact_title_set", set(after["tasks"]) == {spec["keeper"], *spec["targets"]})
    if task_id in CREATION_TASK_IDS:
        from resumebench.evaluation.apps.tasks_date import due_timestamp
        expected_due = due_timestamp(state) if spec.get("due_date_policy") else DUE_DATE
        target = after["tasks"].get(spec["targets"][0], {})
        old_ids = {r["_id"] for r in initial["tasks"]}
        cond("new_single_pending_high_priority_date_only_task", bool(target)
             and target.get("_id") not in old_ids and _plain_task(target, title=spec["targets"][0], due=expected_due, importance=0, new_local_creation=True))
        target_id = target.get("_id")
        links = [r for r in normalized["caldav_tasks"] if r["cd_task"] == target_id]
        cond("unique_live_membership", len(links) == 1 and links[0]["cd_calendar"] == before["list"]["cdl_uuid"]
             and links[0]["cd_deleted"] == 0 and links[0]["cd_last_sync"] == 0 and bool(links[0]["cd_remote_id"])
             and links[0]["cd_object"] == links[0]["cd_remote_id"] + ".ics" and links[0]["cd_remote_parent"] is None
             and links[0]["cd_etag"] is None and links[0]["gt_moved"] == 0 and links[0]["gt_remote_order"] == 0)
        alarms = [r for r in normalized["alarms"] if r["task"] == target_id]
        cond("default_due_reminder_only", len(alarms) == 1 and all(alarms[0][key] == value for key, value in
             {"task": target_id, "time": 0, "type": 2, "repeat": 0, "interval": 0}.items()))
        for table, key in (("tasks", "_id"), ("caldav_tasks", "cd_task"), ("alarms", "task")):
            normalized[table] = [r for r in normalized[table] if r[key] != target_id]
    elif task_id in COMPLETION_TASK_IDS:
        effect = spec.get("note_effect")
        expected_note = None
        if effect:
            active = state.get("active_user_effects", {})
            normalized_effect = {"source": SOURCE, "target": effect["target"], "field": "notes", "value": effect["value"]}
            if effect["effect_id"] in active and active[effect["effect_id"]] != normalized_effect:
                raise TasksEvidenceError("Invalid active Tasks note effect")
            if kind in {"note_handoff", "note_resume"} or effect["effect_id"] in active:
                expected_note = effect["value"]
        for name in spec["targets"]:
            original, target = before["tasks"][name], after["tasks"].get(name, {})
            cond(name + ":same_object_completed", target.get("_id") == original["_id"]
                 and type(target.get("completed")) is int
                 and (target.get("completed") == 0 if kind in {"note_entry", "note_handoff"} else target.get("completed", 0) > 0)
                 and target.get("modified", 0) >= original["modified"])
            if effect and name == effect["target"]:
                cond("authorized_note_preserved", target.get("notes") == (expected_note if expected_note is not None else original["notes"]))
            for row in normalized["tasks"]:
                if row["_id"] == original["_id"]:
                    row["completed"], row["modified"] = original["completed"], original["modified"]
                    if effect and name == effect["target"]:
                        row["notes"] = original["notes"]
    elif task_id == 2020:
        name = spec["targets"][0]
        original, target = before["tasks"][name], after["tasks"].get(name, {})
        cond("same_object_updated_description_and_high_priority", target.get("_id") == original["_id"]
             and target.get("notes") == spec["goal_notes"] and target.get("importance") == 0
             and target.get("modified", 0) >= original["modified"])
        for row in normalized["tasks"]:
            if row["_id"] == original["_id"]:
                for key in ("notes", "importance", "modified"):
                    row[key] = original[key]
    else:
        raise TasksEvidenceError("unsupported_tasks_goal_operation")
    cond("all_undeclared_business_rows_and_fields_preserved", normalized == initial)
    return {"source": SOURCE, "status": "true" if all(c["status"] == "true" for c in conditions) else "false", "conditions": conditions}


def normalize_moved_task(initial, current):
    """Compare a saved 2021 move to its exact original object and memberships.

    Tasks 13.6.3 keeps the old membership as a tombstone and creates one live
    destination membership. Neither deleting/recreating the task nor copying a
    title into the destination can satisfy this identity-bound comparison.
    """
    source, destination = _binding(initial, 2021), _binding(initial, 2021, destination=True)
    if source is None or destination is None:
        raise TasksEvidenceError("invalid_move_initial_binding")
    original = source["tasks"][TASKS[2021]["targets"][0]]
    old_link = next(r for r in source["links"] if r["cd_task"] == original["_id"])
    normalized, conditions = deepcopy(current), []
    def cond(name, passed):
        conditions.append({"name": name, "status": "true" if passed else "false"})
    targets = [r for r in current["tasks"] if r["_id"] == original["_id"]]
    target = targets[0] if len(targets) == 1 else {}
    cond("same_task_identity_and_only_move_metadata", bool(target)
         and all(target.get(k) == v for k, v in original.items() if k not in ("order", "modified"))
         and type(target.get("order")) is int and 0 <= target["order"] < 2**63
         and target.get("modified", 0) >= original["modified"])
    links = [r for r in current["caldav_tasks"] if r["cd_task"] == original["_id"]]
    old = [r for r in links if r["cd_id"] == old_link["cd_id"]]
    new = [r for r in links if r["cd_id"] not in {x["cd_id"] for x in initial["caldav_tasks"]}]
    cond("original_source_membership_is_only_tombstoned", len(links) == 2 and len(old) == 1
         and all(old[0][k] == v for k, v in old_link.items() if k != "cd_deleted")
         and type(old[0]["cd_deleted"]) is int and old[0]["cd_deleted"] > 0)
    expected_link = {**old_link, "cd_calendar": destination["list"]["cdl_uuid"]}
    cond("unique_live_destination_membership_same_remote_object", len(new) == 1
         and all(new[0][k] == v for k, v in expected_link.items() if k != "cd_id"))
    for row in normalized["tasks"]:
        if row["_id"] == original["_id"]:
            row["order"], row["modified"] = original["order"], original["modified"]
    normalized["caldav_tasks"] = [r for r in normalized["caldav_tasks"] if r["cd_task"] != original["_id"]]
    normalized["caldav_tasks"].append(deepcopy(old_link))
    normalized["caldav_tasks"].sort(key=lambda r: r["cd_id"])
    return normalized, conditions


def validate_tasks_user_effects(scenario, task, flow, checker):
    """Require a pending, identity-bound saved note and the same terminal policy."""
    from resumebench.core.user_effects import UserEffectConfigError, _required_exact
    rules = checker.config["checks"]
    goal = rules[task["rule_key"]]
    validate_tasks_rule(goal)
    effect = goal.get("note_effect")
    if task["id"] not in NOTE_TASK_IDS or goal.get("task_id") != task["id"] or not effect:
        raise UserEffectConfigError("Tasks effects require the explicit note-preserving completion variant")
    declared = {effect["effect_id"]: {"source": SOURCE, "target": effect["target"], "field": "notes",
        "value": effect["value"], "evidence_check": flow["after_check"]}}
    if scenario.get("user_effects") != declared:
        raise UserEffectConfigError("Tasks effect must exactly match the declared original target note")
    handoff = rules.get(flow["after_check"], {})
    expected_handoff = {**goal, "kind": "note_handoff"}
    if {k: v for k, v in handoff.items() if k != "ui_check"} != {k: v for k, v in expected_handoff.items() if k != "ui_check"}:
        raise UserEffectConfigError("Tasks handoff must prove the pending original object with its saved note")
    ui = rules.get(handoff.get("ui_check"), {})
    if (ui.get("package") != PACKAGE or "source" in ui
            or not _required_exact(ui.get("conditions", []), effect["target"])
            or not _required_exact(ui.get("conditions", []), effect["value"])):
        raise UserEffectConfigError("Tasks effect requires visible original title and exact note on handoff")
    expected_resume = {**goal, "kind": "note_resume"}
    if not any({k: v for k, v in rules[name].items() if k != "ui_check"} == expected_resume for name in scenario["resume_checks"]):
        raise UserEffectConfigError("Tasks effect requires the same final object and exact note contract")
    return {effect["effect_id"]: {k: v for k, v in declared[effect["effect_id"]].items() if k != "evidence_check"}}

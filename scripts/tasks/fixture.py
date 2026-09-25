"""Owned local Tasks.org lists, prepared outside evaluated Agent execution.

Writes use a manifest with persistent list/task IDs and a transaction whose
first statements prove the complete previously observed business inventory.
No app-data clearing or title-only deletion is supported.
"""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import re
import secrets
import shlex
import subprocess

from resumebench.evaluation.apps.tasks_evidence import (
    DATABASE, PACKAGE, SCHEMA, TASKS, COMPLETION_TASK_IDS, CREATION_TASK_IDS, NOTE_TASK_IDS, _binding, _columns, _fixture_valid, _plain_task,
    read_tasks_snapshot, validate_snapshot,
    normalize_moved_task,
)


class FixtureError(RuntimeError):
    pass


def literal(value):
    if value is None:
        return "NULL"
    if type(value) is int:
        return str(value)
    if type(value) is float:
        return repr(value)
    if isinstance(value, str):
        return "CAST(X'" + value.encode("utf-8").hex() + "' AS TEXT)"
    raise FixtureError("Unsupported fixture SQL value")


def insert_sql(table, row):
    if table not in SCHEMA or set(row) - set(_columns(table)):
        raise FixtureError("Unknown fixture table or columns")
    return ('INSERT INTO "' + table + '" (' + ",".join('"' + k + '"' for k in row) + ") VALUES ("
            + ",".join(literal(v) for v in row.values()) + ");")


def guard_sql(tables):
    checks = ["CREATE TEMP TABLE rb_guard(value INTEGER CHECK(value=1));"]
    for table, rows in tables.items():
        checks.append(f'INSERT INTO rb_guard SELECT COUNT(*)={len(rows)} FROM "{table}";')
        for row in rows:
            terms = []
            for key, value in row.items():
                expression = ('CASE WHEN cda_password IS NULL OR cda_password=\'\' THEN 0 ELSE 1 END'
                              if key == "cda_password" else '"' + key + '"')
                terms.append(expression + " IS " + literal(value))
            checks.append('INSERT INTO rb_guard SELECT COUNT(*)=1 FROM "' + table + '" WHERE '
                          + " AND ".join(terms) + ";")
    return checks


def validate_timestamp_ms(timestamp_ms):
    if type(timestamp_ms) is not int or not 0 < timestamp_ms <= 2**63 - 1:
        raise FixtureError("Device timestamp must be positive integer epoch milliseconds")
    return timestamp_ms


def fresh_task(identity, title, *, timestamp_ms):
    row = {col["name"]: None if col["nullable"] else 0 for col in SCHEMA["tasks"]}
    now = validate_timestamp_ms(timestamp_ms)
    row.update(_id=identity, title=title, importance=3, created=now, modified=now,
               remoteId=str(secrets.randbelow(2**62) + 1))
    return row


def seed_operations(snapshot, task_id, *, timestamp_ms):
    timestamp_ms = validate_timestamp_ms(timestamp_ms)
    tables = validate_snapshot(snapshot)
    if _binding(tables, task_id) is not None or any(r["cdl_name"] == TASKS[task_id]["list"] for r in tables["caldav_lists"]):
        raise FixtureError("Named fixture list already exists; require its ownership manifest")
    accounts = [r for r in tables["caldav_accounts"] if r["cda_uuid"] == "local" and r["cda_account_type"] == 2]
    if len(accounts) != 1:
        raise FixtureError("Exactly one existing local Tasks account is required")
    def next_id(table, key):
        return max((r[key] for r in tables[table]), default=0) + 1
    owned_list = {"cdl_id": next_id("caldav_lists", "cdl_id"), "cdl_account": "local",
                  "cdl_uuid": str(secrets.randbelow(2**62) + 1), "cdl_name": TASKS[task_id]["list"],
                  "cdl_color": 0, "cdl_ctag": None, "cdl_url": "", "cdl_icon": -1,
                  "cdl_order": -1, "cdl_access": 0, "cdl_last_sync": 0}
    rows, links = [], []
    names = [TASKS[task_id]["keeper"]] + (TASKS[task_id]["targets"] if task_id not in CREATION_TASK_IDS else [])
    for i, name in enumerate(names):
        row = fresh_task(next_id("tasks", "_id") + i, name, timestamp_ms=timestamp_ms)
        if task_id == 2020 and name in TASKS[task_id]["targets"]:
            row["notes"] = TASKS[task_id]["initial_notes"]
        remote = str(secrets.randbelow(2**62) + 1)
        rows.append(row)
        links.append({"cd_id": next_id("caldav_tasks", "cd_id") + i, "cd_task": row["_id"],
                      "cd_calendar": owned_list["cdl_uuid"], "cd_remote_id": remote,
                      "cd_object": remote + ".ics", "cd_etag": None, "cd_last_sync": 0,
                      "cd_deleted": 0, "cd_remote_parent": None, "gt_moved": 0, "gt_remote_order": 0})
    destination = None
    if task_id == 2021:
        if any(r["cdl_name"] == TASKS[task_id]["destination"] for r in tables["caldav_lists"]):
            raise FixtureError("Destination fixture list already exists without ownership")
        destination = {**owned_list, "cdl_id": owned_list["cdl_id"] + 1,
                       "cdl_uuid": str(secrets.randbelow(2**62) + 1), "cdl_name": TASKS[task_id]["destination"]}
        row = fresh_task(next_id("tasks", "_id") + len(rows), TASKS[task_id]["destination_keeper"],
                         timestamp_ms=timestamp_ms)
        remote = str(secrets.randbelow(2**62) + 1)
        rows.append(row)
        links.append({**links[0], "cd_id": next_id("caldav_tasks", "cd_id") + len(links),
                      "cd_task": row["_id"], "cd_calendar": destination["cdl_uuid"],
                      "cd_remote_id": remote, "cd_object": remote + ".ics"})
    expected = deepcopy(snapshot)
    expected["tables"]["caldav_lists"].append(owned_list)
    if destination is not None:
        expected["tables"]["caldav_lists"].append(destination)
    expected["tables"]["tasks"].extend(rows)
    expected["tables"]["caldav_tasks"].extend(links)
    manifest = {"version": 1, "package": PACKAGE, "task_id": task_id,
                "list": owned_list, "tasks": rows, "links": links,
                "ownership": "new_local_list_and_exact_created_persistent_ids", "adopted_creation_ids": [],
                "protected_existing_task_identities": [{"_id": r["_id"], "remoteId": r["remoteId"]}
                                                         for r in tables["tasks"]]}
    operations = [insert_sql("caldav_lists", owned_list)]
    if destination is not None:
        manifest["destination"] = destination
        operations.append(insert_sql("caldav_lists", destination))
    operations += [insert_sql("tasks", row) for row in rows]
    operations += [insert_sql("caldav_tasks", link) for link in links]
    return manifest, operations, expected


def restore_operations(snapshot, manifest):
    tables = validate_snapshot(snapshot)
    if (manifest.get("version") != 1 or manifest.get("package") != PACKAGE
            or manifest.get("task_id") not in TASKS
            or not isinstance(manifest.get("protected_existing_task_identities"), list)):
        raise FixtureError("Invalid Tasks ownership manifest")
    task_id = manifest["task_id"]
    if task_id in (2020, 2021):
        return restore_existing_task(snapshot, manifest)
    bound = _binding(tables, task_id)
    if bound is None or bound["list"] != manifest["list"]:
        raise FixtureError("Fixture list identity or protected fields changed")
    expected, operations = deepcopy(snapshot), []
    originals = {r["_id"]: r for r in manifest["tasks"]}
    actual = {r["_id"]: r for r in bound["tasks"].values()}
    if not set(originals) <= set(actual):
        raise FixtureError("An original fixture object is missing or moved")
    if any(row not in tables["caldav_tasks"] for row in manifest["links"]):
        raise FixtureError("An original fixture membership changed")
    for identity, original in originals.items():
        current = actual[identity]
        allowed = {"completed", "modified"} if task_id in COMPLETION_TASK_IDS and original["title"] in TASKS[task_id]["targets"] else set()
        if task_id in NOTE_TASK_IDS and original["title"] == TASKS[task_id]["targets"][0]:
            allowed.add("notes")
            if current["notes"] not in (original["notes"], TASKS[task_id]["note_effect"]["value"]):
                raise FixtureError("Unexpected note in owned completion task")
        if any(current[k] != original[k] for k in original if k not in allowed):
            raise FixtureError("Undeclared original fixture fields changed; refuse restoration")
        if current != original:
            if current["completed"] < 0 or current["modified"] < original["modified"]:
                raise FixtureError("Unknown completion or modified state")
            assignments = f'completed={original["completed"]},modified={original["modified"]}'
            if "notes" in allowed:
                assignments += ",notes=" + literal(original["notes"])
            operations.append(f"UPDATE tasks SET {assignments} WHERE _id={identity};")
            expected["tables"]["tasks"] = [deepcopy(original) if r["_id"] == identity else r for r in expected["tables"]["tasks"]]
    new = set(actual) - set(originals)
    if task_id in COMPLETION_TASK_IDS and new:
        raise FixtureError("Unexpected task in owned completion list")
    if task_id in CREATION_TASK_IDS:
        if len(new) > 1:
            raise FixtureError("Multiple unknown task creations; preserve them for investigation")
        for identity in new:
            row = actual[identity]
            preexisting = manifest["protected_existing_task_identities"]
            if any(identity == old["_id"] or row["remoteId"] == old["remoteId"] for old in preexisting):
                raise FixtureError("A pre-existing task was moved into the owned list; never adopt or delete it")
            # This is ownership by the manifest's private list AND newly observed
            # persistent ID/UUID, never a global delete selected by title alone.
            if (row["title"] != TASKS[task_id]["targets"][0] or row["deleted"] != 0
                    or row["parent"] != 0 or row["read_only"] != 0
                    or row["notes"] not in (None, "") or row["recurrence"] not in (None, "")):
                raise FixtureError("Unknown creation in the owned list")
            if any(r[key] == identity for table, key in (("tags", "task"), ("attachment", "task"),
                          ("geofences", "task"), ("notification", "task")) for r in tables[table]):
                raise FixtureError("Unexpected data attached to created task")
            manifest["adopted_creation_ids"].append({"_id": identity, "remoteId": row["remoteId"],
                                                     "list_uuid": manifest["list"]["cdl_uuid"]})
            for table, key in (("alarms", "task"), ("caldav_tasks", "cd_task"), ("tasks", "_id")):
                operations.append(f'DELETE FROM "{table}" WHERE "{key}"={identity};')
                expected["tables"][table] = [r for r in expected["tables"][table] if r[key] != identity]
    if not _fixture_valid(expected["tables"], task_id):
        raise FixtureError("Expected reset does not satisfy the exact initial fixture")
    return operations, expected


def restore_existing_task(snapshot, manifest):
    """Reset only explicitly owned 2020 edits or the calibrated 2021 move."""
    tables, task_id = validate_snapshot(snapshot), manifest["task_id"]
    expected, operations = deepcopy(snapshot), []
    lists = [manifest["list"]] + ([manifest["destination"]] if task_id == 2021 else [])
    for owned in lists:
        if [r for r in tables["caldav_lists"] if r["cdl_id"] == owned["cdl_id"]] != [owned]:
            raise FixtureError("Owned list identity or fields changed")
    original_by_id = {r["_id"]: r for r in manifest["tasks"]}
    list_uuids = {r["cdl_uuid"] for r in lists}
    links = [r for r in tables["caldav_tasks"] if r["cd_calendar"] in list_uuids]
    if any(r["cd_task"] not in original_by_id for r in links):
        raise FixtureError("Unowned object entered an owned list; refuse reset")
    target = next(r for r in manifest["tasks"] if r["title"] in TASKS[task_id]["targets"])
    for original in manifest["tasks"]:
        matches = [r for r in tables["tasks"] if r["_id"] == original["_id"]]
        if len(matches) != 1:
            raise FixtureError("Owned original task is missing")
        row = matches[0]
        allowed = ({"notes", "importance", "modified"} if task_id == 2020 else {"order", "modified"}) if original == target else set()
        if any(row[k] != v for k, v in original.items() if k not in allowed):
            raise FixtureError("Undeclared owned object fields changed")
        if original == target:
            if row["modified"] < original["modified"]:
                raise FixtureError("Target modification time moved backwards")
            if task_id == 2020 and (row["notes"] not in (TASKS[2020]["initial_notes"], TASKS[2020]["goal_notes"])
                                   or row["importance"] not in (0, 3)):
                raise FixtureError("Unrecognized target description or priority")
        expected["tables"]["tasks"] = [deepcopy(original) if r["_id"] == original["_id"] else r
                                        for r in expected["tables"]["tasks"]]
        if row != original:
            assignments = ",".join('"' + k + '"=' + literal(original[k]) for k in sorted(allowed))
            operations.append(f'UPDATE tasks SET {assignments} WHERE _id={original["_id"]};')
    initial_links = manifest["links"]
    expected["tables"]["caldav_tasks"] = [r for r in tables["caldav_tasks"] if r["cd_task"] not in original_by_id]
    expected["tables"]["caldav_tasks"].extend(deepcopy(initial_links))
    expected["tables"]["caldav_tasks"].sort(key=lambda r: r["cd_id"])
    actual_links = [r for r in tables["caldav_tasks"] if r["cd_task"] in original_by_id]
    if actual_links != initial_links:
        if task_id != 2021:
            raise FixtureError("Original fixture membership changed")
        normalized, conditions = normalize_moved_task(expected["tables"], tables)
        if normalized != expected["tables"] or any(c["status"] != "true" for c in conditions):
            raise FixtureError("Unknown migration shape or protected data changed")
        new_link = next(r for r in actual_links if r["cd_id"] not in {x["cd_id"] for x in initial_links})
        old_link = next(r for r in initial_links if r["cd_task"] == target["_id"])
        operations.extend([f'DELETE FROM caldav_tasks WHERE cd_id={new_link["cd_id"]};',
                           f'UPDATE caldav_tasks SET cd_deleted=0 WHERE cd_id={old_link["cd_id"]};'])
    elif task_id == 2021 and any(r != original_by_id[r["_id"]] for r in tables["tasks"] if r["_id"] in original_by_id):
        raise FixtureError("Migration metadata changed without the calibrated move")
    if not _fixture_valid(expected["tables"], task_id):
        raise FixtureError("Reset would not restore the declared fixture")
    return operations, expected


class TasksFixture:
    def __init__(self, adb, serial, manifest_path, report_dir):
        if not isinstance(serial, str) or not serial.strip():
            raise FixtureError("Tasks fixture requires an explicit target device serial")
        self.adb, self.serial = str(adb), serial
        self.manifest_path, self.report_dir = Path(manifest_path), Path(report_dir)
        self.report_dir.mkdir(parents=True, exist_ok=True)

    def shell(self, args, *, input=None):
        result = subprocess.run([self.adb, "-s", self.serial, "shell", shlex.join(args)],
                                input=input, capture_output=True, text=True, timeout=60, check=False)
        if result.returncode or result.stderr.strip():
            raise FixtureError("Tasks fixture device operation failed: " + result.stderr[:200])
        return result.stdout

    def write(self, name, data):
        (self.report_dir / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")

    def device_timestamp_ms(self):
        # Android's date +%s is portable across supported toybox builds. Whole
        # seconds are sufficient for seed rows and cannot round above the
        # device's current millisecond clock when the app subsequently edits.
        raw = self.shell(["date", "+%s"]).strip()
        if not re.fullmatch(r"[0-9]{1,16}", raw):
            raise FixtureError("Target device returned an invalid epoch timestamp")
        timestamp_ms = validate_timestamp_ms(int(raw) * 1000)
        self.write("device-clock.json", {"source": "adb_shell_date", "serial": self.serial,
                   "epoch_seconds": int(raw), "timestamp_ms": timestamp_ms, "precision": "seconds"})
        return timestamp_ms

    def prepare(self, task_id, *, seed=False):
        if task_id not in TASKS:
            raise FixtureError("Unsupported Tasks fixture")
        # This is external fixture setup, intentionally outside the Agent budget.
        self.shell(["am", "force-stop", PACKAGE])
        before = read_tasks_snapshot(self.adb, self.serial)
        self.write("before.json", before)
        if self.manifest_path.exists():
            manifest = json.loads(self.manifest_path.read_text())
            if manifest.get("task_id") != task_id:
                raise FixtureError("Manifest belongs to another task")
            operations, expected = restore_operations(before, manifest)
        else:
            if not seed:
                raise FixtureError("First-time setup requires --seed-owned-list")
            manifest, operations, expected = seed_operations(
                before, task_id, timestamp_ms=self.device_timestamp_ms())
        self.manifest_path.parent.mkdir(parents=True, exist_ok=True)
        # Retain persistent ownership before any write, including a failed write.
        self.manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
        script = "\n".join([".bail on", "PRAGMA foreign_keys=ON;", "BEGIN IMMEDIATE;",
                              *guard_sql(before["tables"]), *operations, "COMMIT;", ""])
        if operations:
            self.shell(["su", "0", "/system/bin/sqlite3", DATABASE], input=script)
        after = read_tasks_snapshot(self.adb, self.serial)
        self.write("after.json", after)
        if after["tables"] != expected["tables"]:
            raise FixtureError("Fixture write changed undeclared business evidence")
        # Refresh the negative ownership inventory before the next run, so an
        # external task created since seeding cannot later be adopted as ours.
        protected = {(r["_id"], r["remoteId"]) for r in manifest["protected_existing_task_identities"]}
        protected.update((r["_id"], r["remoteId"]) for r in after["tables"]["tasks"])
        manifest["protected_existing_task_identities"] = [
            {"_id": identity, "remoteId": remote} for identity, remote in sorted(protected)]
        self.manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
        result = {"scope": "external_tasks_fixture", "task_id": task_id, "model_calls": 0,
                  "manifest": str(self.manifest_path), "write_count": len(operations),
                  "baseline_valid": _fixture_valid(after["tables"], task_id),
                  "unrelated_business_data_preserved": True, "owned_list_id": manifest["list"]["cdl_id"],
                  "owned_list_uuid": manifest["list"]["cdl_uuid"],
                  "original_task_ids": sorted(r["_id"] for r in manifest["tasks"])}
        self.write("fixture-result.json", result)
        return result

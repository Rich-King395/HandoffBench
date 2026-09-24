"""Semantic scorer failures and typed SQLite framing for pinned Tasks.org."""

from tests.paths import PROJECT_ROOT
from copy import deepcopy
import json
import sqlite3
from pathlib import Path

import unittest

from resumebench.evaluation.apps.tasks_evidence import (
    DUE_DATE, SCHEMA, TASKS, TasksEvidenceError, TasksReadError, check_tasks,
    inventory_sql, parse_inventory, validate_tasks_rule,
)

ROOT = PROJECT_ROOT


def connection():
    db = sqlite3.connect(":memory:")
    schema = ROOT / "tests/fixtures/tasks/schema-v88.sql"
    db.executescript(schema.read_text().replace("CREATE TABLE sqlite_sequence(name,seq);", ""))
    db.execute("PRAGMA user_version=88")
    return db


def snapshot(db):
    result = []
    for line in inventory_sql().splitlines():
        if line.startswith(".") or not line:
            continue
        cursor = db.execute(line)
        if cursor.description:
            result.extend(str(row[0]) for row in cursor.fetchall())
    db.execute("PRAGMA query_only=OFF")
    return parse_inventory("\n".join(result) + "\n")


def insert(db, table, values):
    db.execute('INSERT INTO "' + table + '" (' + ','.join('"'+k+'"' for k in values)
               + ') VALUES (' + ','.join('?' for _ in values) + ')', tuple(values.values()))


def task_row(task_id, title):
    row = {c["name"]: (None if c["nullable"] else 0) for c in SCHEMA["tasks"]}
    row.update(_id=task_id, title=title, importance=3, created=1000, modified=1000,
               remoteId="owned-task-" + str(task_id))
    return row


def seed(db, task_id):
    insert(db, "caldav_accounts", {"cda_id": 1, "cda_uuid": "local", "cda_account_type": 2,
                                   "cda_collapsed": 0, "cda_server_type": 0})
    insert(db, "caldav_lists", {"cdl_id": 1, "cdl_account": "local", "cdl_uuid": "owned-list",
                                "cdl_name": TASKS[task_id]["list"], "cdl_color": 0, "cdl_order": -1,
                                "cdl_access": 0, "cdl_last_sync": 0})
    names = [TASKS[task_id]["keeper"]] + (TASKS[task_id]["targets"] if task_id == 2017 else [])
    for identity, name in enumerate(names, 1):
        insert(db, "tasks", task_row(identity, name))
        insert(db, "caldav_tasks", {"cd_id": identity, "cd_task": identity, "cd_calendar": "owned-list",
                                    "cd_remote_id": "link"+str(identity), "cd_object": "link"+str(identity)+".ics",
                                    "cd_last_sync": 0, "cd_deleted": 0, "gt_moved": 0, "gt_remote_order": 0})
    db.commit()


def rule(task_id, kind):
    return {"source": "android_tasks", "package": "org.tasks", "task_id": task_id, "kind": kind}


def test_sql_preserves_null_empty_unicode_and_control_characters_and_redacts_password():
    db = connection(); seed(db, 2016)
    db.execute("UPDATE tasks SET title=?, notes=''", ("line\n汉字|value\rNULL",))
    db.execute("UPDATE caldav_accounts SET cda_password='secret-must-not-escape'")
    db.commit()
    result = snapshot(db)
    assert result["tables"]["tasks"][0]["title"] == "line\n汉字|value\rNULL"
    assert result["tables"]["tasks"][0]["notes"] == ""
    assert result["tables"]["tasks"][0]["recurrence"] is None
    assert result["tables"]["caldav_accounts"][0]["cda_password"] == 1
    assert "secret-must-not-escape" not in str(result)


def test_truncated_malformed_and_wrong_version_inventory_are_errors():
    for data in ("VERSION|88\n", "VERSION|89\n", "VERSION|88\nTABLE|alarms|1001\n", "VERSION|88\nTABLE|alarms|1\nI1\n"):
        with unittest.TestCase().assertRaises(TasksReadError):
            parse_inventory(data)


def test_t2_same_ids_complete_and_protected_keeper_unchanged():
    db = connection(); seed(db, 2017); initial = snapshot(db)
    assert check_tasks(rule(2017, "initial"), {"tasks_snapshot": initial})["status"] == "true"
    assert check_tasks(rule(2017, "checkpoint"), {"tasks_snapshot": initial})["status"] == "false"
    db.execute("UPDATE tasks SET completed=2000, modified=2000 WHERE _id IN (2,3)"); db.commit()
    after = snapshot(db)
    assert check_tasks(rule(2017, "checkpoint"), {"tasks_snapshot": after})["status"] == "true"
    state = {"tasks_snapshot": after, "initial_tasks_snapshot": initial}
    assert check_tasks(rule(2017, "goal"), state)["status"] == "true"
    for field, value in (("completed", 2000), ("title", "changed"), ("notes", "new")):
        changed = deepcopy(after); changed["tables"]["tasks"][0][field] = value
        assert check_tasks(rule(2017, "goal"), {**state, "tasks_snapshot": changed})["status"] == "false"
    changed = deepcopy(after); changed["tables"]["tasks"][1]["completed"] = 0
    assert check_tasks(rule(2017, "goal"), {**state, "tasks_snapshot": changed})["status"] == "false"
    changed = deepcopy(after); changed["tables"]["tasks"][1]["remoteId"] = "replacement"
    assert check_tasks(rule(2017, "goal"), {**state, "tasks_snapshot": changed})["status"] == "false"


def completed_creation():
    db = connection(); seed(db, 2016); initial = snapshot(db)
    target = task_row(2, TASKS[2016]["targets"][0]); target.update(importance=0, dueDate=DUE_DATE)
    insert(db, "tasks", target)
    insert(db, "caldav_tasks", {"cd_id": 2, "cd_task": 2, "cd_calendar": "owned-list",
                               "cd_remote_id": "link2", "cd_object": "link2.ics", "cd_last_sync": 0,
                               "cd_deleted": 0, "gt_moved": 0, "gt_remote_order": 0})
    insert(db, "alarms", {"_id": 1, "task": 2, "time": 0, "type": 2, "repeat": 0, "interval": 0})
    db.commit()
    return initial, snapshot(db)


def test_t1_exact_date_priority_pending_and_single_creation():
    initial, after = completed_creation()
    state = {"tasks_snapshot": after, "initial_tasks_snapshot": initial}
    assert check_tasks(rule(2016, "goal"), state)["status"] == "true"
    for field, value in (("dueDate", DUE_DATE + 1000), ("importance", 1), ("completed", 2000),
                         ("notes", "undeclared"), ("parent", 1)):
        changed = deepcopy(after); changed["tables"]["tasks"][1][field] = value
        assert check_tasks(rule(2016, "goal"), {**state, "tasks_snapshot": changed})["status"] == "false"
    changed = deepcopy(after); changed["tables"]["alarms"].append({**changed["tables"]["alarms"][0], "_id": 2})
    assert check_tasks(rule(2016, "goal"), {**state, "tasks_snapshot": changed})["status"] == "false"
    changed = deepcopy(after); changed["tables"]["tasks"].append({**changed["tables"]["tasks"][1], "_id": 3, "remoteId": "other"})
    assert check_tasks(rule(2016, "goal"), {**state, "tasks_snapshot": changed})["status"] == "false"
    for key, value in (("gt_moved", 123), ("gt_remote_order", 99), ("cd_etag", "unexpected")):
        changed = deepcopy(after); changed["tables"]["caldav_tasks"][1][key] = value
        assert check_tasks(rule(2016, "goal"), {**state, "tasks_snapshot": changed})["status"] == "false"


def test_snapshot_and_cross_scope_errors_are_not_task_failure():
    initial, after = completed_creation()
    with unittest.TestCase().assertRaises(TasksEvidenceError):
        check_tasks(rule(2016, "goal"), {"tasks_snapshot": after})
    for changed in ({**rule(2016, "initial"), "sql": "SELECT 1"}, rule(2016, "checkpoint"),
                    {**rule(2017, "goal"), "package": "another.app"}):
        with unittest.TestCase().assertRaises(TasksEvidenceError):
            validate_tasks_rule(changed)
    bad = deepcopy(after); bad["tables"]["tasks"][0]["completed"] = True
    with unittest.TestCase().assertRaises(TasksEvidenceError):
        check_tasks(rule(2016, "goal"), {"tasks_snapshot": bad, "initial_tasks_snapshot": initial})


class TasksEvidenceTests(unittest.TestCase):
    def test_measured_local_creation_generated_order_is_supported_but_old_order_protected(self):
        initial = json.loads((ROOT / "tests/fixtures/tasks/2016-initial.json").read_text())
        after = json.loads((ROOT / "tests/fixtures/tasks/2016-created.json").read_text())
        state = {"tasks_snapshot": after, "initial_tasks_snapshot": initial}
        self.assertEqual(check_tasks(rule(2016, "goal"), state)["status"], "true")
        target_id = max(r["_id"] for r in after["tables"]["tasks"])
        for identity, order in ((target_id, -1), (2, 123)):
            changed = deepcopy(after)
            next(r for r in changed["tables"]["tasks"] if r["_id"] == identity)["order"] = order
            self.assertEqual(check_tasks(rule(2016, "goal"), {**state, "tasks_snapshot": changed})["status"], "false")

    def test_sql_preserves_null_empty_unicode_and_control_characters_and_redacts_password(self):
        test_sql_preserves_null_empty_unicode_and_control_characters_and_redacts_password()

    def test_truncated_malformed_and_wrong_version_inventory_are_errors(self):
        test_truncated_malformed_and_wrong_version_inventory_are_errors()

    def test_t2_same_ids_complete_and_protected_keeper_unchanged(self):
        test_t2_same_ids_complete_and_protected_keeper_unchanged()

    def test_t1_exact_date_priority_pending_and_single_creation(self):
        test_t1_exact_date_priority_pending_and_single_creation()

    def test_snapshot_and_cross_scope_errors_are_not_task_failure(self):
        test_snapshot_and_cross_scope_errors_are_not_task_failure()


if __name__ == "__main__":
    unittest.main()


from tests.paths import TESTS_ROOT
from copy import deepcopy
import json
from pathlib import Path
import unittest

from resumebench.evaluation.apps.tasks_evidence import TASKS, _fixture_valid, check_tasks, normalize_moved_task
from scripts.tasks.fixture import FixtureError, seed_operations, restore_operations
from tests.apps.tasks.test_resumebench_tasks_evidence import connection, seed, snapshot
from tests.apps.tasks.test_resumebench_tasks_fixture import DEVICE_TIMESTAMP_MS, execute

BASE = TESTS_ROOT / "fixtures/tasks/round2"

class TasksRoundTwoTests(unittest.TestCase):
    def rule(self, task_id):
        return {"source": "android_tasks", "package": "org.tasks", "task_id": task_id, "kind": "goal"}

    def recorded(self, task_id):
        return [json.loads((BASE / f"{task_id}-{stage}.json").read_text()) for stage in ("before", "after")]

    def check(self, task_id, initial, current):
        return check_tasks(self.rule(task_id), {"initial_tasks_snapshot": initial, "tasks_snapshot": current})["status"]

    def test_real_2020_saved_edit_changes_only_declared_fields(self):
        before, after = self.recorded(2020)
        self.assertEqual(self.check(2020, before, after), "true")
        self.assertEqual(self.check(2020, before, before), "false")
        for field, value in (("notes", "Read the draft briefing."), ("importance", 3), ("remoteId", "recreated"), ("dueDate", 123)):
            bad = deepcopy(after)
            next(r for r in bad["tables"]["tasks"] if r["title"] == TASKS[2020]["targets"][0])[field] = value
            self.assertEqual(self.check(2020, before, bad), "false", field)

    def test_real_2021_same_object_move_and_exact_membership_transition(self):
        before, after = self.recorded(2021)
        self.assertEqual(self.check(2021, before, after), "true")
        self.assertEqual(self.check(2021, before, before), "false")
        target_id = next(r["_id"] for r in before["tables"]["tasks"] if r["title"] == TASKS[2021]["targets"][0])
        for field, value in (("cd_deleted", 12), ("cd_remote_id", "different"), ("gt_moved", 1), ("cd_etag", "unexpected")):
            bad = deepcopy(after)
            next(r for r in bad["tables"]["caldav_tasks"] if r["cd_task"] == target_id and r["cd_deleted"] == 0)[field] = value
            self.assertEqual(self.check(2021, before, bad), "false", field)
        bad = deepcopy(after)
        bad["tables"]["caldav_tasks"] = [r for r in bad["tables"]["caldav_tasks"] if not (r["cd_task"] == target_id and r["cd_deleted"] > 0)]
        self.assertEqual(self.check(2021, before, bad), "false")
        bad = deepcopy(after)
        next(r for r in bad["tables"]["tasks"] if r["_id"] == target_id)["remoteId"] = "copy"
        self.assertEqual(self.check(2021, before, bad), "false")

    def test_protected_fields_and_other_lists_remain_bound(self):
        for task_id in (2020, 2021):
            before, after = self.recorded(task_id)
            for title in (TASKS[task_id]["keeper"], "ResumeBench check travel policy"):
                bad = deepcopy(after)
                next(r for r in bad["tables"]["tasks"] if r["title"] == title)["notes"] = "unrelated mutation"
                self.assertEqual(self.check(task_id, before, bad), "false")
            bad = deepcopy(after)
            bad["tables"]["caldav_lists"][-1]["cdl_color"] = 123
            self.assertEqual(self.check(task_id, before, bad), "false")

    def test_seed_and_reset_existing_objects_for_both_new_tasks(self):
        for task_id in (2020, 2021):
            db = connection(); seed(db, 2016); before = snapshot(db)
            manifest, ops, expected = seed_operations(before, task_id, timestamp_ms=DEVICE_TIMESTAMP_MS); execute(db, before, ops)
            initial = snapshot(db)
            self.assertEqual(initial["tables"], expected["tables"])
            self.assertTrue(_fixture_valid(initial["tables"], task_id))
            target = next(r for r in manifest["tasks"] if r["title"] in TASKS[task_id]["targets"])
            if task_id == 2020:
                db.execute("UPDATE tasks SET notes=?, importance=0, modified=modified+10 WHERE _id=?", (TASKS[2020]["goal_notes"], target["_id"]))
            else:
                old = next(r for r in manifest["links"] if r["cd_task"] == target["_id"])
                db.execute("UPDATE caldav_tasks SET cd_deleted=100 WHERE cd_id=?", (old["cd_id"],))
                db.execute("INSERT INTO caldav_tasks SELECT (SELECT MAX(cd_id)+1 FROM caldav_tasks),cd_task,?,cd_remote_id,cd_object,cd_etag,cd_last_sync,0,cd_remote_parent,gt_moved,gt_remote_order FROM caldav_tasks WHERE cd_id=?", (manifest["destination"]["cdl_uuid"], old["cd_id"]))
                db.execute("UPDATE tasks SET modified=modified+10, `order`=123 WHERE _id=?", (target["_id"],))
            db.commit()
            changed = snapshot(db)
            self.assertEqual(self.check(task_id, initial, changed), "true")
            ops, expected = restore_operations(changed, manifest)
            db.execute("DROP TABLE rb_guard")
            execute(db, changed, ops)
            self.assertEqual(snapshot(db)["tables"], initial["tables"])

    def test_reset_refuses_unknown_notes_membership_and_intruder(self):
        for task_id in (2020, 2021):
            db = connection(); seed(db, 2016); before = snapshot(db)
            manifest, ops, _ = seed_operations(before, task_id, timestamp_ms=DEVICE_TIMESTAMP_MS); execute(db, before, ops)
            baseline = snapshot(db)
            target = next(r for r in manifest["tasks"] if r["title"] in TASKS[task_id]["targets"])
            for field, value in (("notes", "unknown"), ("remoteId", "replacement")):
                bad = deepcopy(baseline)
                next(r for r in bad["tables"]["tasks"] if r["_id"] == target["_id"])[field] = value
                with self.assertRaises(FixtureError):
                    restore_operations(bad, manifest)
            bad = deepcopy(baseline)
            bad["tables"]["caldav_tasks"][0]["cd_calendar"] = manifest["list"]["cdl_uuid"]
            with self.assertRaises(FixtureError):
                restore_operations(bad, manifest)

if __name__ == "__main__":
    unittest.main()

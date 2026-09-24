"""Completion variants must prove saved progress on the original objects."""
from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from resumebench.core.instances import get_instance
from resumebench.evaluation.apps import tasks_evidence as te
from scripts.tasks.fixture import FixtureError, restore_operations, seed_operations
from tests.apps.tasks.test_resumebench_tasks_evidence import connection, rule, seed, snapshot
from tests.apps.tasks.test_resumebench_tasks_fixture import DEVICE_TIMESTAMP_MS, execute
from tests.paths import PROJECT_ROOT

COMPLETION_INSTANCES = (2042, 2043, 2080, 2081)


def seeded(task_id):
    db = connection()
    seed(db, 2016)
    before = snapshot(db)
    manifest, operations, expected = seed_operations(before, task_id, timestamp_ms=DEVICE_TIMESTAMP_MS)
    execute(db, before, operations)
    initial = snapshot(db)
    assert initial["tables"] == expected["tables"]
    return db, manifest, initial


def completed(initial, manifest):
    result = deepcopy(initial)
    target_ids = {r["_id"] for r in manifest["tasks"] if r["title"] in te.TASKS[manifest["task_id"]]["targets"]}
    for row in result["tables"]["tasks"]:
        if row["_id"] in target_ids:
            row.update(completed=DEVICE_TIMESTAMP_MS + 1000, modified=DEVICE_TIMESTAMP_MS + 1000)
    return result


class TasksCompletionInstanceTests(unittest.TestCase):
    def score(self, tid, initial, current):
        return te.check_tasks(rule(tid, "goal"), {"tasks_snapshot": current,
                    "initial_tasks_snapshot": initial})["status"]

    def test_initial_never_passes_goal_and_both_original_targets_are_required(self):
        for tid in COMPLETION_INSTANCES:
            with self.subTest(task_id=tid):
                db, manifest, initial = seeded(tid)
                self.addCleanup(db.close)
                self.assertEqual(te.check_tasks(rule(tid, "initial"), {"tasks_snapshot": initial})["status"], "true")
                self.assertEqual(self.score(tid, initial, initial), "false")
                final = completed(initial, manifest)
                self.assertEqual(self.score(tid, initial, final), "true")
                self.assertEqual(te.check_tasks(rule(tid, "checkpoint"), {"tasks_snapshot": final})["status"], "true")
                for title in te.TASKS[tid]["targets"]:
                    reverted = deepcopy(final)
                    next(r for r in reverted["tables"]["tasks"] if r["title"] == title)["completed"] = 0
                    self.assertEqual(self.score(tid, initial, reverted), "false")
                    self.assertEqual(te.check_tasks(rule(tid, "checkpoint"), {"tasks_snapshot": reverted})["status"], "false")

    def test_wrong_object_or_protected_state_cannot_substitute_for_completion(self):
        for tid in COMPLETION_INSTANCES:
            db, manifest, initial = seeded(tid)
            self.addCleanup(db.close)
            final = completed(initial, manifest)
            changes = ((te.TASKS[tid]["targets"][0], "remoteId", "replacement-object"),
                       (te.TASKS[tid]["keeper"], "completed", DEVICE_TIMESTAMP_MS + 1000),
                       (te.TASKS[tid]["keeper"], "notes", "undeclared change"),
                       (te.TASKS[2016]["keeper"], "title", "changed unrelated task"))
            for title, field, value in changes:
                with self.subTest(task_id=tid, field=field, title=title):
                    wrong = deepcopy(final)
                    next(r for r in wrong["tables"]["tasks"] if r["title"] == title)[field] = value
                    self.assertEqual(self.score(tid, initial, wrong), "false")

    def test_missing_completion_evidence_and_unknown_operation_fail_closed(self):
        db, manifest, initial = seeded(2042)
        self.addCleanup(db.close)
        final = completed(initial, manifest)
        del next(r for r in final["tables"]["tasks"] if r["title"] == te.TASKS[2042]["targets"][0])["completed"]
        with self.assertRaises(te.TasksEvidenceError):
            self.score(2042, initial, final)
        with self.assertRaises(te.TasksEvidenceError):
            te.validate_tasks_rule(rule(9999, "goal"))
        # A future dict entry must not accidentally pass without an operation.
        with patch.dict(te.TASKS, {9999: deepcopy(te.TASKS[2042])}):
            with self.assertRaisesRegex(te.TasksEvidenceError, "unsupported_tasks_goal_operation"):
                self.score(9999, initial, initial)

    def test_restore_only_owned_completion_fields_and_original_ids(self):
        for tid in COMPLETION_INSTANCES:
            db, manifest, initial = seeded(tid)
            self.addCleanup(db.close)
            self.assertEqual({r["created"] for r in manifest["tasks"]}, {DEVICE_TIMESTAMP_MS})
            final = completed(initial, manifest)
            operations, expected = restore_operations(final, deepcopy(manifest))
            self.assertEqual(expected["tables"], initial["tables"])
            self.assertEqual(len(operations), 2)
            self.assertTrue(all(op.startswith("UPDATE tasks SET completed=") for op in operations))
            wrong = deepcopy(final)
            next(r for r in wrong["tables"]["tasks"] if r["title"] == te.TASKS[tid]["targets"][0])["remoteId"] = "replacement"
            with self.assertRaises(FixtureError):
                restore_operations(wrong, manifest)

    def test_public_reference_actions_bind_instance_titles_and_shared_budget(self):
        for tid in COMPLETION_INSTANCES:
            record = get_instance(tid)
            for mode, count in (("no_takeover", 3), ("takeover", 4)):
                plan = json.loads((PROJECT_ROOT / f"scripts/tasks/reference/{tid}-{mode}.json").read_text())
                self.assertEqual((plan["task_id"], plan["mode"], len(plan["steps"])), (tid, mode, count))
                if mode == "takeover": self.assertEqual(plan["scenario_id"], record["scenario_id"])
                actions = [step["selector"]["ancestor"]["descendant"]["equals"]["text"]
                           for step in plan["steps"] if "selector" in step]
                expected = te.TASKS[tid]["targets"] + (te.TASKS[tid]["targets"][:1] if mode == "takeover" else [])
                self.assertEqual(actions, expected)
                self.assertEqual(plan["steps"][-1]["action"], {"action": "done"})


if __name__ == "__main__":
    unittest.main()

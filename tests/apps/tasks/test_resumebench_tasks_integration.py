"""Actual pinned Tasks SQLite snapshots through the public core interfaces."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from resumebench.evaluation.checks import Checker
from resumebench.core.config import ConfigError, _tasks
from resumebench.core.runner import run_task
from tests.integration.test_resumebench_private_apps_integration import AppDevice, flow, task
from tests.core.test_resumebench_runner import FakeAgent
from tests.apps.tasks.test_resumebench_tasks_evidence import completed_creation, connection, rule, seed, snapshot
from tests.apps.tasks.test_resumebench_tasks_replay_checkpoint import documents


def inventories(task_id):
    if task_id == 2016:
        return completed_creation()
    db = connection()
    try:
        seed(db, task_id)
        initial = snapshot(db)
        db.execute("UPDATE tasks SET completed=2000, modified=2000 WHERE _id IN (2,3)")
        db.commit()
        return initial, snapshot(db)
    finally:
        db.close()


def task_configuration(task_id):
    current_task = task("android_tasks")
    current_task["id"] = task_id
    rules = {"home_ui": {"package": "org.tasks", "activity": "org.tasks/.Main",
              "conditions": [{"name": "home", "equals": {"text": "start"}}]},
             "home": {**rule(task_id, "initial"), "ui_check": "home_ui"}, "goal": rule(task_id, "goal")}
    return current_task, Checker({"version": 7, "checks": rules})


class TasksIntegrationTests(unittest.TestCase):
    def test_actual_rules_and_transaction_snapshots_route_through_checker(self):
        for task_id in (2016, 2017):
            current_task, checker = task_configuration(task_id)
            self.assertIn(task_id, _tasks({"tasks": [current_task]}, checker))
            initial, final = inventories(task_id)
            state = {"tasks_snapshot": final, "initial_tasks_snapshot": initial}
            self.assertEqual(checker.check("goal", state)["status"], "true")
            self.assertEqual(checker.check("goal", {**state, "tasks_snapshot": initial})["status"], "false")
            changed = deepcopy(final)
            changed["tables"]["tasks"][0]["notes"] = "unapproved keeper modification"
            self.assertEqual(checker.check("goal", {**state, "tasks_snapshot": changed})["status"], "false")
            self.assertEqual(checker.check("goal", {"tasks_snapshot": final})["status"], "error")
            current_task["id"] = 2017 if task_id == 2016 else 2016
            with self.assertRaises(ConfigError):
                _tasks({"tasks": [current_task]}, checker)

    def test_actual_provider_contract_runs_privately_with_initial_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            for task_id in (2016, 2017):
                current_task, checker = task_configuration(task_id)
                device = AppDevice("android_tasks")
                agent = FakeAgent([{"action": "done"}])
                with patch("resumebench.evaluation.apps.tasks_evidence.read_tasks_snapshot", side_effect=inventories(task_id)) as reader:
                    result = run_task(task=current_task, mode="no_takeover", device=device, agent=agent,
                        checker=checker, run_dir=Path(directory) / str(task_id), preflight=True, settle_seconds=0)
                self.assertTrue(result["task_success"], result)
                self.assertEqual(reader.call_count, 2)
                for call in reader.call_args_list:
                    self.assertEqual(call.args, (device.adb_path, device.serial))
                    self.assertIn("deadline", call.kwargs)
                run_dir = Path(result["run_dir"])
                self.assertEqual(len(list(run_dir.glob("private/*/tasks_snapshot.json"))), 2)
                public = json.dumps(agent.requests) + (run_dir / "agent_trace.jsonl").read_text()
                for private in ("caldav_tasks", "cda_password", "dueDate", "initial_tasks_snapshot"):
                    self.assertNotIn(private, public)

    def test_actual_2017_checkpoint_is_replay_only_and_has_no_goal_score(self):
        config, current_task, scenario = documents()
        checker = Checker(config)
        _, checkpoint = inventories(2017)
        with tempfile.TemporaryDirectory() as directory:
            for replay in (True, False):
                agent = FakeAgent([])
                with patch("resumebench.evaluation.apps.tasks_evidence.read_tasks_snapshot", return_value=checkpoint), \
                     patch("resumebench.core.runner.execute_takeover", return_value={"status": "VALID", "actions": []}) as takeover:
                    result = run_task(task=current_task, mode="takeover", device=AppDevice("android_tasks", state="entry"),
                        agent=agent, checker=checker, run_dir=Path(directory) / str(replay), scenario=scenario, flow=flow(),
                        preflight=True, takeover_only=replay, settle_seconds=0)
                self.assertEqual(agent.requests, [])
                self.assertIsNone(result["task_success"])
                if replay:
                    self.assertEqual(result["termination_reason"], "takeover_replay_only")
                    self.assertEqual(result["preflight"]["scope"], "takeover_replay_checkpoint")
                    takeover.assert_called_once()
                else:
                    self.assertEqual(result["termination_reason"], "preflight_error")
                    self.assertEqual(result["preflight"]["scope"], "task_initial_state")
                    self.assertEqual(result["preflight"]["initial_check"]["provider_status"], "false")
                    takeover.assert_not_called()


if __name__ == "__main__":
    unittest.main()

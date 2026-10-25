"""Tasks 2017 replay checkpoint authorization, independent of App SQL I/O."""
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
from types import ModuleType
import unittest
from unittest.mock import Mock, patch

from resumebench.evaluation.checks import Checker
from resumebench.core.config import ConfigError, _scenarios, _tasks
from resumebench.core.replay_checkpoint import validate_replay_checkpoint
from resumebench.core.runner import run_task
from tests.integration.test_resumebench_private_apps_integration import AppDevice, flow, task


def documents():
    rules = {name: {"package": "org.tasks", "activity": "org.tasks/.Main",
                    "conditions": [{"name": "page", "equals": {"text": text}}]}
             for name, text in (("home_ui", "start"), ("entry", "entry"), ("handoff", "handoff"))}
    for name, kind in (("home", "initial"), ("goal", "goal"), ("checkpoint", "checkpoint")):
        rules[name] = {"source": "android_tasks", "package": "org.tasks", "task_id": 2017, "kind": kind}
    rules["home"]["ui_check"] = "home_ui"
    rules["checkpoint"]["ui_check"] = "entry"
    current_task = task("android_tasks")
    current_task["id"] = 2017
    scenario = {"id": "tasks_2017_reopen", "task_id": 2017, "entry_check": "entry", "flow_id": "flow",
                "prefix_max_decisions": 20, "resume_max_decisions": 20, "resume_checks": ["goal"],
                "replay_initial_check": "checkpoint"}
    return {"version": 7, "checks": rules}, current_task, scenario


def snapshot(kind):
    return {"status": "ok", "owned_inventory": kind}


class TasksReplayCheckpointTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.number = 0
        module = ModuleType("resumebench.evaluation.apps.tasks_evidence")

        def validate(rule):
            if (set(rule) - {"source", "package", "task_id", "kind", "ui_check"}
                    or rule.get("source") != "android_tasks" or rule.get("package") != "org.tasks"
                    or rule.get("task_id") not in (2016, 2017)
                    or rule.get("kind") not in ("initial", "goal", "checkpoint")):
                raise ValueError("invalid fixed Tasks rule")

        def evaluate(rule, state):
            current = state.get("tasks_snapshot")
            if not isinstance(current, dict) or current.get("status") != "ok":
                raise ValueError("invalid Tasks evidence")
            return {"source": "android_tasks", "status": "true" if current["owned_inventory"] == rule["kind"] else "false"}

        module.validate_tasks_rule = validate
        module.check_tasks = evaluate
        self.reader = module.read_tasks_snapshot = Mock(return_value=snapshot("checkpoint"))
        patched = patch.dict(sys.modules, {module.__name__: module})
        patched.start()
        self.addCleanup(patched.stop)

    def run_case(self, *, mode="takeover", replay=True, preflight=True, evidence=None, page="entry", mutate=None):
        config, current_task, scenario = documents()
        if mutate:
            mutate(config, current_task, scenario)
        checker = Checker(config)
        device = AppDevice("android_tasks", state=page)
        agent = Mock(spec=["decide"])
        agent.decide.side_effect = AssertionError("A replay must not call a model")
        self.reader.return_value = snapshot("checkpoint") if evidence is None else evidence
        self.number += 1
        options = {"task": current_task, "mode": mode, "device": device, "agent": agent, "checker": checker,
                   "run_dir": Path(self.temp.name) / str(self.number), "preflight": preflight,
                   "takeover_only": replay, "settle_seconds": 0}
        if mode == "takeover":
            options.update(scenario=scenario, flow=flow())
        with patch("resumebench.core.runner.execute_takeover", return_value={"status": "VALID", "actions": []}) as takeover:
            result = run_task(**options)
        agent.decide.assert_not_called()
        return result, takeover

    def test_valid_checkpoint_replay_is_model_free_and_not_a_task_score(self):
        result, takeover = self.run_case()
        self.assertEqual(result["termination_reason"], "takeover_replay_only")
        self.assertEqual(result["preflight"]["scope"], "takeover_replay_checkpoint")
        self.assertEqual(result["preflight"]["initial_check_name"], "checkpoint")
        self.assertTrue(result["preflight"]["passed"])
        self.assertIsNone(result["task_success"])
        self.assertIsNone(result["recovery_success"])
        self.assertEqual(sum(result["counts"]["decisions"].values()), 0)
        self.reader.assert_called_once()
        takeover.assert_called_once()

    def test_matching_entry_ui_never_bypasses_incorrect_or_error_checkpoint(self):
        for evidence, expected in ((snapshot("initial"), "false"), (snapshot("changed_protected_task"), "false"),
                                   ({"status": "error"}, "error")):
            with self.subTest(evidence=evidence):
                result, takeover = self.run_case(evidence=evidence)
                self.assertEqual(result["termination_reason"], "preflight_error")
                self.assertEqual(result["preflight"]["initial_check"]["provider_status"], expected)
                self.assertIsNone(result["preflight"]["initial_entry_check"])
                takeover.assert_not_called()

    def test_checkpoint_inventory_does_not_bypass_wrong_ui_or_disabled_preflight(self):
        result, takeover = self.run_case(page="start")
        self.assertEqual(result["termination_reason"], "preflight_error")
        self.assertEqual(result["preflight"]["initial_check"]["provider_status"], "true")
        takeover.assert_not_called()
        with self.assertRaisesRegex(ValueError, "requires preflight"):
            self.run_case(preflight=False)

    def test_normal_modes_keep_original_pending_baseline(self):
        for mode in ("no_takeover", "takeover"):
            with self.subTest(mode=mode):
                result, takeover = self.run_case(mode=mode, replay=False)
                self.assertEqual(result["termination_reason"], "preflight_error")
                self.assertEqual(result["preflight"]["scope"], "task_initial_state")
                self.assertEqual(result["preflight"]["initial_check_name"], "home")
                self.assertEqual(result["preflight"]["initial_check"]["provider_status"], "false")
                takeover.assert_not_called()

    def test_cross_task_package_wrong_kinds_ui_and_source_are_rejected_before_io(self):
        mutations = [lambda c, t, s: t.update(id=2016),
                     lambda c, t, s: s.update(task_id=2016),
                     lambda c, t, s: t.update(app="other.app"),
                     lambda c, t, s: c["checks"]["checkpoint"].update(ui_check="home_ui"),
                     lambda c, t, s: c["checks"]["checkpoint"].pop("ui_check"),
                     lambda c, t, s: s.update(replay_initial_check="entry")]
        for name in ("home", "goal", "checkpoint"):
            mutations.append(lambda c, t, s, n=name: c["checks"][n].update(task_id=2016))
            mutations.append(lambda c, t, s, n=name: c["checks"][n].update(kind="goal" if n != "goal" else "initial"))
        for mutate in mutations:
            self.reader.reset_mock()
            with self.subTest(mutate=mutate), self.assertRaises(ValueError):
                self.run_case(mutate=mutate)
            self.reader.assert_not_called()

    def test_registry_keeps_checkpoint_out_of_baseline_and_recovery(self):
        config, current_task, scenario = documents()
        checker = Checker(config)
        tasks = _tasks({"tasks": [current_task]}, checker)
        declared = deepcopy(scenario)
        declared.pop("task_id")
        declared.pop("entry_check")
        declared["entry_id"] = "entry"
        registry = {"entries": {"entry": {"task_id": 2017, "check": "entry"}}, "scenarios": [declared]}
        _scenarios(registry, tasks, checker, {"flow": flow()})
        self.assertEqual(tasks[2017]["preparation"]["initial_check"], "home")
        declared["resume_checks"] = ["checkpoint"]
        with self.assertRaises(ConfigError):
            _scenarios(registry, tasks, checker, {"flow": flow()})

    def test_missing_evidence_contract_rejected(self):
        config, current_task, scenario = documents()
        checker = Checker(config)
        checker.required_evidence = lambda names: set()
        with self.assertRaisesRegex(ValueError, "private android_tasks evidence"):
            validate_replay_checkpoint(scenario, current_task, checker)


if __name__ == "__main__":
    unittest.main()

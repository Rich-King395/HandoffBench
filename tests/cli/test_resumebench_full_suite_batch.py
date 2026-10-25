"""Combined baselines bind every restoration to its frozen task component."""
from contextlib import nullcontext, redirect_stdout
from copy import deepcopy
import io
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from resumebench.environments import baseline
from resumebench.core.numbering import retired_instances
from scripts import run_resumebench_batch as batch
from scripts import run_resumebench_acceptance as acceptance
from scripts import qualify_resumebench_environment as qualification
from tests.cli.environment_fixtures import baseline_file
from tests.cli.test_resumebench_batch_environment import FakeManager
from tests.cli.test_resumebench_acceptance import dummy_plan, restore_receipt


class ContextBackend:
    def __init__(self):
        self.task_context = None
        self.selected = []

    def set_task_context(self, task_id):
        self.selected.append(task_id)
        self.task_context = {"task_id": task_id,
                             "component": baseline.full_suite_component_for_task(task_id)}


class WrongContextManager(FakeManager):
    def __init__(self, environment):
        super().__init__(environment, [])
        self.backend = ContextBackend()

    def restore(self, *args, **kwargs):
        result = super().restore(*args, **kwargs)
        result["backend"] = {"task_context": {"task_id": 2100,
            "component": "reading_translation_offline_v4"}}
        return result


class FullSuiteBatchTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.path = baseline_file(self.root, profile="full_suite_v1")
        self.guard = patch.object(batch.subprocess, "Popen",
                                  side_effect=AssertionError("unexpected process/device/model"))
        self.guard.start()
        self.addCleanup(self.guard.stop)

    def plan(self, *selection):
        return batch.build_plan(batch.parser().parse_args([
            "--device", "emulator-5998", "--environment-baseline", str(self.path),
            "--output-dir", str(self.root / "batch"), *selection]))

    def test_v1_explicit_scope_keeps_177_tasks_18_apps_and_354_trials(self):
        public_ids = sorted(set(range(1,202)) - {r["instance_id"] for r in retired_instances().values()})
        plan, _ = self.plan("--tasks", *map(str, public_ids))
        self.assertEqual(len(plan["task_ids"]), 177)
        retired = retired_instances()
        self.assertEqual(set(plan["instance_ids"]), set(range(1, 202)) -
                         {record["instance_id"] for record in retired.values()})
        self.assertFalse(set(plan["task_ids"]) & set(retired))
        self.assertEqual(len(plan["environment"]["baseline"]["allowed_task_ids"]), 201)
        self.assertEqual(len({trial["app"] for trial in plan["trials"]}), 18)
        self.assertEqual(plan["scenario_policy"], "first")
        self.assertEqual(len(plan["trials"]), 354)
        self.assertEqual(sum(trial["mode"] == "no_takeover" for trial in plan["trials"]), 177)
        self.assertEqual(sum(trial["mode"] == "takeover" for trial in plan["trials"]), 177)
        primary = {5: "contacts_2004_fill_email", 7: "calendar_2006_set_start",
                   14: "markor_2013_browse_weekend", 15: "filemanager_2014_move_first_booking"}
        for public_id, scenario_id in primary.items():
            selected = [trial["scenario_id"] for trial in plan["trials"]
                        if trial["instance_id"] == public_id and trial["mode"] == "takeover"]
            self.assertEqual(selected, [scenario_id])
        components = set()
        for trial in plan["trials"]:
            expected = {"task_id": trial["task_id"],
                        "component": baseline.full_suite_component_for_task(trial["task_id"])}
            self.assertEqual(trial["environment"]["task_context"], expected)
            components.add(expected["component"])
        self.assertEqual(components, set(baseline.FULL_SUITE_COMPONENT_PROFILES))
        self.assertFalse((self.root / "batch").exists())

    def test_qualification_v1_scope_keeps_active_contexts_and_177_baseline_cases(self):
        plan, _ = qualification.build_plan(qualification.parser().parse_args([
            "--tasks", *map(str, sorted(set(range(1,202)) - {r["instance_id"] for r in retired_instances().values()})),
            "--baseline", str(self.path), "--device", "emulator-5998",
            "--output-dir", str(self.root / "qualification")]))
        self.assertEqual(len(plan["task_ids"]), 177)
        self.assertEqual(len(plan["trials"]), 177)
        for trial in plan["trials"]:
            self.assertEqual(batch.environment_task_context(plan, trial),
                             trial["environment"]["task_context"])
            self.assertEqual(trial["environment"]["verification_level"], "full")

    def test_each_component_selected_before_its_matching_receipt_is_accepted(self):
        plan, _ = self.plan("--task-id-space", "legacy", "--tasks", "2001", "2054", "2082", "2100", "2102",
                            "--modes", "no_takeover")
        manager = SimpleNamespace(backend=ContextBackend())
        for trial in plan["trials"]:
            batch.select_environment_task_context(manager, plan, trial)
            expected = trial["environment"]["task_context"]
            self.assertEqual(manager.backend.task_context, expected)
            batch.verify_environment_task_context({"backend": {"task_context": dict(expected)}}, plan, trial)
        self.assertEqual(manager.backend.selected, [2001, 2054, 2082, 2100, 2102])

    def test_unknown_or_changed_planned_context_rejected_before_backend_selection(self):
        plan, _ = self.plan("--task-id-space", "legacy", "--tasks", "2001", "--modes", "no_takeover")
        for mutation in (lambda trial: trial.update(task_id=999999),
                         lambda trial: trial.update(task_id=True),
                         lambda trial: trial["environment"].pop("task_context"),
                         lambda trial: trial["environment"]["task_context"].update(component="online_v3"),
                         lambda trial: trial["environment"]["task_context"].update(task_id=2002)):
            with self.subTest(mutation=mutation):
                trial = deepcopy(plan["trials"][0])
                mutation(trial)
                backend = Mock()
                with self.assertRaises(batch.BatchError):
                    batch.select_environment_task_context(SimpleNamespace(backend=backend), plan, trial)
                backend.set_task_context.assert_not_called()

    def test_wrong_backend_selection_and_missing_or_wrong_receipts_rejected(self):
        plan, _ = self.plan("--task-id-space", "legacy", "--tasks", "2001", "--modes", "no_takeover")
        trial = plan["trials"][0]
        backend = Mock(task_context={"task_id": 2002, "component": "catalog_v13"})
        with self.assertRaises(batch.BatchError):
            batch.select_environment_task_context(SimpleNamespace(backend=backend), plan, trial)
        for receipt in ({}, {"backend": {}}, {"backend": None},
                        {"backend": {"task_context": {"task_id": 2002, "component": "catalog_v13"}}},
                        {"backend": {"task_context": {"task_id": 2001, "component": "online_v3"}}}):
            with self.subTest(receipt=receipt), self.assertRaises(batch.BatchError):
                batch.verify_environment_task_context(receipt, plan, trial)

    def test_legacy_profiles_need_no_backend_context_and_keep_their_allowlist(self):
        self.path = baseline_file(self.root, profile="catalog_v13")
        plan, _ = self.plan("--task-id-space", "legacy", "--tasks", "2001", "--modes", "no_takeover")
        trial = plan["trials"][0]
        self.assertNotIn("task_context", trial["environment"])
        batch.select_environment_task_context(SimpleNamespace(), plan, trial)
        batch.verify_environment_task_context({}, plan, trial)
        with self.assertRaises(batch.BatchError):
            self.plan("--all")

    def test_model_batch_rejects_wrong_context_before_preparation(self):
        plan, contexts = self.plan("--task-id-space", "legacy", "--tasks", "2001", "--modes", "no_takeover")
        manager = WrongContextManager(plan["environment"])
        executor = Mock(side_effect=AssertionError("preparation must not run"))
        with patch.object(batch, "device_lock", return_value=nullcontext(41)), redirect_stdout(io.StringIO()):
            code, summary = batch.run_plan(plan, contexts, executor=executor,
                                           environment_factory=lambda _: manager)
        self.assertEqual(code, 2)
        self.assertEqual(manager.backend.selected, [2001])
        self.assertEqual(manager.calls, 1)
        self.assertIn("task context", summary["trials"][0]["error"]["message"])
        self.assertIsNone(manager.binding)
        executor.assert_not_called()

    def test_qualification_rejects_wrong_context_before_preparation(self):
        plan, contexts = qualification.build_plan(qualification.parser().parse_args([
            "--task-id-space", "legacy", "--tasks", "2001", "--baseline", str(self.path),
            "--device", "emulator-5998", "--output-dir", str(self.root / "qualification")]))
        manager = WrongContextManager(plan["environment"])
        executor = Mock(side_effect=AssertionError("preparation must not run"))
        with patch.object(batch, "device_lock", return_value=nullcontext(41)), redirect_stdout(io.StringIO()):
            code, summary = qualification.run_plan(plan, contexts, executor=executor,
                                                   environment_factory=lambda _: manager)
        self.assertEqual(code, 2)
        self.assertEqual(manager.backend.selected, [2001])
        self.assertEqual(manager.calls, 1)
        self.assertIn("task context", summary["trials"][0]["error"]["message"])
        executor.assert_not_called()

    def test_acceptance_selects_context_and_rejects_wrong_receipt_before_prepare(self):
        plan = dummy_plan(self.root / "acceptance")
        plan["environment"]["baseline"] = {"profile": "full_suite_v1"}
        trial = plan["trials"][0]
        trial["environment"] = {"task_context": {"task_id": 2017, "component": "catalog_v13"}}
        manager = Mock()
        manager.backend = ContextBackend()
        manager.restore.return_value = {**restore_receipt(), "backend": {
            "task_context": {"task_id": 2100, "component": "reading_translation_offline_v4"}}}
        with patch.object(batch, "device_lock", return_value=nullcontext(41)), \
             patch.object(batch, "create_environment", return_value=manager), \
             patch.object(batch, "execute_stage") as execute, redirect_stdout(io.StringIO()):
            code = acceptance.run_plan(plan, {})
        self.assertEqual(code, 2)
        self.assertEqual(manager.backend.selected, [2017])
        manager.restore.assert_called_once()
        manager.begin_trial.assert_not_called()
        execute.assert_not_called()


if __name__ == "__main__":
    unittest.main()

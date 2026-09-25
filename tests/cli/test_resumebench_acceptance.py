"""Model-free acceptance keeps provenance, success and recovery boundaries."""
from contextlib import nullcontext, redirect_stdout
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from scripts import run_resumebench_acceptance as acceptance
from scripts import run_resumebench_batch as batch
from resumebench.core.numbering import NUMBERING_PATH, NUMBERING_VERSION, instance_id


def dummy_plan(directory, *, trials=1):
    environment = {"baseline_id": "test-baseline", "verification_level": "light",
                   "reset_policy": "before_each_trial"}
    items = []
    for i in range(trials):
        name = f"test-{i}"
        root = Path(directory) / name
        items.append({"id": name, "task_id": 2017, "mode": "no_takeover", "kind": "reference",
                      "repetition": 1, "scenario_id": None, "stages": {
                          "environment_restore_before": {"output": str(root / "restore")},
                          "prepare": {"output": str(root / "prepare"),
                                      "lifecycle": {"adapter": "apps_v1", "state": "baseline"}},
                          "run": {"output": str(root / "run")}}})
    return {"directory": str(directory), "device": "emulator-test", "environment": environment,
            "trials": items, "sources": []}


def restore_receipt():
    return {"passed": True, "status": "ok", "scope": "environment_reset", "baseline_id": "test-baseline",
            "device_serial": "emulator-test", "needs_recovery": False, "generation": "generation-1",
            "verification_level": "light"}


class AcceptancePlanningTests(unittest.TestCase):
    def test_defaults_are_explicit_model_free_kinds_and_three_replays(self):
        args = acceptance.parser().parse_args(["--tasks", str(instance_id(2042)), "--device", "emulator-test",
                    "--baseline", "/tmp/baseline.json", "--output", "/tmp/acceptance"])
        self.assertEqual(args.task_id_space, "public")
        self.assertEqual(args.kinds, ["reference", "replay"])
        self.assertEqual(args.replay_repetitions, 3)

    def test_plan_replaces_all_model_commands_and_freezes_reference_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            args = acceptance.parser().parse_args(["--tasks", str(instance_id(2042)), "--device", "emulator-test",
                    "--baseline", str(root / "baseline.json"), "--output", str(root / "output")])
            captured = []
            def plan(formal):
                captured.append(formal)
                result = dummy_plan(formal.output_dir, trials=0)
                result.update(schema_version=2, task_ids=[2042])
                for rep in range(1, formal.repetitions + 1):
                    for mode in formal.modes:
                        scenario = None if mode == "no_takeover" else "tasks_2042_reopen_completed_item"
                        result["trials"].append({"task_id": 2042, "mode": mode, "repetition": rep,
                            "scenario_id": scenario, "stages": {"run": {
                                "output": str(root / mode / str(rep)), "argv": ["python", "main.py",
                                    "--agent", "qwen", *(["--replay-takeover"] if mode == "replay" else [])]}}})
                return result, {2042: {"recipe": {"adapter": "apps_v1"}}}
            with patch.object(batch, "build_plan", side_effect=plan):
                result, _ = acceptance.build_plan(args)
            self.assertEqual(len(result["trials"]), 5)
            self.assertEqual([t["kind"] for t in result["trials"]], ["reference", "reference", "replay", "replay", "replay"])
            for trial in result["trials"]:
                argv = trial["stages"]["run"]["argv"]
                self.assertNotIn("--agent", argv)
                if trial["kind"] == "reference":
                    self.assertIn("--plan", argv)
                    self.assertEqual(argv[argv.index("--device") + 1], "emulator-test")
                    self.assertIn(trial["reference_plan"], {s["path"] for s in result["sources"]})
                else: self.assertIn("--replay-takeover", argv)
            self.assertFalse(args.output.exists())
            self.assertEqual(captured[0].on_task_error, "stop")
            self.assertEqual(captured[0].tasks, [2042])
            self.assertEqual(captured[0].task_id_space, "legacy")
            self.assertEqual(result["task_id_space"], "legacy")
            self.assertEqual(result["selection_id_space"], "public")
            self.assertEqual(result["numbering_version"], NUMBERING_VERSION)
            self.assertTrue(all(t["instance_id"] == instance_id(2042) for t in result["trials"]))
            self.assertIn(str(NUMBERING_PATH.resolve()), {source["path"] for source in result["sources"]})

    def test_legacy_ids_require_an_explicit_selection_space(self):
        common = ["--device", "emulator-test", "--baseline", "/tmp/baseline.json",
                  "--output", "/tmp/acceptance"]
        with patch.object(batch, "build_plan") as build:
            with self.assertRaisesRegex(ValueError, "public instance"):
                acceptance.build_plan(acceptance.parser().parse_args(["--tasks", "2042", *common]))
            build.assert_not_called()
        args = acceptance.parser().parse_args(["--tasks", "157", "--task-id-space", "legacy", *common])
        with patch.object(batch, "build_plan", side_effect=RuntimeError("captured")) as build:
            with self.assertRaisesRegex(RuntimeError, "captured"):
                acceptance.build_plan(args)
        self.assertEqual(build.call_args.args[0].tasks, [157])
        self.assertEqual(build.call_args.args[0].task_id_space, "legacy")

    def test_missing_or_different_scenario_reference_is_rejected(self):
        context = {"recipe": {"adapter": "apps_v1"}}
        with self.assertRaisesRegex(batch.BatchError, "scenario"):
            acceptance.reference_path(context, {"task_id": 2042, "mode": "takeover", "scenario_id": "wrong"})
        with patch.object(acceptance, "adapter", return_value=SimpleNamespace(
                helper_path=lambda _: acceptance.ROOT / "scripts/tasks/prepare_tasks.py")):
            with self.assertRaisesRegex(batch.BatchError, "Missing maintained reference"):
                acceptance.reference_path(context, {"task_id": 9999, "mode": "no_takeover", "scenario_id": None})

    def test_duplicate_kinds_rejected_before_any_batch_planning(self):
        args = acceptance.parser().parse_args(["--tasks", str(instance_id(2042)), "--device", "emulator-test",
                    "--baseline", "/tmp/baseline.json", "--output", "/tmp/acceptance",
                    "--kinds", "replay", "replay"])
        with patch.object(batch, "build_plan") as build:
            with self.assertRaises(batch.BatchError): acceptance.build_plan(args)
            build.assert_not_called()

    def test_validate_only_never_runs_or_creates_output(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / "acceptance"
            plan = {"task_ids": [2042], "trials": [{"kind": "reference"}, {"kind": "replay"}]}
            with patch.object(acceptance, "build_plan", return_value=(plan, {})), \
                 patch.object(acceptance, "run_plan") as run, redirect_stdout(io.StringIO()):
                code = acceptance.main(["--tasks", str(instance_id(2042)), "--device", "emulator-test",
                        "--baseline", str(Path(directory) / "baseline.json"), "--output", str(out), "--validate-only"])
            self.assertEqual(code, 0)
            run.assert_not_called()
            self.assertFalse(out.exists())


class AcceptanceReferenceVerificationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / "run-id/result.json"
        self.path.parent.mkdir()
        self.reference = {"task_id": 2042, "mode": "no_takeover", "steps": [{"action": {"action": "done"}}]}
        self.reference_path = self.root / "reference.json"
        self.reference_path.write_text(json.dumps(self.reference))
        self.budgets = {"task": 20, "prefix": None, "resume": None}
        self.trial = {"reference_plan": str(self.reference_path), "task_id": 2042, "mode": "no_takeover",
                      "scenario_id": None, "budgets": self.budgets}
        self.context = {"task": {"id": 2042}, "device": "emulator-test",
                        "suite": {"checks": SimpleNamespace(config={"checks": {}})}}
        self.config = {"task": self.context["task"], "mode": "no_takeover", "checks": {"checks": {}},
                       "scenario": None, "flow": None, "budgets": self.budgets,
                       "budget_policy": batch.BUDGET_POLICY, "actual_environment": {"serial": "emulator-test"},
                       "metadata": {"scope": acceptance.SCOPE, "agent": {"name": "deterministic_reference"},
                            "model_calls": 0, "plan": self.reference,
                            "plan_sha256": hashlib.sha256(self.reference_path.read_bytes()).hexdigest(),
                            "observation_profile": "public_ui_active_window"}}
        self.report = {"scope": acceptance.SCOPE, "task_id": 2042, "mode": "no_takeover", "scenario_id": None,
                       "run_id": "run-id", "run_dir": str(self.path.parent), "budgets": self.budgets,
                       "budget_policy": batch.BUDGET_POLICY, "model_calls": 0, "task_success": True,
                       "evaluation_status": "ok", "task_check": {"status": "true"},
                       "termination_reason": "agent_done", "agent_done": True, "reference_steps_consumed": 1,
                       "session_cleanup": {"status": "ok"}, "takeover_status": "NOT_APPLICABLE", "recovery_success": None,
                       "counts": {"decisions": {"task": 1, "prefix": 0, "resume": 0},
                                  "agent_gui_actions": 0, "takeover_actions": 0}}

    def verify(self, report=None, config=None, code=0):
        (self.path.parent / "config.json").write_text(json.dumps(self.config if config is None else config))
        self.path.write_text(json.dumps(self.report if report is None else report))
        acceptance.verify_reference(self.path, self.report if report is None else report, code, self.trial, self.context)

    def test_exact_reference_report_passes(self):
        self.verify()

    def test_goal_or_identity_or_completion_mismatch_is_never_success(self):
        for field, value in (("task_id", 2043), ("mode", "takeover"), ("task_success", False),
                 ("evaluation_status", "error"), ("agent_done", False), ("reference_steps_consumed", 0),
                 ("session_cleanup", {"status": "error"}), ("model_calls", 1),
                 ("takeover_status", "VALID"), ("error", {"message": "failed"})):
            with self.subTest(field=field):
                report = deepcopy(self.report); report[field] = value
                with self.assertRaises(batch.BatchError): self.verify(report=report)
        with self.assertRaises(batch.BatchError): self.verify(code=1)

    def test_preflight_failure_reports_original_reason_before_step_count(self):
        report = deepcopy(self.report)
        report.update(termination_reason="preflight_error", error={"type": "ValueError", "message": "Initial page is not ready"},
                      task_success=None, agent_done=False, reference_steps_consumed=0)
        report["counts"]["decisions"]["task"] = 0
        original = deepcopy(report)
        with self.assertRaisesRegex(batch.BatchError, r"Reference task 2042 failed: preflight_error, ValueError") as raised:
            self.verify(report=report, code=1)
        self.assertIn(str(self.path), str(raised.exception))
        self.assertEqual(report, original)
        self.assertEqual(json.loads(self.path.read_text()), original)

    def test_error_with_zero_exit_still_reports_failure(self):
        report = deepcopy(self.report)
        report["error"] = {"type": "RuntimeError", "message": "failed"}
        report["termination_reason"] = "agent_error"
        report["counts"]["decisions"]["task"] = 0
        with self.assertRaisesRegex(batch.BatchError, r"agent_error, RuntimeError \(exit 0\)"):
            self.verify(report=report)

    def test_failed_preflight_without_environment_still_identifies_its_error(self):
        report = deepcopy(self.report)
        report.update(termination_reason="preflight_error", error={"type": "DeviceError", "message": "not ready"})
        config = deepcopy(self.config); config.pop("actual_environment")
        with self.assertRaisesRegex(batch.BatchError, "preflight_error, DeviceError"):
            self.verify(report=report, config=config, code=1)

    def test_nonzero_exit_without_error_is_still_a_failure(self):
        report = deepcopy(self.report)
        report["termination_reason"] = "budget_exhausted"
        with self.assertRaisesRegex(batch.BatchError, r"budget_exhausted, unknown \(exit 1\)"):
            self.verify(report=report, code=1)

    def test_diagnostic_does_not_copy_raw_error_message_or_untyped_labels(self):
        report = deepcopy(self.report)
        report.update(termination_reason={"unsafe": "SECRET"},
                      error={"type": "Unsafe\nSECRET", "message": "SECRET token=value and raw log"})
        with self.assertRaises(batch.BatchError) as raised:
            self.verify(report=report, code=1)
        self.assertIn("unknown, unknown", str(raised.exception))
        self.assertNotIn("SECRET", str(raised.exception))
        self.assertEqual(json.loads(self.path.read_text()), report)

    def test_success_path_still_requires_every_reference_step(self):
        report = deepcopy(self.report)
        report["counts"]["decisions"]["task"] = 0
        with self.assertRaisesRegex(batch.BatchError, "decision count differs"):
            self.verify(report=report)

    def test_failed_report_cannot_bypass_trial_identity_checks(self):
        report = deepcopy(self.report)
        report.update(task_id=2043, error={"type": "ValueError", "message": "failed"})
        with self.assertRaisesRegex(batch.BatchError, "result identity differs"):
            self.verify(report=report, code=1)

    def test_wrong_device_frozen_plan_or_model_identity_rejected(self):
        for variation in ("device", "plan", "agent", "hash", "observation", "budget"):
            with self.subTest(variation=variation):
                config = deepcopy(self.config)
                if variation == "device": config["actual_environment"]["serial"] = "other"
                elif variation == "plan": config["metadata"]["plan"]["task_id"] = 2043
                elif variation == "agent": config["metadata"]["agent"]["name"] = "qwen"
                elif variation == "hash": config["metadata"]["plan_sha256"] = "wrong"
                elif variation == "observation": config["metadata"]["observation_profile"] = "private"
                else: config["budgets"]["task"] = 21
                with self.assertRaises(batch.BatchError): self.verify(config=config)


class AcceptanceLifecycleTests(unittest.TestCase):
    def run_mocked(self, *, failure=None, numbering=None):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        out = Path(temporary.name) / "out"
        plan = dummy_plan(out, trials=2)
        if numbering is not None:
            plan["numbering_version"] = numbering["version"]
            for trial in plan["trials"]:
                trial.update(instance_id=numbering["instance_id"], numbering_version=numbering["version"])
        manager = Mock()
        manager.assert_manifest = Mock()
        manager.restore.return_value = restore_receipt()
        manager.begin_trial.return_value = {"generation": "generation-1"}
        manager.mark_prepared.return_value = {"generation": "generation-1"}
        manager.seal_result.return_value = {"path": "seal.json"}
        module = SimpleNamespace(verify_stage=Mock(return_value={"passed": True}),
                                 extract_manifest=lambda report: str(out / "owner.json"))
        contexts = {2017: {"task": {"id": 2017}, "suite": {}}}
        def collect(stage):
            path = Path(stage["output"]) / "result.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("{}")
            return path, {}
        with patch.object(acceptance, "instance_id", side_effect=AssertionError("Do not reinterpret frozen plans")), \
             patch.object(batch, "device_lock", return_value=nullcontext(41)) as lock, \
             patch.object(batch, "create_environment", return_value=manager), \
             patch.object(batch, "verify_sources"), \
             patch.object(batch, "execute_stage", side_effect=(batch.SourceIntegrityError("changed")
                           if failure == "source" else None), return_value=0) as execute_stage, \
             patch.object(batch, "collect", side_effect=collect), \
             patch.object(acceptance, "fixture_stage", side_effect=lambda stage, _: stage), \
             patch.object(acceptance, "adapter", return_value=module), \
             patch.object(acceptance, "verify_reference", side_effect=(batch.BatchError("goal failed")
                           if failure == "goal" else None)), redirect_stdout(io.StringIO()):
            code = acceptance.run_plan(plan, contexts)
        lock.assert_called_once_with("emulator-test")
        return code, json.loads((out / "summary.json").read_text()), manager, execute_stage

    def test_restores_once_per_trial_and_seals_without_after_reset(self):
        code, summary, manager, execute = self.run_mocked()
        self.assertEqual(code, 0)
        self.assertEqual(summary["status"], "COMPLETE")
        self.assertEqual(manager.restore.call_count, 2)
        self.assertEqual(manager.seal_result.call_count, 2)
        self.assertEqual(execute.call_count, 4)

    def test_summary_uses_frozen_numbering_and_does_not_label_old_plans(self):
        for numbering in (None, {"version": 7, "instance_id": 99}):
            with self.subTest(numbering=numbering):
                code, summary, _, _ = self.run_mocked(numbering=numbering)
                self.assertEqual(code, 0)
                self.assertEqual(summary["numbering_version"], numbering["version"] if numbering else None)
                for trial in summary["trials"]:
                    self.assertEqual(trial["instance_id"], numbering["instance_id"] if numbering else None)
                    self.assertEqual(trial["numbering_version"], numbering["version"] if numbering else None)

    def test_ordinary_reference_failure_is_sealed_and_stops_without_retry(self):
        code, summary, manager, execute = self.run_mocked(failure="goal")
        self.assertEqual(code, 1)
        self.assertEqual(summary["status"], "FAILED")
        self.assertEqual(manager.restore.call_count, 1)
        self.assertEqual(manager.seal_result.call_count, 1)
        self.assertEqual(execute.call_count, 2)

    def test_source_or_controller_failure_preserves_unsealed_trial(self):
        code, summary, manager, execute = self.run_mocked(failure="source")
        self.assertEqual(code, 2)
        self.assertEqual(summary["status"], "STOPPED")
        self.assertIn("seal_deferred", summary["trials"][0])
        manager.seal_result.assert_not_called()
        self.assertEqual(manager.restore.call_count, 1)
        self.assertEqual(execute.call_count, 1)

    def test_restore_receipt_must_match_device_baseline_and_clean_generation(self):
        plan = dummy_plan("/tmp/not-created")
        acceptance.verify_restore(restore_receipt(), plan)
        for key, value in (("device_serial", "other"), ("baseline_id", "other"), ("generation", None),
                           ("needs_recovery", True), ("verification_level", "full"), ("passed", False)):
            wrong = restore_receipt(); wrong[key] = value
            with self.subTest(key=key), self.assertRaises(acceptance.EnvironmentError):
                acceptance.verify_restore(wrong, plan)


if __name__ == "__main__":
    unittest.main()

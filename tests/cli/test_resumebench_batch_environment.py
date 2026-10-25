"""Environment lifecycle boundaries using local receipts and a fake manager."""
from contextlib import redirect_stdout
from copy import deepcopy
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from resumebench.batch import planning
from resumebench.core.numbering import retired_instances
from resumebench.environments import baseline
from scripts import run_resumebench_batch as batch
from tests.cli.test_resumebench_batch import RecordedFakeExecutor
from tests.cli import test_resumebench_batch_multi as multi_tests
from tests.cli.environment_fixtures import baseline_file




class FakeManager:
    def __init__(self, environment, events, fail_restore=None, fail_seal=False):
        self.environment, self.events = environment, events
        self.fail_restore, self.fail_seal = fail_restore, fail_seal
        self.generation = 0
        self.calls = 0
        self.binding = None
        self.seals = []
        self.verification_levels = []

    def restore(self, output_dir, *, reason, verification_level="full"):
        self.calls += 1
        self.verification_levels.append(verification_level)
        self.events.append(reason)
        self.generation += 1
        passed = self.calls != self.fail_restore
        return {"scope": "environment_reset", "passed": passed, "status": "ok" if passed else "error",
                "baseline_id": self.environment["baseline_id"], "device_serial": self.environment["baseline"]["device_serial"],
                "generation": str(self.generation), "needs_recovery": not passed,
                "verification_level": verification_level}

    def begin_trial(self, trial_id, *, directory):
        self.events.append("begin_trial")
        self.binding = {"trial_id": trial_id, "generation": str(self.generation)}
        return deepcopy(self.binding)

    def mark_prepared(self, manifest_path):
        self.events.append("mark_prepared")
        self.binding["manifest_path"] = str(manifest_path)
        return deepcopy(self.binding)

    def assert_manifest(self, binding):
        if binding != self.binding or binding["generation"] != str(self.generation):
            raise ValueError("old generation")

    def mark_running(self):
        self.events.append("mark_running")

    def seal_result(self, result, *, evidence_paths):
        self.events.append("seal_result")
        if self.fail_seal:
            raise OSError("offline disk failure")
        self.seals.append(deepcopy(result))
        return {"sealed": True, "evidence_paths": [str(path) for path in evidence_paths]}


class EnvironmentBatchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.baseline = baseline_file(self.root)
        self.base = ["--device", "emulator-5998", "--output-dir", str(self.root / "batch"),
                     "--environment-baseline", str(self.baseline)]
        guard = patch.object(batch.subprocess, "Popen", side_effect=AssertionError("unexpected subprocess"))
        guard.start()
        self.addCleanup(guard.stop)

    def plan(self, *extra):
        return batch.build_plan(batch.parser().parse_args(["--save-details", "--task-id-space", "legacy"] + self.base + list(extra)))

    def test_offline_pilot_plan_has_fresh_prepare_and_no_legacy_cleanup(self):
        plan, _ = self.plan("--tasks", "2001", "2002", "2013")
        self.assertEqual(len(plan["trials"]), 6)
        self.assertEqual(plan["environment"]["baseline_id"], "offline-pilot-v1")
        self.assertEqual(plan["task_error_policy"], "continue")
        self.assertIn(str(self.baseline), [source["path"] for source in plan["sources"]])
        for trial in plan["trials"]:
            self.assertNotIn("cleanup", trial["stages"])
            self.assertNotIn("environment_reset", trial["stages"])
            self.assertIn("environment_restore_before", trial["stages"])
            self.assertEqual(trial["environment"]["reset_policy"], "before_each_trial")
            self.assertEqual(trial["environment"]["verification_level"], "light")
            self.assertEqual(trial["stages"]["prepare"]["manifest_binding"], "fresh_environment_generation")
            self.assertIn("--initialize", trial["stages"]["prepare"]["argv"])
            self.assertEqual(trial["budgets"]["task"], 30)
        self.assertFalse((self.root / "batch").exists())

    def test_rejects_other_tasks_and_stale_manifest_map_offline(self):
        mapping = self.root / "old.json"
        mapping.write_text("{}")
        for args in (("--tasks", "2008"), ("--all",),
                     ("--tasks", "2001", "--fixture-manifests", str(mapping))):
            with self.subTest(args=args), self.assertRaises(batch.BatchError):
                self.plan(*args)

    def test_catalog_v2_baseline_keeps_original_34_tasks_with_fresh_generation_bindings(self):
        value = json.loads(self.baseline.read_text())
        value.update(baseline.profile_contract("catalog_v2"))
        value["manifest_sha256"] = baseline.manifest_digest(value)
        self.baseline.write_text(json.dumps(value))
        plan, _ = self.plan("--tasks", *map(str, baseline.CATALOG_V2_TASK_IDS), "--modes", "no_takeover")
        self.assertEqual(len(plan["trials"]), 34)
        self.assertEqual({trial["task_id"] for trial in plan["trials"]}, set(baseline.CATALOG_V2_TASK_IDS))
        self.assertEqual(plan["environment"]["baseline"]["profile"], "catalog_v2")
        for trial in plan["trials"]:
            self.assertNotIn("cleanup", trial["stages"])
            self.assertEqual(trial["stages"]["prepare"]["manifest_binding"], "fresh_environment_generation")
            self.assertIn("--initialize", trial["stages"]["prepare"]["argv"])
            self.assertEqual(trial["budgets"]["task"], 30)
        self.assertFalse((self.root / "batch").exists())

    def test_catalog_v2_rejects_new_instances_and_expanded_all(self):
        value = json.loads(self.baseline.read_text())
        value.update(baseline.profile_contract("catalog_v2"))
        value["manifest_sha256"] = baseline.manifest_digest(value)
        self.baseline.write_text(json.dumps(value))
        for selection in (("--all",), *( ("--tasks", str(task)) for task in range(2034, 2054))):
            with self.subTest(selection=selection), self.assertRaises(batch.BatchError):
                self.plan(*selection, "--modes", "no_takeover")
        self.assertFalse((self.root / "batch").exists())

    def test_catalog_v3_preserves_46_admissions_and_runs_42_active_instances(self):
        value = json.loads(self.baseline.read_text())
        value.update(baseline.profile_contract("catalog_v3"))
        value["manifest_sha256"] = baseline.manifest_digest(value)
        self.baseline.write_text(json.dumps(value))
        historical_ids = set(baseline.CATALOG_V3_TASK_IDS)
        self.assertEqual(historical_ids, {157, *range(2001, 2046)})
        self.assertEqual(len(value["allowed_task_ids"]), 46)
        self.assertEqual(set(value["allowed_task_ids"]), historical_ids)
        retired_ids = historical_ids & set(retired_instances())
        self.assertEqual(retired_ids, {2036, 2037, 2039, 2045})
        with self.assertRaisesRegex(batch.BatchError, "retired"):
            self.plan("--tasks", *map(str, sorted(historical_ids)), "--modes", "no_takeover")
        active_ids = historical_ids - retired_ids
        plan, _ = self.plan("--tasks", *map(str, sorted(active_ids)), "--modes", "no_takeover")
        self.assertEqual(len(plan["trials"]), 42)
        self.assertEqual({trial["task_id"] for trial in plan["trials"]}, active_ids)
        self.assertEqual(plan["environment"]["baseline"]["allowed_task_ids"], value["allowed_task_ids"])
        self.assertEqual(plan["environment"]["baseline"]["profile"], "catalog_v3")
        for trial in plan["trials"]:
            self.assertEqual(set(trial["stages"]), {"prepare", "run", "environment_restore_before"})
            self.assertEqual(trial["stages"]["prepare"]["manifest_binding"], "fresh_environment_generation")
            self.assertIn("--initialize", trial["stages"]["prepare"]["argv"])
            self.assertEqual(trial["budgets"]["task"], 30)
        self.assertFalse((self.root / "batch").exists())

    def test_catalog_v3_rejects_second_batch_and_expanded_all(self):
        value = json.loads(self.baseline.read_text())
        value.update(baseline.profile_contract("catalog_v3"))
        value["manifest_sha256"] = baseline.manifest_digest(value)
        self.baseline.write_text(json.dumps(value))
        retired_ids = set(retired_instances())
        for selection in (("--all",), *(("--tasks", str(task)) for task in range(2046, 2054))):
            expected = "retired" if selection[0] == "--tasks" and int(selection[1]) in retired_ids else "outside.*baseline"
            with self.subTest(selection=selection), self.assertRaisesRegex(batch.BatchError, expected):
                self.plan(*selection, "--modes", "no_takeover")
        self.assertFalse((self.root / "batch").exists())

    def test_catalog_v4_preserves_54_admissions_and_runs_48_active_instances(self):
        value = json.loads(self.baseline.read_text())
        value.update(baseline.profile_contract("catalog_v4"))
        value["manifest_sha256"] = baseline.manifest_digest(value)
        self.baseline.write_text(json.dumps(value))
        historical_ids = set(baseline.CATALOG_V4_TASK_IDS)
        self.assertEqual(historical_ids, {157, *range(2001, 2054)})
        self.assertEqual(len(value["allowed_task_ids"]), 54)
        self.assertEqual(set(value["allowed_task_ids"]), historical_ids)
        retired_ids = historical_ids & set(retired_instances())
        self.assertEqual(retired_ids, {2036, 2037, 2039, 2045, 2047, 2053})
        with self.assertRaisesRegex(batch.BatchError, "retired"):
            self.plan("--tasks", *map(str, sorted(historical_ids)), "--modes", "no_takeover")
        active_ids = historical_ids - retired_ids
        plan, _ = self.plan("--tasks", *map(str, sorted(active_ids)), "--modes", "no_takeover")
        self.assertEqual(len(plan["trials"]), 48)
        self.assertEqual({trial["task_id"] for trial in plan["trials"]}, active_ids)
        self.assertEqual(plan["environment"]["baseline"]["allowed_task_ids"], value["allowed_task_ids"])
        self.assertEqual(plan["environment"]["baseline"]["profile"], "catalog_v4")
        for trial in plan["trials"]:
            self.assertEqual(set(trial["stages"]), {"prepare", "run", "environment_restore_before"})
            self.assertEqual(trial["stages"]["prepare"]["manifest_binding"], "fresh_environment_generation")
            self.assertIn("--initialize", trial["stages"]["prepare"]["argv"])
            self.assertEqual(trial["budgets"]["task"], 30)
        self.assertFalse((self.root / "batch").exists())

    def test_catalog_v1_keeps_its_original_28_tasks_and_rejects_expanded_all(self):
        value = json.loads(self.baseline.read_text())
        value.update(baseline.profile_contract("catalog_v1"))
        value["manifest_sha256"] = baseline.manifest_digest(value)
        self.baseline.write_text(json.dumps(value))
        old_ids = [157, *range(2001, 2028)]
        plan, _ = self.plan("--tasks", *map(str, old_ids), "--modes", "no_takeover")
        self.assertEqual({t["task_id"] for t in plan["trials"]}, set(old_ids))
        self.assertEqual(len(plan["trials"]), 28)
        self.assertEqual(plan["environment"]["baseline"]["profile"], "catalog_v1")
        for selection in (("--all",), *(("--tasks", str(task)) for task in range(2028, 2034))):
            with self.subTest(selection=selection), self.assertRaises(batch.BatchError):
                self.plan(*selection, "--modes", "no_takeover")
        self.assertFalse((self.root / "batch").exists())

    def test_offline_validation_never_instantiates_environment_manager(self):
        with patch.object(batch, "create_environment", side_effect=AssertionError("unexpected manager")), redirect_stdout(io.StringIO()):
            self.assertEqual(batch.main(["--task-id-space", "legacy"] + self.base + ["--tasks", "2001", "--validate-only"]), 0)
        self.assertFalse((self.root / "batch").exists())

    def execute(self, *, run_change=None, prepare_error=False, fail_restore=None, fail_seal=False, sources=None,
                manager_factory=None, prepare_failed_receipt=False):
        events, prepares = [], []
        fake_adapter = multi_tests.MultiLifecycleTests.fake_adapter(self)
        with patch.object(planning, "adapter", return_value=fake_adapter):
            plan, contexts = self.plan("--tasks", "2001", "2002")
            manager = (manager_factory(plan["environment"], events) if manager_factory else
                       FakeManager(plan["environment"], events, fail_restore=fail_restore, fail_seal=fail_seal))
            fake_run = RecordedFakeExecutor(plan, contexts)

            def execute(stage):
                if "lifecycle" in stage:
                    self.assertEqual(stage["lifecycle"]["phase"], "prepare", "old cleanup must never run")
                    self.assertEqual(stage["argv"][-1], "None", "old generation ownership must never be reused")
                    events.append("prepare")
                    output = Path(stage["output"])
                    output.mkdir(parents=True)
                    (output / "partial.json").write_text("{}")
                    failure = prepare_error(stage) if callable(prepare_error) else prepare_error
                    if failure:
                        raise failure if isinstance(failure, BaseException) else RuntimeError("interrupted preparation")
                    task_id = stage["lifecycle"]["task_id"]
                    owner = output / "owner.json"
                    owner.write_text(json.dumps({"task_id": task_id}))
                    prepares.append(str(owner))
                    failed_receipt = prepare_failed_receipt and "0000_" in stage["output"]
                    report = {"task_id": task_id, "phase": "prepare", "passed": not failed_receipt, "owner": str(owner)}
                    batch.write_json(output / "result.json", report)
                    (output.parent / "stdout.log").write_text(json.dumps({"directory": str(output)}) + "\n")
                    return 1 if failed_receipt else 0
                events.append("run")
                def enrich(trial, phase, report, config, directory):
                    context = contexts[trial["task_id"]]
                    suite = context["suites"].get(trial["scenario_id"], context["suite"])
                    config.update(budgets=trial["budgets"], scenario=suite["scenario"], flow=suite["flow"])
                    report["seconds"] = 1.2
                    return run_change(trial, phase, report, config, directory) if run_change else 0
                fake_run.change = enrich
                return fake_run(stage)

            with patch.object(batch, "verify_sources", side_effect=sources), redirect_stdout(io.StringIO()):
                code, summary = batch.run_plan(plan, contexts, executor=execute, environment_factory=lambda _: manager)
        return code, summary, manager, events, plan

    def test_every_trial_restores_and_seals_without_touching_agent_budget(self):
        code, summary, manager, events, plan = self.execute()
        self.assertEqual(code, 0)
        expected = ["before_trial", "begin_trial", "prepare", "mark_prepared", "mark_running", "run", "seal_result"]
        self.assertEqual(events, expected * 4)
        self.assertEqual(len(manager.seals), 4)
        for item in summary["trials"]:
            self.assertEqual(item["status"], "COMPLETE")
            self.assertEqual(item["run"]["budgets"]["task"], 30)
            self.assertNotIn("cleanup", item["stages"])
            self.assertNotIn("environment_reset", item["stages"])
            self.assertTrue(item["environment"]["restore_deferred"])
        generations = [item["environment"]["generation"] for item in summary["trials"]]
        self.assertEqual(len(generations), len(set(generations)))
        self.assertEqual(json.loads((Path(plan["directory"]) / "fixture-manifests.json").read_text()), {})
        metrics = json.loads((Path(plan["directory"]) / "metrics.json").read_text())
        self.assertEqual(metrics["environment_reset"]["reset_success_rate"]["value"], 1)
        self.assertEqual(metrics["environment_reset"]["reset_attempts"], 4)
        self.assertEqual(manager.verification_levels, ["light"] * 4)
        self.assertTrue(summary["environment_state"]["needs_recovery"])
        self.assertTrue(summary["environment_state"]["result_saved"])
        self.assertIn("结果已保存，设备将在下次试验前恢复", (Path(plan["directory"]) / "report.md").read_text())

    def test_scored_failure_restores_then_continues(self):
        def failed(trial, phase, report, config, directory):
            if trial["mode"] == "no_takeover":
                report.update(agent_done=False, termination_reason="budget_exhausted", task_success=False)
                report["counts"]["decisions"]["task"] = trial["budgets"]["task"]
                return 1
            return 0
        code, summary, manager, events, _ = self.execute(run_change=failed)
        self.assertEqual(code, 1)
        self.assertEqual(summary["status"], "COMPLETE")
        self.assertEqual(manager.calls, 4)
        self.assertFalse(manager.seals[0]["run"]["task_success"])

    def test_full_verification_is_explicit_without_reintroducing_after_trial_reset(self):
        self.base += ["--environment-verification", "full"]
        code, summary, manager, events, plan = self.execute()
        self.assertEqual(code, 0)
        self.assertEqual(plan["environment"]["verification_level"], "full")
        self.assertEqual(manager.verification_levels, ["full"] * 4)
        self.assertNotIn("after_trial", events)
        self.assertTrue(summary["environment_state"]["needs_recovery"])

    def test_verification_receipt_cannot_silently_change_the_planned_level(self):
        class WrongLevel(FakeManager):
            def restore(self, output_dir, *, reason, verification_level="full"):
                value = super().restore(output_dir, reason=reason, verification_level=verification_level)
                value["verification_level"] = "full"
                return value
        code, summary, manager, events, _ = self.execute(manager_factory=WrongLevel)
        self.assertEqual(code, 2)
        self.assertEqual(events, ["before_trial"])
        self.assertEqual(manager.calls, 1)
        self.assertEqual(summary["trials"][0]["failed_phase"], "environment_restore_before")

    def test_api_errors_are_sealed_and_remaining_trials_are_attempted(self):
        def failed(trial, phase, report, config, directory):
            report.update(agent_done=False, task_success=None, termination_reason="agent_error",
                          evaluation_status="not_evaluated", error={"type": "APIError"})
            return 1
        code, summary, manager, events, plan = self.execute(run_change=failed)
        self.assertEqual(code, 1)
        self.assertEqual(summary["status"], "COMPLETE_WITH_ERRORS")
        self.assertEqual(events[-1], "seal_result")
        self.assertEqual(manager.calls, 4)
        self.assertNotIn("after_trial_error", events)
        self.assertNotIn("run", manager.seals[0])
        self.assertEqual(manager.seals[0]["run_error"]["termination_reason"], "agent_error")
        self.assertTrue(all(item["status"] == "FAILED" for item in summary["trials"]))
        metrics = json.loads((Path(plan["directory"]) / "metrics.json").read_text())
        self.assertEqual(metrics["by_mode"]["no_takeover"]["counts"]["model_errors"], 2)
        self.assertEqual(metrics["by_mode"]["no_takeover"]["counts"]["scorable"], 0)

    def test_partial_prepare_errors_are_sealed_before_next_trial_restore(self):
        code, summary, manager, events, _ = self.execute(prepare_error=True)
        self.assertEqual(code, 1)
        self.assertEqual(summary["status"], "COMPLETE_WITH_ERRORS")
        self.assertEqual(events, ["before_trial", "begin_trial", "prepare", "seal_result"] * 4)
        self.assertEqual(manager.seals[0]["error"]["message"], "interrupted preparation")
        self.assertEqual(summary["trials"][0]["failed_phase"], "prepare")

    def test_first_prepare_error_does_not_pollute_next_run_or_score_denominator(self):
        code, summary, manager, events, plan = self.execute(
            prepare_error=lambda stage: "0000_" in stage["output"])
        self.assertEqual(code, 1)
        self.assertEqual(summary["status"], "COMPLETE_WITH_ERRORS")
        self.assertNotIn("error", summary)
        self.assertEqual([t["status"] for t in summary["trials"]], ["FAILED", "COMPLETE", "COMPLETE", "COMPLETE"])
        self.assertEqual(summary["trials"][0]["error_disposition"], "skip_trial")
        self.assertNotIn("run", summary["trials"][0])
        self.assertEqual(events[:5], ["before_trial", "begin_trial", "prepare", "seal_result", "before_trial"])
        self.assertEqual(manager.calls, 4)
        metrics = json.loads((Path(plan["directory"]) / "metrics.json").read_text())
        counts = metrics["by_mode"]["no_takeover"]["counts"]
        self.assertEqual(counts["preparation_errors"], 1)
        self.assertEqual(counts["scorable"], 1)
        self.assertEqual(counts["not_run"], 0)
        self.assertEqual(metrics["by_mode"]["no_takeover"]["task_success_rate"]["value"], 1)

    def test_failed_preparation_receipt_skips_only_its_trial(self):
        code, summary, manager, events, _ = self.execute(prepare_failed_receipt=True)
        self.assertEqual(code, 1)
        self.assertEqual(summary["status"], "COMPLETE_WITH_ERRORS")
        first = summary["trials"][0]
        self.assertEqual(first["stages"]["prepare"]["returncode"], 1)
        self.assertEqual(first["error_disposition"], "skip_trial")
        self.assertNotIn("run", first)
        self.assertEqual([t["status"] for t in summary["trials"][1:]], ["COMPLETE"] * 3)

    def test_last_prepare_error_finishes_without_extra_restore(self):
        code, summary, manager, events, _ = self.execute(
            prepare_error=lambda stage: "0003_" in stage["output"])
        self.assertEqual(code, 1)
        self.assertEqual(summary["status"], "COMPLETE_WITH_ERRORS")
        self.assertEqual([t["status"] for t in summary["trials"]], ["COMPLETE"] * 3 + ["FAILED"])
        self.assertEqual(manager.calls, 4)
        self.assertEqual(events[-1], "seal_result")
        self.assertTrue(summary["environment_state"]["result_saved"])

    def test_explicit_stop_policy_keeps_unattempted_trials(self):
        self.base += ["--on-task-error", "stop"]
        code, summary, manager, events, plan = self.execute(prepare_error=True)
        self.assertEqual(plan["task_error_policy"], "stop")
        self.assertEqual(code, 2)
        self.assertEqual(summary["status"], "STOPPED")
        self.assertEqual(manager.calls, 1)
        self.assertEqual([t["status"] for t in summary["trials"]], ["FAILED"] + ["NOT_RUN"] * 3)

    def test_continue_policy_requires_snapshot_isolation(self):
        with self.assertRaisesRegex(batch.BatchError, "requires --environment-baseline"):
            batch.build_plan(batch.parser().parse_args(["--task-id-space", "legacy"] + [
                "--tasks", "2001", "--device", "offline", "--on-task-error", "continue"]))
        plan, _ = batch.build_plan(batch.parser().parse_args(["--task-id-space", "legacy"] + ["--tasks", "2001", "--device", "offline"]))
        self.assertEqual(plan["task_error_policy"], "stop")

    def test_stopped_timeout_skips_trial_but_user_interrupt_stops_batch(self):
        code, summary, manager, events, _ = self.execute(prepare_error=lambda stage:
            subprocess.TimeoutExpired("offline", 1) if "0000_" in stage["output"] else False)
        self.assertEqual(code, 1)
        self.assertEqual(summary["trials"][1]["status"], "COMPLETE")
        # Use a new directory for the second independent batch.
        self.base[self.base.index("--output-dir") + 1] = str(self.root / "interrupted")
        code, summary, manager, events, _ = self.execute(prepare_error=lambda stage: KeyboardInterrupt())
        self.assertEqual(code, 2)
        self.assertEqual(manager.calls, 1)
        self.assertEqual(summary["trials"][1]["status"], "NOT_RUN")

    def test_restore_failure_after_skipped_error_still_stops(self):
        code, summary, manager, events, _ = self.execute(prepare_error=True, fail_restore=2)
        self.assertEqual(code, 2)
        self.assertEqual(summary["status"], "STOPPED")
        self.assertEqual(manager.calls, 2)
        self.assertEqual(summary["trials"][0]["failed_phase"], "prepare")
        self.assertEqual(summary["trials"][1]["failed_phase"], "environment_restore_before")
        self.assertEqual(summary["trials"][2]["status"], "NOT_RUN")

    def test_prepared_journal_failure_is_fatal_even_after_sealing(self):
        class BrokenPrepared(FakeManager):
            def mark_prepared(self, manifest_path):
                raise OSError("journal update failed")
        code, summary, manager, events, _ = self.execute(manager_factory=BrokenPrepared)
        self.assertEqual(code, 2)
        self.assertEqual(manager.calls, 1)
        self.assertEqual(summary["trials"][0]["error_disposition"], "stop_batch")
        self.assertEqual(summary["trials"][1]["status"], "NOT_RUN")

    def test_stage_host_io_error_does_not_start_another_trial(self):
        code, summary, manager, events, _ = self.execute(
            prepare_error=lambda stage: OSError("cannot create stage output"))
        self.assertEqual(code, 2)
        self.assertEqual(manager.calls, 1)
        self.assertEqual(summary["trials"][1]["status"], "NOT_RUN")

    def test_next_trial_restore_failure_preserves_previous_completed_score(self):
        code, summary, manager, events, plan = self.execute(fail_restore=2)
        self.assertEqual(code, 2)
        self.assertEqual(manager.calls, 2)
        self.assertTrue(summary["trials"][0]["run"]["task_success"])
        self.assertEqual(summary["trials"][0]["status"], "COMPLETE")
        self.assertEqual(summary["trials"][1]["failed_phase"], "environment_restore_before")
        metrics = json.loads((Path(plan["directory"]) / "metrics.json").read_text())
        self.assertEqual(metrics["environment_reset"]["reset_success_rate"]["value"], .5)
        self.assertEqual(metrics["by_mode"]["no_takeover"]["task_success_rate"]["value"], 1)

    def test_before_run_reset_failure_never_starts_prepare(self):
        code, summary, manager, events, _ = self.execute(fail_restore=1)
        self.assertEqual(code, 2)
        self.assertEqual(events, ["before_trial"])
        self.assertEqual(manager.calls, 1)

    def test_begin_trial_failure_never_claims_device_is_clean(self):
        class BrokenBegin(FakeManager):
            def begin_trial(self, trial_id, *, directory):
                self.events.append("begin_trial")
                raise OSError("dirty journal intent could not finish")
            def seal_result(self, result, *, evidence_paths):
                raise OSError("trial binding is incomplete")
        code, summary, manager, events, _ = self.execute(manager_factory=BrokenBegin)
        self.assertEqual(code, 2)
        self.assertEqual(manager.calls, 1)
        self.assertEqual(events, ["before_trial", "begin_trial"])
        self.assertTrue(summary["environment_state"]["needs_recovery"])
        self.assertFalse(summary["environment_state"]["result_saved"])
        self.assertNotIn("run", summary["trials"][0])

    def test_sealing_failure_retains_scene_and_does_not_restore(self):
        code, summary, manager, events, _ = self.execute(fail_seal=True)
        self.assertEqual(code, 2)
        self.assertEqual(manager.calls, 1)
        self.assertEqual(events[-1], "seal_result")
        self.assertTrue(summary["trials"][0]["run"]["task_success"])

    def test_summary_write_failure_never_restores_unsealed_result(self):
        original_write = batch.write_json
        failed = False
        def fail_once(path, value):
            nonlocal failed
            if Path(path).name == "summary.json" and not failed and any("run" in item for item in value["trials"]):
                failed = True
                raise OSError("cannot persist result")
            return original_write(path, value)
        with patch.object(batch, "write_json", side_effect=fail_once):
            code, summary, manager, events, _ = self.execute()
        self.assertEqual(code, 2)
        self.assertEqual(manager.calls, 1)
        self.assertEqual(manager.seals, [])

    def test_write_failure_after_successful_seal_never_reseals_or_restores(self):
        original_write = batch.write_json
        failed = False
        def fail_once(path, value):
            nonlocal failed
            if (Path(path).name == "summary.json" and not failed
                    and any(item.get("environment", {}).get("result_seal") for item in value["trials"])):
                failed = True
                raise OSError("summary write failed after durable seal")
            return original_write(path, value)
        with patch.object(batch, "write_json", side_effect=fail_once):
            code, summary, manager, events, _ = self.execute()
        self.assertEqual(code, 2)
        self.assertEqual(manager.calls, 1)
        self.assertEqual(len(manager.seals), 1)
        self.assertEqual(events.count("seal_result"), 1)
        self.assertTrue(summary["environment_state"]["result_saved"])
        self.assertTrue(summary["trials"][0]["run"]["task_success"])

    def test_still_running_controller_error_preserves_scene(self):
        def failed(trial, phase, report, config, directory):
            raise batch.ControlProcessError("control group still alive")
        code, summary, manager, events, _ = self.execute(run_change=failed)
        self.assertEqual(code, 2)
        self.assertEqual(manager.calls, 1)
        self.assertNotIn("after_trial_error", events)

    def test_frozen_source_change_after_run_blocks_restore(self):
        calls = 0
        def changed(plan):
            nonlocal calls
            calls += 1
            if calls == 6:
                raise batch.SourceIntegrityError("changed frozen source")
        code, summary, manager, events, _ = self.execute(sources=changed)
        self.assertEqual(code, 2)
        self.assertEqual(manager.calls, 1)
        self.assertNotIn("seal_result", events)

    def test_real_manager_journal_binds_and_seals_each_fake_device_trial(self):
        from resumebench.environments.manager import EnvironmentManager
        class Backend:
            def __init__(self, manifest):
                self.manifest = manifest
            def restore(self, directory, *, verification_level="full"):
                Path(directory).mkdir(parents=True)
                return {"scope": "whole_emulator_baseline", "passed": True, "status": "ok",
                        "baseline_id": self.manifest["baseline_id"], "device_serial": self.manifest["device_serial"],
                        "verification_level": verification_level,
                        "verification": {"passed": True, "scope": "emulator_runtime_ready"}}
            def capture_evidence(self, directory):
                raise AssertionError("normal sealed trials must not be recategorized as interrupted")
        def factory(environment, events):
            return EnvironmentManager(environment["baseline"], backend=Backend(environment["baseline"]),
                                      journal_path=self.root / "host-journal.json")
        code, summary, manager, events, plan = self.execute(manager_factory=factory)
        self.assertEqual(code, 0)
        self.assertEqual(manager.state["phase"], "RESULT_SAVED")
        self.assertTrue(manager.state["needs_recovery"])
        self.assertTrue(manager.state["trial"]["result_saved"])
        for item in summary["trials"]:
            binding = item["environment"]["binding"]
            self.assertEqual(binding["generation"], item["environment"]["generation"])
            seal = json.loads(Path(item["environment"]["result_seal"]["path"]).read_text())
            self.assertTrue(seal["result"]["run"]["task_success"])
            self.assertTrue(seal["evidence"])

    def test_real_manager_verifies_error_seal_before_next_trial(self):
        from resumebench.environments.manager import EnvironmentManager
        class Backend:
            def __init__(self, manifest):
                self.manifest = manifest
            def restore(self, directory, *, verification_level="full"):
                Path(directory).mkdir(parents=True)
                return {"scope": "whole_emulator_baseline", "passed": True, "status": "ok",
                        "baseline_id": self.manifest["baseline_id"], "device_serial": self.manifest["device_serial"],
                        "verification_level": verification_level,
                        "verification": {"passed": True, "scope": "emulator_runtime_ready"}}
            def capture_evidence(self, directory):
                raise AssertionError("sealed error must not require interrupted-state recovery")
        def factory(environment, events):
            return EnvironmentManager(environment["baseline"], backend=Backend(environment["baseline"]),
                                      journal_path=self.root / "error-journal.json")
        code, summary, manager, events, plan = self.execute(manager_factory=factory,
            prepare_error=lambda stage: "0000_" in stage["output"])
        self.assertEqual(code, 1)
        self.assertEqual(summary["status"], "COMPLETE_WITH_ERRORS")
        self.assertEqual([t["status"] for t in summary["trials"]], ["FAILED"] + ["COMPLETE"] * 3)
        first = summary["trials"][0]
        seal = json.loads(Path(first["environment"]["result_seal"]["path"]).read_text())
        self.assertEqual(seal["result"]["error"]["message"], "interrupted preparation")
        self.assertTrue(seal["evidence"])
        self.assertEqual(manager.state["phase"], "RESULT_SAVED")
        self.assertTrue(summary["trials"][1]["environment"]["result_saved"])


class LockInheritanceTests(unittest.TestCase):
    def test_executor_passes_only_explicit_environment_lock_fd(self):
        with tempfile.TemporaryDirectory() as tmp:
            stage = {"output": str(Path(tmp) / "run/results"), "argv": ["offline"], "timeout_seconds": 1}
            process = Mock()
            process.wait.return_value = 0
            with patch.object(batch.subprocess, "Popen", return_value=process) as popen, \
                    patch.object(batch, "verify_finished_stage_group"):
                self.assertEqual(batch.execute_stage(stage, lock_fd=37), 0)
            self.assertEqual(popen.call_args.kwargs["pass_fds"], (37,))
            self.assertTrue(popen.call_args.kwargs["start_new_session"])

    def test_shared_open_file_description_blocks_new_controller_after_parent_close(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(batch, "ROOT", Path(tmp)):
            directory = Path(tmp) / ".runtime/batch-locks"
            directory.mkdir(parents=True)
            serial = "offline-lock-test"
            path = directory / (hashlib.sha256(serial.encode()).hexdigest() + ".lock")
            parent_fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
            fcntl.flock(parent_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            inherited_fd = os.dup(parent_fd)
            os.close(parent_fd)  # SIGKILL closes the parent's copy without LOCK_UN.
            try:
                with self.assertRaises(batch.BatchError):
                    with batch.device_lock(serial):
                        self.fail("live stage must retain device ownership")
            finally:
                os.close(inherited_fd)
            with batch.device_lock(serial) as fd:
                self.assertIsInstance(fd, int)

    def test_timeout_stops_process_group_even_if_leader_exits_after_term(self):
        with tempfile.TemporaryDirectory() as tmp:
            stage = {"output": str(Path(tmp) / "run/results"), "argv": ["offline"], "timeout_seconds": 1}
            process = Mock(pid=12345)
            process.wait.side_effect = [subprocess.TimeoutExpired("offline", 1), 0]
            process.poll.return_value = 0
            with patch.object(batch.subprocess, "Popen", return_value=process), patch.object(batch.os, "killpg") as kill, \
                    patch.object(batch, "verify_finished_stage_group"):
                with self.assertRaises(subprocess.TimeoutExpired):
                    batch.execute_stage(stage, lock_fd=37)
            self.assertEqual([call.args for call in kill.call_args_list], [(12345, signal.SIGTERM), (12345, signal.SIGKILL)])

    def test_controller_context_does_not_unlock_a_still_inherited_descriptor(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(batch, "ROOT", Path(tmp)):
            with batch.device_lock("offline-inherited") as fd:
                inherited = os.dup(fd)
            try:
                with self.assertRaises(batch.BatchError):
                    with batch.device_lock("offline-inherited"):
                        self.fail("parent close must not unlock the stage's descriptor")
            finally:
                os.close(inherited)
            with batch.device_lock("offline-inherited"):
                pass

    def test_unstoppable_process_blocks_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            stage = {"output": str(Path(tmp) / "run/results"), "argv": ["offline"], "timeout_seconds": 1}
            process = Mock(pid=12345)
            process.wait.side_effect = subprocess.TimeoutExpired("offline", 1)
            process.poll.return_value = None
            with patch.object(batch.subprocess, "Popen", return_value=process), patch.object(batch.os, "killpg"):
                with self.assertRaises(batch.ControlProcessError):
                    batch.execute_stage(stage, lock_fd=37)

    def test_second_interrupt_during_group_stop_blocks_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            stage = {"output": str(Path(tmp) / "run/results"), "argv": ["offline"], "timeout_seconds": 1}
            process = Mock(pid=12345)
            process.wait.side_effect = [KeyboardInterrupt(), KeyboardInterrupt()]
            with patch.object(batch.subprocess, "Popen", return_value=process), patch.object(batch.os, "killpg"):
                with self.assertRaises(batch.ControlProcessError):
                    batch.execute_stage(stage, lock_fd=37)

    def test_normal_exit_with_live_descendants_stops_group_and_still_fails_trial(self):
        with patch.object(batch.os, "killpg") as kill, \
                patch.object(batch, "live_group_members", side_effect=[[42], []]):
            with self.assertRaisesRegex(batch.ControlProcessError, "requires explicit recovery"):
                batch.verify_finished_stage_group(12345)
        self.assertEqual([call.args for call in kill.call_args_list],
                         [(12345, 0), (12345, signal.SIGTERM), (12345, signal.SIGKILL)])

    def test_zombie_only_group_does_not_signal_or_block_reset(self):
        with patch.object(batch.os, "killpg") as kill, patch.object(batch, "live_group_members", return_value=[]):
            batch.verify_finished_stage_group(12345)
        self.assertEqual([call.args for call in kill.call_args_list], [(12345, 0)])

    def test_linux_group_reader_ignores_zombies_and_other_groups(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = Path(tmp)
            for pid, state in ((20, "Z"), (21, "S"), (22, "S")):
                folder = proc / str(pid)
                folder.mkdir()
                (folder / "stat").write_text(f"{pid} (name with (parentheses)) {state} 1 {50 if pid != 22 else 99} 0 0")
            with patch.object(batch.os, "getpgid", side_effect=lambda pid: 50 if pid != 22 else 99):
                self.assertEqual(batch.live_group_members(50, proc_root=proc), [21])

    def test_unsupported_platform_cannot_claim_group_is_quiescent(self):
        with patch.object(batch.sys, "platform", "unsupported"):
            with self.assertRaises(batch.ControlProcessError):
                batch.live_group_members(12345)


if __name__ == "__main__":
    unittest.main()

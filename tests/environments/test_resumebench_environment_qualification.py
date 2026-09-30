"""Model-free qualification boundaries, using synthetic receipts and no devices."""
from contextlib import contextmanager, redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import qualify_resumebench_environment as qualification
from scripts import run_resumebench_batch as batch
from resumebench.batch import planning
from resumebench.environments import baseline
from resumebench.core.numbering import NUMBERING_PATH, NUMBERING_VERSION, instance_id, retired_instances
from tests.cli.test_resumebench_batch import RecordedFakeExecutor
from tests.cli.test_resumebench_batch_environment import baseline_file, FakeManager
from tests.cli import test_resumebench_batch_multi as multi_tests


class QualificationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.baseline = baseline_file(self.root)
        self.args = ["--task-id-space", "legacy", "--tasks", "2001", "2002", "--baseline", str(self.baseline),
                     "--device", "emulator-5998", "--output-dir", str(self.root / "qualification")]
        guarded = patch.object(batch.subprocess, "Popen", side_effect=AssertionError("unexpected process/model/device"))
        guarded.start()
        self.addCleanup(guarded.stop)
        # No actual device is used. Parallel test processes must not contend on
        # the production lock for the shared synthetic emulator-5998 identity.
        @contextmanager
        def isolated_lock(serial):
            with (self.root / "fake-device.lock").open("w") as stream:
                yield stream.fileno()
        lock = patch.object(batch, "device_lock", side_effect=isolated_lock)
        lock.start()
        self.addCleanup(lock.stop)

    def plan(self, *extra):
        return qualification.build_plan(qualification.parser().parse_args(self.args + list(extra)))

    def test_baseline_plan_has_no_agent_stage_and_no_device_calls(self):
        plan, _ = self.plan()
        self.assertEqual(plan["scope"], "environment_qualification")
        self.assertIsNone(plan["agent"])
        self.assertEqual(plan["environment"]["reset_policy"], "before_and_after_trial")
        self.assertEqual(plan["environment"]["verification_level"], "full")
        self.assertFalse((self.root / "qualification").exists())
        for trial in plan["trials"]:
            self.assertEqual(trial["environment"]["verification_level"], "full")
            self.assertEqual({"environment_restore_before", "prepare", "environment_reset"},
                             set(trial["stages"]))
            self.assertNotIn("run", trial["stages"])
            self.assertNotIn("cleanup", trial["stages"])
            self.assertEqual(trial["prepare_state"], "baseline")
            self.assertIn("--initialize", trial["stages"]["prepare"]["argv"])
        self.assertIn(str(Path(qualification.__file__).resolve()), [entry["path"] for entry in plan["sources"]])

    def test_public_selection_resolves_once_and_freezes_numbering(self):
        args = qualification.parser().parse_args([
            "--tasks", str(instance_id(2001)), str(instance_id(2002)),
            "--baseline", str(self.baseline), "--device", "emulator-5998",
            "--output-dir", str(self.root / "public")])
        original = batch.build_plan
        with patch.object(batch, "build_plan", wraps=original) as build:
            plan, _ = qualification.build_plan(args)
        self.assertEqual(build.call_args.args[0].tasks, [2001, 2002])
        self.assertEqual(build.call_args.args[0].task_id_space, "legacy")
        self.assertEqual(plan["task_ids"], [2001, 2002])
        self.assertEqual(plan["task_id_space"], "legacy")
        self.assertEqual(plan["selection_id_space"], "public")
        self.assertEqual(plan["numbering_version"], NUMBERING_VERSION)
        self.assertEqual([trial["instance_id"] for trial in plan["trials"]],
                         [instance_id(2001), instance_id(2002)])
        self.assertIn(str(NUMBERING_PATH.resolve()), {source["path"] for source in plan["sources"]})
        self.assertFalse((self.root / "public").exists())

    def test_all_retains_public_space_for_batch_custom_task_checks(self):
        for space in ("public", "legacy"):
            with self.subTest(space=space):
                args = qualification.parser().parse_args([
                    "--all", "--task-id-space", space, "--baseline", str(self.baseline),
                    "--device", "emulator-5998", "--output-dir", str(self.root / "all")])
                with patch.object(batch, "build_plan", side_effect=batch.BatchError("custom scope")) as build:
                    with self.assertRaisesRegex(batch.BatchError, "custom scope"):
                        qualification.build_plan(args)
                self.assertTrue(build.call_args.args[0].all_tasks)
                self.assertEqual(build.call_args.args[0].task_id_space, space)
        self.assertFalse((self.root / "all").exists())

    def test_normal_batch_is_light_and_before_only_while_qualification_is_explicit_full(self):
        args = batch.parser().parse_args([
            "--task-id-space", "legacy", "--tasks", "2001", "--environment-baseline", str(self.baseline),
            "--device", "emulator-5998", "--modes", "no_takeover",
            "--output-dir", str(self.root / "normal")])
        plan, _ = batch.build_plan(args)
        self.assertEqual(plan["environment"]["verification_level"], "light")
        self.assertNotIn("environment_reset", plan["trials"][0]["stages"])
        diagnostic, _ = self.plan()
        self.assertEqual(diagnostic["environment"]["verification_level"], "full")
        self.assertIn("environment_reset", diagnostic["trials"][0]["stages"])

    def test_qualification_refuses_light_or_missing_after_restore_before_any_output(self):
        for mutation in (lambda p: p["environment"].update(verification_level="light"),
                         lambda p: p["environment"].update(reset_policy="before_each_trial"),
                         lambda p: p["trials"][0]["environment"].update(verification_level="light"),
                         lambda p: p["trials"][0]["stages"].pop("environment_reset")):
            plan, contexts = self.plan()
            mutation(plan)
            with self.assertRaises(batch.BatchError):
                qualification.run_plan(plan, contexts)
            self.assertFalse((self.root / "qualification").exists())

    def test_optional_replay_is_only_takeover_and_has_no_agent_argument(self):
        plan, _ = self.plan("--modes", "baseline", "replay")
        self.assertEqual(len(plan["trials"]), 4)
        replay = [trial for trial in plan["trials"] if trial["mode"] == "replay"]
        for trial in replay:
            command = trial["stages"]["run"]["argv"]
            self.assertIn("--replay-takeover", command)
            self.assertNotIn("--agent", command)

    def test_catalog_v2_plan_covers_34_baselines_and_first_scenarios(self):
        manifest = json.loads(self.baseline.read_text())
        manifest.update(baseline.profile_contract("catalog_v2"))
        manifest["manifest_sha256"] = baseline.manifest_digest(manifest)
        self.baseline.write_text(json.dumps(manifest))
        args = ["--task-id-space", "legacy", "--tasks", *map(str, baseline.CATALOG_V2_TASK_IDS),
                "--baseline", str(self.baseline), "--device", "emulator-5998",
                "--output-dir", str(self.root / "catalog"), "--modes", "baseline", "replay"]
        plan, _ = qualification.build_plan(qualification.parser().parse_args(args))
        self.assertEqual(sum(trial["qualification_mode"] == "baseline" for trial in plan["trials"]), 34)
        self.assertEqual(plan["scenario_policy"], "first")
        self.assertEqual(sum(trial["qualification_mode"] == "replay" for trial in plan["trials"]), 34)
        self.assertFalse((self.root / "catalog").exists())

    def test_catalog_v2_qualification_rejects_new_instances_and_expanded_all(self):
        manifest = json.loads(self.baseline.read_text())
        manifest.update(baseline.profile_contract("catalog_v2"))
        manifest["manifest_sha256"] = baseline.manifest_digest(manifest)
        self.baseline.write_text(json.dumps(manifest))
        common = ["--task-id-space", "legacy", "--baseline", str(self.baseline), "--device", "emulator-5998",
                  "--output-dir", str(self.root / "catalog"), "--modes", "baseline", "replay"]
        retired_ids = set(retired_instances())
        for selection in (["--all"], ["--tasks", "2034"], ["--tasks", "2045"]):
            is_retired = selection[0] == "--tasks" and int(selection[1]) in retired_ids
            error = ValueError if is_retired else batch.BatchError
            message = "retired" if is_retired else "outside.*baseline"
            with self.subTest(selection=selection), self.assertRaisesRegex(error, message):
                qualification.build_plan(qualification.parser().parse_args([*selection, *common]))
        self.assertFalse((self.root / "catalog").exists())

    def test_catalog_v3_plan_preserves_46_admissions_and_covers_42_active_baselines(self):
        manifest = json.loads(self.baseline.read_text())
        manifest.update(baseline.profile_contract("catalog_v3"))
        manifest["manifest_sha256"] = baseline.manifest_digest(manifest)
        self.baseline.write_text(json.dumps(manifest))
        historical_ids = set(baseline.CATALOG_V3_TASK_IDS)
        self.assertEqual(len(manifest["allowed_task_ids"]), 46)
        self.assertEqual(set(manifest["allowed_task_ids"]), historical_ids)
        retired_ids = historical_ids & set(retired_instances())
        self.assertEqual(retired_ids, {2036, 2037, 2039, 2045})
        common = ["--task-id-space", "legacy", "--baseline", str(self.baseline),
                  "--device", "emulator-5998", "--output-dir", str(self.root / "catalog"),
                  "--modes", "baseline", "replay"]
        with self.assertRaisesRegex(ValueError, "retired"):
            qualification.build_plan(qualification.parser().parse_args(
                ["--tasks", *map(str, sorted(historical_ids)), *common]))
        active_ids = historical_ids - retired_ids
        plan, _ = qualification.build_plan(qualification.parser().parse_args(
            ["--tasks", *map(str, sorted(active_ids)), *common]))
        self.assertEqual(sum(t["qualification_mode"] == "baseline" for t in plan["trials"]), 42)
        self.assertEqual(plan["scenario_policy"], "first")
        self.assertEqual(sum(t["qualification_mode"] == "replay" for t in plan["trials"]), 42)
        self.assertEqual({t["task_id"] for t in plan["trials"]}, active_ids)
        self.assertEqual(plan["environment"]["baseline"]["allowed_task_ids"], manifest["allowed_task_ids"])
        self.assertEqual(json.loads(self.baseline.read_text()), manifest)
        self.assertFalse((self.root / "catalog").exists())

    def test_catalog_v4_plan_preserves_54_admissions_and_covers_48_active_baselines(self):
        manifest = json.loads(self.baseline.read_text())
        manifest.update(baseline.profile_contract("catalog_v4"))
        manifest["manifest_sha256"] = baseline.manifest_digest(manifest)
        self.baseline.write_text(json.dumps(manifest))
        historical_ids = set(baseline.CATALOG_V4_TASK_IDS)
        self.assertEqual(len(manifest["allowed_task_ids"]), 54)
        self.assertEqual(set(manifest["allowed_task_ids"]), historical_ids)
        retired_ids = historical_ids & set(retired_instances())
        self.assertEqual(retired_ids, {2036, 2037, 2039, 2045, 2047, 2053})
        common = ["--task-id-space", "legacy", "--baseline", str(self.baseline),
                  "--device", "emulator-5998", "--output-dir", str(self.root / "catalog"),
                  "--modes", "baseline", "replay"]
        with self.assertRaisesRegex(ValueError, "retired"):
            qualification.build_plan(qualification.parser().parse_args(
                ["--tasks", *map(str, sorted(historical_ids)), *common]))
        active_ids = historical_ids - retired_ids
        plan, _ = qualification.build_plan(qualification.parser().parse_args(
            ["--tasks", *map(str, sorted(active_ids)), *common]))
        self.assertEqual(sum(t["qualification_mode"] == "baseline" for t in plan["trials"]), 48)
        self.assertEqual(plan["scenario_policy"], "first")
        self.assertEqual(sum(t["qualification_mode"] == "replay" for t in plan["trials"]), 48)
        self.assertEqual({t["task_id"] for t in plan["trials"]}, active_ids)
        self.assertEqual(plan["environment"]["baseline"]["allowed_task_ids"], manifest["allowed_task_ids"])
        self.assertEqual(json.loads(self.baseline.read_text()), manifest)
        self.assertFalse((self.root / "catalog").exists())

    def test_catalog_v1_qualification_keeps_old_scope_and_refuses_expanded_all(self):
        manifest = json.loads(self.baseline.read_text())
        manifest.update(baseline.profile_contract("catalog_v1"))
        manifest["manifest_sha256"] = baseline.manifest_digest(manifest)
        self.baseline.write_text(json.dumps(manifest))
        common = ["--task-id-space", "legacy", "--baseline", str(self.baseline), "--device", "emulator-5998",
                  "--output-dir", str(self.root / "catalog"), "--modes", "baseline", "replay"]
        args = ["--task-id-space", "legacy", "--tasks", *map(str, [157, *range(2001, 2028)]), *common]
        plan, _ = qualification.build_plan(qualification.parser().parse_args(args))
        self.assertEqual(sum(t["qualification_mode"] == "baseline" for t in plan["trials"]), 28)
        self.assertEqual(plan["scenario_policy"], "first")
        self.assertEqual(sum(t["qualification_mode"] == "replay" for t in plan["trials"]), 28)
        with self.assertRaises(batch.BatchError):
            qualification.build_plan(qualification.parser().parse_args(["--all", *common]))
        self.assertFalse((self.root / "catalog").exists())

    def test_validation_never_instantiates_environment_or_writes_output(self):
        with patch.object(batch, "create_environment", side_effect=AssertionError("unexpected device")), redirect_stdout(io.StringIO()):
            self.assertEqual(qualification.main(self.args + ["--validate-only"]), 0)
        self.assertFalse((self.root / "qualification").exists())

    def test_programmatic_model_stage_is_rejected_before_any_output(self):
        plan, contexts = self.plan()
        plan["trials"][0]["stages"]["run"] = {"argv": ["model-command"]}
        with self.assertRaises(batch.BatchError):
            qualification.run_plan(plan, contexts)
        self.assertFalse((self.root / "qualification").exists())

    def test_replay_flag_cannot_be_removed(self):
        plan, _ = self.plan("--modes", "replay")
        plan["trials"][0]["stages"]["run"]["argv"].remove("--replay-takeover")
        with self.assertRaises(batch.BatchError):
            qualification.validate_execution_plan(plan)

    def execute(self, *, modes=("baseline",), prepare_error=None, replay_change=None,
                fail_restore=None, fail_seal=False, sources=None):
        events = []
        adapter = multi_tests.MultiLifecycleTests.fake_adapter(self)
        with patch.object(planning, "adapter", return_value=adapter):
            plan, contexts = self.plan("--modes", *modes)
            manager = FakeManager(plan["environment"], events, fail_restore=fail_restore, fail_seal=fail_seal)
            recorded = RecordedFakeExecutor(plan, contexts)

            def execute(stage):
                if "lifecycle" in stage:
                    self.assertEqual(stage["argv"][-1], "None", "old generation manifest must never be reused")
                    events.append("prepare")
                    output = Path(stage["output"])
                    output.mkdir(parents=True)
                    (output / "partial.json").write_text('{"partial":true}')
                    if prepare_error:
                        raise prepare_error
                    owner = output / "owner.json"
                    owner.write_text("{}")
                    report = {"task_id": stage["lifecycle"]["task_id"], "phase": "prepare",
                              "passed": True, "owner": str(owner)}
                    batch.write_json(output / "result.json", report)
                    (output.parent / "stdout.log").write_text(json.dumps({"directory": str(output)}) + "\n")
                    return 0
                self.assertIn("--replay-takeover", stage["argv"])
                events.append("replay")
                def enrich(trial, phase, report, config, directory):
                    context = contexts[trial["task_id"]]
                    suite = context["suites"][trial["scenario_id"]]
                    config.update(budgets=trial["budgets"], scenario=suite["scenario"], flow=suite["flow"])
                    return replay_change(report, config) if replay_change else 0
                recorded.change = enrich
                return recorded(stage)

            with patch.object(qualification, "instance_id", side_effect=AssertionError("Do not reinterpret frozen plans")), \
                 patch.object(batch, "verify_sources", side_effect=sources), redirect_stdout(io.StringIO()):
                code, summary = qualification.run_plan(plan, contexts, executor=execute, environment_factory=lambda _: manager)
        return code, summary, manager, events, plan

    def test_baseline_prepares_seals_and_restores_each_task_without_agent(self):
        code, summary, manager, events, plan = self.execute()
        self.assertEqual(code, 0)
        self.assertEqual(events, ["before_qualification", "begin_trial", "prepare", "mark_prepared",
                                  "seal_result", "after_qualification"] * 2)
        self.assertEqual(len(manager.seals), 2)
        self.assertTrue(all(item["task_success"] is None and item["model_calls"] == 0 for item in manager.seals))
        data = json.loads((Path(plan["directory"]) / "metrics.json").read_text())
        self.assertEqual(data["reset_attempts"], 4)
        self.assertEqual(data["by_mode"]["baseline"], {"planned": 2, "prepared": 2, "complete": 2})
        self.assertNotIn("task_success_rate", data)
        self.assertEqual(summary["status"], "COMPLETE")
        self.assertEqual(summary["numbering_version"], plan["numbering_version"])
        self.assertEqual([trial["instance_id"] for trial in summary["trials"]],
                         [trial["instance_id"] for trial in plan["trials"]])

    def test_baseline_and_replay_have_distinct_engineering_counts_no_scores(self):
        code, summary, manager, events, _ = self.execute(modes=("baseline", "replay"))
        self.assertEqual(code, 0)
        self.assertEqual(events.count("replay"), 2)
        self.assertEqual(manager.calls, 8)
        self.assertTrue(all(item["task_success"] is None and item["recovery_success"] is None for item in summary["trials"]))
        self.assertEqual(qualification.metrics(summary)["by_mode"]["replay"]["complete"], 2)

    def test_partial_prepare_failure_seals_original_error_then_restores_and_stops(self):
        code, summary, manager, events, _ = self.execute(prepare_error=RuntimeError("partial fixture"))
        self.assertEqual(code, 2)
        self.assertEqual(events[-2:], ["seal_result", "after_qualification_error"])
        self.assertEqual(manager.seals[0]["error"]["message"], "partial fixture")
        self.assertEqual(summary["trials"][0]["failed_phase"], "prepare")
        self.assertEqual(summary["trials"][1]["status"], "NOT_RUN")

    def test_restore_failure_is_not_retried_or_hidden_by_prepare_pass(self):
        code, summary, manager, events, _ = self.execute(fail_restore=2)
        self.assertEqual(code, 2)
        self.assertEqual(manager.calls, 2)
        self.assertTrue(summary["trials"][0]["qualification_passed"])
        self.assertEqual(summary["trials"][0]["failed_phase"], "environment_reset")
        self.assertEqual(summary["trials"][0]["status"], "FAILED")

    def test_before_restore_failure_never_prepares(self):
        code, _, manager, events, _ = self.execute(fail_restore=1)
        self.assertEqual(code, 2)
        self.assertEqual(events, ["before_qualification"])
        self.assertEqual(manager.calls, 1)

    def test_seal_failure_preserves_scene_without_reset(self):
        code, _, manager, events, _ = self.execute(fail_seal=True)
        self.assertEqual(code, 2)
        self.assertEqual(manager.calls, 1)
        self.assertEqual(events[-1], "seal_result")

    def test_live_control_process_error_preserves_scene_without_seal_or_reset(self):
        code, _, manager, events, _ = self.execute(prepare_error=batch.ControlProcessError("still running"))
        self.assertEqual(code, 2)
        self.assertEqual(manager.calls, 1)
        self.assertNotIn("seal_result", events)

    def test_source_change_after_prepare_preserves_scene(self):
        count = 0
        def sources(plan):
            nonlocal count
            count += 1
            if count == 4:
                raise batch.SourceIntegrityError("source changed")
        code, _, manager, events, _ = self.execute(sources=sources)
        self.assertEqual(code, 2)
        self.assertEqual(manager.calls, 1)
        self.assertNotIn("seal_result", events)

    def test_replay_with_agent_decision_is_rejected_and_recovered(self):
        def decision(report, config):
            report["counts"]["decisions"]["prefix"] = 1
        code, summary, manager, events, _ = self.execute(modes=("replay",), replay_change=decision)
        self.assertEqual(code, 2)
        self.assertEqual(events[-2:], ["seal_result", "after_qualification_error"])
        self.assertIn("Agent calls", summary["trials"][0]["error"]["message"])
        self.assertIsNone(manager.seals[0]["task_success"])


if __name__ == "__main__":
    unittest.main()

"""Multi-task plans and ownership sequencing, without devices or model calls."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import yaml

from scripts import run_resumebench_batch as batch
from resumebench.batch import planning
from resumebench.core.instances import get_instance, instance_metadata, INSTANCE_PATH
from tests.paths import PROJECT_ROOT as ROOT
from tests.cli.test_resumebench_batch import RecordedFakeExecutor
from tests.cli.environment_fixtures import baseline_file


class MultiPlanTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.base = ["--device", "offline-multi-test", "--output-dir", str(self.root / "batch")]
        guard = patch.object(batch.subprocess, "Popen", side_effect=AssertionError("unexpected process"))
        guard.start()
        self.addCleanup(guard.stop)

    def plan(self, *args):
        return batch.build_plan(batch.parser().parse_args(["--save-details", "--task-id-space", "legacy"] + self.base + list(args)))

    def test_parameter_binding_freezes_declared_values_and_rejects_racing_metadata(self):
        record, metadata = get_instance(2038), instance_metadata(2038)
        with patch.object(planning, "get_instance", return_value=record), \
                patch.object(planning, "instance_metadata", return_value=metadata):
            binding = planning._instance_binding(2038)
            self.assertEqual(binding["parameters"], record["parameters"])
            binding["parameters"]["initial_text"] = "changed only in caller"
            self.assertEqual(record["parameters"]["initial_text"], "Milk.")
            self.assertNotIn("parameters", metadata)
            metadata["parameters_sha256"] = "0" * 64
            with self.assertRaisesRegex(ValueError, "changed"):
                planning._instance_binding(2038)
        with patch.object(planning, "get_instance", return_value=None), \
                patch.object(planning, "instance_metadata", return_value=instance_metadata(2038)):
            with self.assertRaisesRegex(ValueError, "matching parameter"):
                planning._instance_binding(2038)

    def test_plan_freezes_one_template_binding_per_task_without_sharing_trial_objects(self):
        with patch.object(planning, "_instance_binding", wraps=planning._instance_binding) as bind:
            plan, _ = self.plan("--tasks", "2008", "2013", "--repetitions", "2")
        self.assertEqual(bind.call_count, 2)
        for trial in plan["trials"]:
            self.assertEqual(trial["instance"], instance_metadata(trial["task_id"]))
        self.assertIn(str(INSTANCE_PATH), {row["path"] for row in plan["sources"]})
        plan["trials"][0]["instance"]["template_id"] = "mutated"
        self.assertNotEqual(plan["trials"][1]["instance"]["template_id"], "mutated")

    def snapshot_plan(self, *args):
        # Exercise currently registered tasks covered by the historical v4
        # baseline; its original admission scope stays immutable after retirement.
        # Never widen a historical immutable baseline just to keep --all valid.
        args = list(args)
        if "--all" in args:
            from resumebench.environments.baseline import CATALOG_V4_TASK_IDS
            position = args.index("--all")
            registered = {task["id"] for task in json.loads(
                (ROOT / "resumebench/configs/tasks.json").read_text())["tasks"]}
            active_catalog = [task_id for task_id in CATALOG_V4_TASK_IDS if task_id in registered]
            args[position:position + 1] = ["--tasks", *map(str, active_catalog)]
        manifest = baseline_file(self.root, profile="catalog_v4")
        return self.plan(*args, "--device", "emulator-5998", "--environment-baseline", str(manifest))

    def test_snapshot_only_task_and_all_require_baseline_before_any_execution(self):
        for selection in (("--tasks", "2030"), ("--tasks", "2008", "2030"), ("--all",)):
            for mode in ("no_takeover", "takeover", "replay"):
                with self.subTest(selection=selection, mode=mode), self.assertRaisesRegex(batch.BatchError, "--environment-baseline"):
                    self.plan(*selection, "--modes", mode)
        self.assertFalse((self.root / "batch").exists())

    def test_snapshot_only_task_accepts_normal_takeover_and_replay_without_cleanup(self):
        for modes in (("no_takeover", "takeover"), ("replay",)):
            with self.subTest(modes=modes):
                plan, _ = self.snapshot_plan("--tasks", "2030", "--modes", *modes)
                self.assertEqual(len(plan["trials"]), len(modes))
                for trial in plan["trials"]:
                    self.assertEqual(set(trial["stages"]), {"environment_restore_before", "prepare", "run"})
                    self.assertEqual(trial["prepare_state"], "entry" if trial["mode"] == "replay" else "baseline")
                    self.assertIn("--initialize", trial["stages"]["prepare"]["argv"])
        self.assertFalse((self.root / "batch").exists())

    def test_legacy_subset_still_has_prepare_run_cleanup_without_snapshot(self):
        plan, _ = self.plan("--tasks", "2001", "2026", "--modes", "no_takeover")
        self.assertNotIn("environment", plan)
        for trial in plan["trials"]:
            self.assertEqual(set(trial["stages"]), {"prepare", "run", "cleanup"})

    def test_active_catalog_v4_tasks_have_one_normal_and_all_52_scenarios(self):
        plan, contexts = self.snapshot_plan("--all", "--scenario-policy", "all")
        self.assertEqual(len(plan["environment"]["baseline"]["allowed_task_ids"]), 54)
        self.assertEqual(len(plan["task_ids"]), 48)
        self.assertEqual(len(plan["trials"]), 100)
        normal = [t for t in plan["trials"] if t["mode"] == "no_takeover"]
        takeover = [t for t in plan["trials"] if t["mode"] == "takeover"]
        self.assertEqual(len(normal), 48)
        self.assertEqual(len(takeover), 52)
        self.assertEqual(len({t["scenario_id"] for t in takeover}), 52)
        self.assertEqual(len({t["app"] for t in normal}), 10)
        for trial in plan["trials"]:
            self.assertEqual(trial["budgets"]["task"], 30)
            self.assertEqual(trial["prepare_state"], "baseline")
            self.assertEqual(trial["stages"]["prepare"]["lifecycle"]["state"], "baseline")
        self.assertFalse((self.root / "batch").exists())

    def test_all_task_repetitions_keep_one_normal_per_task_and_one_per_scene(self):
        self.base = self.base[:2]  # Exercise the default location with --all.
        plan, _ = self.snapshot_plan("--all", "--scenario-policy", "all", "--repetitions", "2")
        self.assertEqual(Path(plan["directory"]), ROOT / "results" /
                         f'qwen_no_takeover+takeover_48tasks_30steps_{plan["batch_id"]}')
        self.assertEqual(len(plan["task_ids"]), 48)
        self.assertEqual(len(plan["trials"]), 200)
        self.assertEqual(sum(t["mode"] == "no_takeover" for t in plan["trials"]), 96)
        self.assertEqual(sum(t["mode"] == "takeover" for t in plan["trials"]), 104)
        self.assertEqual(len({t["id"] for t in plan["trials"]}), 200)
        self.assertFalse(Path(plan["directory"]).exists())

    def test_default_name_counts_tasks_not_scenarios_or_repetitions(self):
        args = batch.parser().parse_args(["--save-details", "--task-id-space", "legacy"] + self.base[:2] + ["--tasks", "2004", "2006", "--agent", "deepseek",
            "--modes", "replay", "takeover", "no_takeover", "--repetitions", "3", "--scenario-policy", "all"])
        with patch.object(Path, "mkdir", side_effect=AssertionError("Planning created a directory")):
            plan, _ = batch.build_plan(args)
        directory = ROOT / "results" / f'deepseek_no_takeover+takeover+replay_2tasks_30steps_{plan["batch_id"]}'
        self.assertEqual(Path(plan["directory"]), directory)
        self.assertEqual(plan["task_ids"], [2004, 2006])
        self.assertEqual(len(plan["trials"]), 30)
        self.assertEqual(plan["trials"][0]["mode"], "replay")
        for trial in plan["trials"]:
            for phase, stage in trial["stages"].items():
                self.assertEqual(Path(stage["output"]), directory / trial["id"] / phase / "results")
        self.assertFalse(directory.exists())

    def test_default_validate_and_dry_run_do_not_create_results_or_execute(self):
        with patch.object(Path, "mkdir", side_effect=AssertionError("Offline command created a directory")), \
                patch.object(batch, "run_plan", side_effect=AssertionError("Offline command started execution")):
            for flag in ("--validate-only", "--dry-run"):
                output = io.StringIO()
                with self.subTest(flag=flag), redirect_stdout(output):
                    self.assertEqual(batch.main(["--task-id-space", "legacy"] + self.base[:2] + ["--tasks", "2004", "2006", flag]), 0)
                value = json.loads(output.getvalue())
                if flag == "--dry-run":
                    self.assertEqual(Path(value["directory"]).parent, ROOT / "results")
                    self.assertTrue(Path(value["directory"]).name.startswith("qwen_no_takeover+takeover_2tasks_30steps_"))

    def test_first_scene_and_repetitions_do_not_multiply_normal_by_scene(self):
        plan, _ = self.plan("--tasks", "2004", "2006", "--repetitions", "2")
        self.assertEqual(Path(plan["directory"]), self.root / "batch")
        self.assertEqual(len(plan["trials"]), 8)
        self.assertEqual(plan["scenario_policy"], "first")
        self.assertEqual(sum(t["mode"] == "no_takeover" for t in plan["trials"]), 4)
        self.assertEqual(sum(t["mode"] == "takeover" for t in plan["trials"]), 4)
        first, _ = self.snapshot_plan("--all", "--scenario-policy", "first")
        self.assertEqual(len(first["trials"]), 96)
        outputs = [s["output"] for t in plan["trials"] for s in t["stages"].values()]
        self.assertEqual(len(outputs), len(set(outputs)))

    def test_replay_prepares_entries_and_filters_explicit_rollback(self):
        self.base = self.base[:2]
        plan, _ = self.plan("--tasks", "2004", "--scenarios", "contacts_2004_discard_update", "--modes", "replay")
        self.assertEqual(Path(plan["directory"]), ROOT / "results" / f'no_model_replay_1tasks_0steps_{plan["batch_id"]}')
        trial = plan["trials"][0]
        self.assertEqual(trial["prepare_state"], "entry")
        self.assertIn("--replay-takeover", trial["stages"]["run"]["argv"])
        self.assertEqual(trial["takeover_type"], ["6_progress_rollback"])
        all_replay, _ = self.snapshot_plan("--all", "--modes", "replay", "--scenario-policy", "all")
        self.assertEqual(len(all_replay["trials"]), 52)

    def test_unknown_or_incompatible_selections_refuse_before_execution(self):
        for args in (("--tasks", "9999"), ("--tasks", "2008", "2008"),
                     ("--tasks", "2008", "--scenarios", "contacts_2004_discard_update"),
                     ("--tasks", "2008", "2004", "--scenarios", "contacts_2004_discard_update"),
                     ("--tasks", "2008", "--modes", "no_takeover", "--scenarios", "clock_2008_delete_obsolete_alarm"),
                     ("--all", "--max-decisions", "21")):
            with self.subTest(args=args), self.assertRaises((ValueError, batch.BatchError)):
                self.plan(*args)

    def test_registry_cannot_route_task_to_wrong_adapter_or_scenario(self):
        original = yaml.safe_load((ROOT / "resumebench/configs/recipes.yaml").read_text())
        for index, mutate in enumerate((lambda x: x["recipes"][0].update(adapter="apps_v1"),
                lambda x: x["recipes"][0]["scenarios"][0].update(id="clock_2008_delete_obsolete_alarm"),
                lambda x: x["recipes"][0].update(prepare_timeout_seconds=0))):
            value = deepcopy(original)
            mutate(value)
            path = self.root / f"invalid-{index}.yaml"
            path.write_text(yaml.safe_dump(value))
            with self.subTest(index=index), self.assertRaises((ValueError, batch.BatchError)):
                self.snapshot_plan("--all", "--recipes", str(path))

    def test_manifest_map_resolves_relative_to_map_and_requires_existing_original(self):
        original = self.root / "owned.json"
        original.write_text("{}")
        mapping = self.root / "fixtures.json"
        mapping.write_text(json.dumps({"2026": "owned.json"}))
        plan, _ = self.plan("--tasks", "2026", "--fixture-manifests", str(mapping))
        self.assertEqual(plan["fixture_manifests"], {"2026": str(original)})
        self.assertIn(str(original), plan["trials"][0]["stages"]["prepare"]["argv"])
        original.unlink()
        with self.assertRaises(batch.BatchError):
            self.plan("--tasks", "2026", "--fixture-manifests", str(mapping))


class MultiLifecycleTests(unittest.TestCase):
    setUp = MultiPlanTests.setUp
    plan = MultiPlanTests.plan
    def fake_adapter(self):
        def build(task_id, phase, *, state, scenario_id, manifest, initialize, device_args, output, python):
            return {"argv": ["offline-fixture", str(task_id), phase, state, str(manifest)],
                    "output": str(output), "timeout_seconds": 10, "result_layout": "direct"}
        def verify(path, report, code, *, task, suite, state, phase):
            if code or not report.get("passed") or report["task_id"] != task["id"] or report["phase"] != phase:
                raise ValueError("fixture failure")
            return {"status": "true"}
        registered = json.loads((ROOT / "resumebench/configs/tasks.json").read_text())["tasks"]
        return SimpleNamespace(TASK_IDS={task["id"] for task in registered}, build_stage=build, verify_stage=verify,
                               extract_manifest=lambda report: report.get("owner"), source_paths=lambda: [])

    def execute_multi(self, change=None):
        with patch.object(planning, "adapter", return_value=self.fake_adapter()):
            plan, contexts = self.plan("--tasks", "2008", "2026")
            fake_run = RecordedFakeExecutor(plan, contexts)
            seen = []
            def execute(stage):
                if "lifecycle" not in stage:
                    def enrich(trial, phase, report, config, directory):
                        context = contexts[trial["task_id"]]
                        suite = context["suites"].get(trial["scenario_id"], context["suite"])
                        config.update(budgets=trial["budgets"], scenario=suite["scenario"], flow=suite["flow"])
                        report["seconds"] = 2.5
                        return change(trial, phase, report, config, directory) if change else 0
                    fake_run.change = enrich
                    code = fake_run(stage)
                    seen.append((int(next(t["task_id"] for t in plan["trials"] if stage is t["stages"]["run"])), "run", None))
                    return code
                binding = stage["lifecycle"]
                output = Path(stage["output"])
                output.mkdir(parents=True)
                tid, phase = binding["task_id"], binding["phase"]
                seen.append((tid, phase, stage["argv"][-1]))
                owner = output / "owner.json"
                owner.write_text(json.dumps({"task_id": tid}))
                report = {"task_id": tid, "phase": phase, "passed": True, "owner": str(owner)}
                if phase == "cleanup" and tid == 2008:
                    report["owner"] = None
                batch.write_json(output / "result.json", report)
                (output.parent / "stdout.log").write_text(json.dumps({"directory": str(output)}) + "\n")
                return 0
            with redirect_stdout(io.StringIO()):
                code, summary = batch.run_plan(plan, contexts, executor=execute)
            return code, summary, seen, plan

    def test_two_apps_pass_ownership_between_stages_and_emit_complete_reports(self):
        code, summary, seen, plan = self.execute_multi()
        self.assertEqual(code, 0)
        self.assertEqual(summary["status"], "COMPLETE")
        self.assertEqual([p for _, p, _ in seen], ["prepare", "run", "cleanup"] * 4)
        self.assertEqual(seen[0][2], "None")
        self.assertIn("prepare/results/owner.json", seen[2][2])
        self.assertEqual(seen[3][2], "None")  # legacy cleanup released its owner
        self.assertIn("cleanup/results/owner.json", seen[9][2])  # App reset preserves fixture ownership
        directory = Path(plan["directory"])
        for name in ("summary.json", "metrics.json", "trials.csv", "report.md", "fixture-manifests.json"):
            self.assertTrue((directory / name).is_file(), name)
        mapping = json.loads((directory / "fixture-manifests.json").read_text())
        self.assertNotIn("2008", mapping)
        self.assertIn("2026", mapping)

    def test_normal_failure_still_cleans_and_runs_remaining_app(self):
        def failed(trial, phase, report, config, directory):
            if trial["task_id"] == 2008 and trial["mode"] == "no_takeover":
                report.update(agent_done=False, termination_reason="budget_exhausted", task_success=False)
                report["counts"]["decisions"]["task"] = trial["budgets"]["task"]
                return 1
            return 0
        code, summary, seen, _ = self.execute_multi(failed)
        self.assertEqual(code, 1)
        self.assertEqual(len(seen), 12)
        self.assertTrue(all(t["status"] == "COMPLETE" for t in summary["trials"]))

    def test_provider_error_stops_and_is_not_an_ordinary_failed_score(self):
        def failed(trial, phase, report, config, directory):
            report.update(agent_done=False, termination_reason="agent_error", task_success=None,
                          evaluation_status="not_evaluated", error={"type": "ConnectionError", "message": "offline test"})
            return 1
        code, summary, seen, plan = self.execute_multi(failed)
        self.assertEqual(code, 2)
        self.assertEqual([p for _, p, _ in seen], ["prepare", "run"])
        self.assertNotIn("run", summary["trials"][0])
        self.assertTrue(summary["trials"][0]["diagnostic_verified"])
        self.assertEqual(summary["trials"][0]["run_error"]["termination_reason"], "agent_error")
        self.assertTrue(all(t["status"] == "NOT_RUN" for t in summary["trials"][1:]))
        self.assertTrue((Path(plan["directory"]) / "report.md").is_file())


if __name__ == "__main__":
    unittest.main()

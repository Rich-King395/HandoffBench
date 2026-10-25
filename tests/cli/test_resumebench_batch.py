"""Offline batch lifecycle and failure tests; no subprocess/device/API calls."""

from tests.paths import PROJECT_ROOT
from copy import deepcopy
from contextlib import redirect_stdout
import builtins
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import yaml

from scripts import run_resumebench_batch as batch
from scripts.clock import prepare_clock_2008 as clock

ROOT = PROJECT_ROOT
FIXTURES = ROOT / "tests/fixtures/clock_2008"


def ui(name):
    value = json.loads((FIXTURES / (name + ".json")).read_text())
    value["xml"] = (FIXTURES / (name + ".xml")).read_text()
    return value


class RecordedFakeExecutor:
    """Emits synthetic receipts using recorded UI, never a real command."""
    def __init__(self, plan, contexts, change=None):
        self.plan, self.contexts, self.change = plan, contexts, change
        self.calls = []

    def __call__(self, stage):
        output = Path(stage["output"])
        output.mkdir(parents=True, exist_ok=False)
        phase = output.parent.name
        trial = next(t for t in self.plan["trials"] if stage in t["stages"].values())
        context = self.contexts[trial["task_id"]]
        directory = output / ("run-" + str(len(self.calls)))
        directory.mkdir()
        self.calls.append((trial["id"], phase))
        code = 0
        config = None
        if phase in {"prepare", "cleanup"}:
            state_name = trial["prepare_state"] if phase == "prepare" else "clean"
            state = ui("handoff" if state_name == "clean" else state_name)
            capture = directory / "captures/000_final"
            capture.mkdir(parents=True)
            batch.write_json(capture / "state.json", state)
            report = {"task_id": trial["task_id"], "scope": "fixture_preparation_not_agent_evaluation", "passed": True,
                      "model_calls": 0, "requested_state": state_name, "session_cleanup": {"status": "ok"},
                      "captures": [str(capture)], "final_inventory": clock.inspect_alarm_list(state),
                      "final_check": "clock_2008_" + ("home" if state_name == "baseline" else state_name)}
        else:
            replay = trial["mode"] == "replay"
            mode = "no_takeover" if trial["mode"] == "no_takeover" else "takeover"
            config = {"task": context["task"], "mode": mode, "checks": context["suite"]["checks"].config,
                      "budget_policy": batch.BUDGET_POLICY,
                      "metadata": {"scope": "takeover_replay_only" if replay else "agent_evaluation",
                                   "agent": None if replay else {"name": trial["agent"], "model": "offline-test-model"}}}
            report = {"task_id": trial["task_id"], "mode": mode, "scenario_id": trial["scenario_id"],
                      "run_id": directory.name, "run_dir": str(directory), "budgets": trial["budgets"],
                      "budget_policy": batch.BUDGET_POLICY,
                      "session_cleanup": {"status": "ok"}, "evaluation_status": "not_evaluated" if replay else "ok",
                      "termination_reason": "takeover_replay_only" if replay else "agent_done", "agent_done": not replay,
                      "task_success": None if replay else True,
                      "recovery_success": True if mode == "takeover" and not replay else None,
                      "takeover_status": "NOT_APPLICABLE" if mode == "no_takeover" else "VALID",
                      "task_check": {"status": "error" if replay else "true"},
                      "resume_check": {"status": "true"} if mode == "takeover" and not replay else None,
                      "counts": {"decisions": {"task": 0 if mode == "takeover" else 3,
                                               "prefix": 1 if mode == "takeover" and not replay else 0,
                                               "resume": 1 if mode == "takeover" and not replay else 0},
                                 "agent_gui_actions": 0 if replay else 1, "takeover_actions": 0 if mode == "no_takeover" else 1}}
        if self.change:
            code = self.change(trial, phase, report, config, directory) or 0
        batch.write_json(directory / "result.json", report)
        if config is not None:
            batch.write_json(directory / "config.json", config)
        receipt = {"run_dir" if phase == "run" else "directory": str(directory)}
        (output.parent / "stdout.log").write_text(json.dumps(receipt) + "\n")
        (output.parent / "stderr.log").write_text("")
        return code


class DecisionCountsTests(unittest.TestCase):
    def setUp(self):
        self.trial = {"mode": "takeover", "budgets": {"task": 30, "prefix": None, "resume": None}}
        self.report = {"counts": {"decisions": {"task": 0, "prefix": 2, "resume": 6},
                                  "agent_gui_actions": 7, "takeover_actions": 2}}

    def test_takeover_counts_use_shared_budget_with_no_phase_limits(self):
        self.assertEqual(batch.verify_counts(self.report, self.trial), self.report["counts"])
        self.report["counts"]["decisions"].update(prefix=2, resume=28)
        self.assertEqual(batch.verify_counts(self.report, self.trial), self.report["counts"])

    def test_configured_total_has_no_fixed_ceiling_and_excludes_user_actions(self):
        self.trial["budgets"]["task"] = 250
        self.report["counts"]["decisions"].update(prefix=7, resume=243)
        self.report["counts"]["takeover_actions"] = 1000
        self.assertEqual(batch.verify_counts(self.report, self.trial), self.report["counts"])
        self.report["counts"]["decisions"]["resume"] += 1
        with self.assertRaisesRegex(batch.BatchError, "shared task budget"):
            batch.verify_counts(self.report, self.trial)

    def test_takeover_counts_cannot_exceed_shared_budget(self):
        self.report["counts"]["decisions"].update(prefix=2, resume=29)
        with self.assertRaisesRegex(batch.BatchError, "shared task budget"):
            batch.verify_counts(self.report, self.trial)

    def test_takeover_counts_cannot_use_normal_task_phase(self):
        self.report["counts"]["decisions"]["task"] = 1
        with self.assertRaises(batch.BatchError):
            batch.verify_counts(self.report, self.trial)

    def test_explicit_legacy_phase_limits_are_still_checked(self):
        for phase, limit in (("prefix", 1), ("resume", 5)):
            with self.subTest(phase=phase):
                trial = deepcopy(self.trial)
                trial["budgets"][phase] = limit
                with self.assertRaises(batch.BatchError):
                    batch.verify_counts(self.report, trial)


class BatchTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        # Keep the original v1 contract regression independent of the v2
        # production registry, whose multi-App lifecycle has separate tests.
        self.recipes = self.directory / "clock-v1.yaml"
        self.recipes.write_text(yaml.safe_dump({"version": 1, "recipes": [{
            "task_id": 2008, "scenario_id": "clock_2008_delete_obsolete_alarm", "adapter": "clock_delete_v1",
            "helper": "scripts/clock/prepare_clock_2008.py", "cleanup_check": "clock_2008_goal",
            "prepare_timeout_seconds": 300, "run_timeout_seconds": 1200, "cleanup_timeout_seconds": 300}]}))
        self.base = ["--recipes", str(self.recipes), "--tasks", "2008", "--device", "batch-test-device",
                     "--output-dir", str(self.directory / "batch")]
        # Every test proves it cannot escape into process execution.
        self.process = patch.object(batch.subprocess, "Popen", side_effect=AssertionError("Unexpected subprocess"))
        self.process.start()
        self.addCleanup(self.process.stop)

    def plan(self, *extra):
        return batch.build_plan(batch.parser().parse_args(["--save-details", "--task-id-space", "legacy"] + self.base + list(extra)))

    def execute(self, *extra, change=None):
        plan, contexts = self.plan(*extra)
        executor = RecordedFakeExecutor(plan, contexts, change)
        code, summary = batch.run_plan(plan, contexts, executor=executor)
        return code, summary, executor

    def test_validation_and_dry_run_make_no_process_or_output_directory(self):
        original_import = builtins.__import__
        original_read = Path.read_text
        def no_model_import(name, *args, **kwargs):
            if name.startswith(("openai", "dotenv", "resumebench.agents.qwen", "resumebench.models")):
                raise AssertionError("Unexpected Agent or credential import")
            return original_import(name, *args, **kwargs)
        def no_credentials(path, *args, **kwargs):
            if path.name == ".env":
                raise AssertionError("Unexpected credential file read")
            return original_read(path, *args, **kwargs)
        with patch.object(batch.subprocess, "run", side_effect=AssertionError("Unexpected subprocess")), \
                patch.object(builtins, "__import__", side_effect=no_model_import), \
                patch.object(Path, "read_text", no_credentials):
            for provider in ("qwen", "deepseek", "ui_voyager"):
                for flag in ("--validate-only", "--dry-run"):
                    output = io.StringIO()
                    with self.subTest(provider=provider, flag=flag), redirect_stdout(output):
                        self.assertEqual(batch.main(["--task-id-space", "legacy"] + self.base + ["--agent", provider, flag]), 0)
                    value = json.loads(output.getvalue())
                    self.assertEqual(value["agent"], provider)
        self.assertFalse((self.directory / "batch").exists())

    def test_plan_is_fixed_serial_and_has_separate_output_per_mode_and_repetition(self):
        plan, _ = self.plan("--modes", "replay", "no_takeover", "takeover", "--repetitions", "2")
        self.assertEqual(Path(plan["directory"]), self.directory / "batch")
        self.assertEqual(len(plan["trials"]), 6)
        self.assertEqual([t["prepare_state"] for t in plan["trials"]], ["entry", "baseline", "baseline"] * 2)
        outputs = [s["output"] for t in plan["trials"] for s in t["stages"].values()]
        self.assertEqual(len(outputs), len(set(outputs)))
        for trial in plan["trials"]:
            clean = trial["stages"]["cleanup"]["argv"]
            self.assertIn("--reset-test-alarm", clean)
            self.assertEqual(clean[clean.index("--state") + 1], "clean")
            self.assertNotIn("--reset-test-alarm", trial["stages"]["run"]["argv"])

    def test_default_output_name_keeps_provider_modes_task_count_and_original_batch_id(self):
        args = batch.parser().parse_args(["--save-details", "--task-id-space", "legacy"] + self.base[:-2] + [
            "--agent", "ui_voyager", "--modes", "replay", "takeover", "no_takeover", "--repetitions", "3"])
        with patch.object(Path, "mkdir", side_effect=AssertionError("Planning created a directory")):
            plan, _ = batch.build_plan(args)
        self.assertRegex(plan["batch_id"], r"^\d{8}T\d{6}_\d{6}Z_[0-9a-f]{8}$")
        directory = ROOT / "results" / f'ui_voyager_no_takeover+takeover+replay_1tasks_30steps_{plan["batch_id"]}'
        self.assertEqual(Path(plan["directory"]), directory)
        self.assertEqual(len(plan["trials"]), 9)
        self.assertEqual([t["mode"] for t in plan["trials"][:3]], ["replay", "takeover", "no_takeover"])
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
                    self.assertEqual(batch.main(["--task-id-space", "legacy"] + self.base[:-2] + ["--modes", "no_takeover", flag]), 0)
                value = json.loads(output.getvalue())
                if flag == "--dry-run":
                    self.assertEqual(Path(value["directory"]).parent, ROOT / "results")
                    self.assertTrue(Path(value["directory"]).name.startswith("qwen_no_takeover_1tasks_30steps_"))

    def test_default_replay_directory_identifies_a_model_free_experiment(self):
        args = batch.parser().parse_args(["--task-id-space", "legacy"] + self.base[:-2] + ["--agent", "deepseek", "--modes", "replay"])
        plan, _ = batch.build_plan(args)
        self.assertEqual(Path(plan["directory"]), ROOT / "results" / f'no_model_replay_1tasks_0steps_{plan["batch_id"]}')
        self.assertEqual(plan["agent"], "deepseek")
        self.assertFalse(Path(plan["directory"]).exists())

    def test_default_both_modes_share_thirty_decisions_and_takeover_receives_total_cap(self):
        plan, _ = self.plan()
        self.assertEqual(plan["agent"], "qwen")
        for trial in plan["trials"]:
            self.assertEqual(trial["budgets"]["task"], 30)
            argv = trial["stages"]["run"]["argv"]
            self.assertEqual(argv[argv.index("--max-decisions") + 1], "30")
            self.assertEqual(argv[argv.index("--agent") + 1], "qwen")
        self.assertEqual(plan["trials"][1]["budgets"], {"task": 30, "prefix": None, "resume": None})

    def test_deepseek_selection_reaches_both_modes_and_replay_without_changing_budget(self):
        plan, _ = self.plan("--agent", "deepseek", "--modes", "no_takeover", "takeover", "replay")
        self.assertEqual(plan["agent"], "deepseek")
        sources = {item["path"] for item in plan["sources"]}
        self.assertIn(str(ROOT / "resumebench/models/__init__.py"), sources)
        self.assertIn(str(ROOT / "resumebench/models/api_method_deepseek.py"), sources)
        for trial in plan["trials"]:
            self.assertEqual(trial["agent"], "deepseek")
            self.assertEqual(trial["budgets"]["task"], 30)
            argv = trial["stages"]["run"]["argv"]
            self.assertEqual(argv[argv.index("--agent") + 1], "deepseek")
            self.assertEqual(argv[argv.index("--max-decisions") + 1], "30")
            self.assertNotIn("--agent", trial["stages"]["prepare"]["argv"])
            self.assertNotIn("--agent", trial["stages"]["cleanup"]["argv"])

    def test_lower_shared_total_ignores_legacy_phase_allocations(self):
        for option in ("--max-decisions", "--normal-max-decisions"):
            with self.subTest(option=option):
                plan, _ = self.plan(option, "12", "--prefix-max-decisions", "7",
                                    "--resume-max-decisions", "9")
                self.assertEqual(plan["trials"][0]["budgets"], {"task": 12, "prefix": None, "resume": None})
                self.assertEqual(plan["trials"][1]["budgets"], {"task": 12, "prefix": None, "resume": None})
                argv = plan["trials"][1]["stages"]["run"]["argv"]
                self.assertEqual(argv[argv.index("--max-decisions") + 1], "12")

    def test_ui_voyager_pair_records_provider_sources_and_shared_budget(self):
        plan, _ = self.plan("--agent", "ui_voyager", "--modes", "no_takeover", "takeover")
        self.assertEqual(plan["agent"], "ui_voyager")
        sources = {item["path"] for item in plan["sources"]}
        self.assertIn(str(ROOT / "resumebench/models/api_method_ui_voyager.py"), sources)
        for name in ("ui_voyager_qwen3vl_instruct.md", "ui_voyager_source.json", "UI_VOYAGER_LICENSE"):
            self.assertIn(str(ROOT / "resumebench/models/prompts" / name), sources)
        self.assertIn(str(ROOT / "resumebench/agents/ui_voyager.py"), sources)
        for trial in plan["trials"]:
            argv = trial["stages"]["run"]["argv"]
            self.assertEqual(argv[argv.index("--agent") + 1], "ui_voyager")
            self.assertEqual(trial["budgets"]["task"], 30)
        code, summary, _ = self.execute("--agent", "ui_voyager", "--modes", "no_takeover", "takeover")
        self.assertEqual(code, 0)
        for trial in summary["trials"]:
            self.assertEqual(trial["run"]["agent"], {"name": "ui_voyager", "model": "offline-test-model"})

    def test_requested_totals_above_old_ceilings_reach_both_mode_commands(self):
        for option in ("--max-decisions", "--normal-max-decisions"):
            with self.subTest(option=option):
                plan, _ = self.plan(option, "250", "--prefix-max-decisions", "201",
                                    "--resume-max-decisions", "201")
                for trial in plan["trials"]:
                    self.assertEqual(trial["budgets"], {"task": 250, "prefix": None, "resume": None})
                    argv = trial["stages"]["run"]["argv"]
                    self.assertEqual(argv[argv.index("--max-decisions") + 1], "250")
        self.assertFalse((self.directory / "batch").exists())

    def test_nonpositive_totals_are_rejected_before_planning_or_execution(self):
        for option in ("--max-decisions", "--normal-max-decisions", "--prefix-max-decisions", "--resume-max-decisions"):
            for value in ("0", "-1", "20.5"):
                with self.subTest(option=option, value=value), self.assertRaises(SystemExit):
                    batch.parser().parse_args(self.base + [option, value])
        self.assertFalse((self.directory / "batch").exists())

    def test_unknown_task_adapter_missing_cleanup_wrong_scenario_and_duplicate_recipe_refuse(self):
        recipe = yaml.safe_load(self.recipes.read_text())
        changes = [lambda c: c["recipes"][0].pop("cleanup_check"),
                   lambda c: c["recipes"][0].update(adapter="unknown"),
                   lambda c: c["recipes"][0].update(scenario_id="clock_2005_set_weekdays"),
                   lambda c: c["recipes"].append(deepcopy(c["recipes"][0])),
                   lambda c: c["recipes"][0].update(helper="../../arbitrary.py")]
        for index, change in enumerate(changes):
            config = deepcopy(recipe)
            change(config)
            path = self.directory / f"recipes-{index}.yaml"
            path.write_text(yaml.safe_dump(config))
            with self.subTest(index=index), self.assertRaises((batch.BatchError, ValueError)):
                self.plan("--recipes", str(path))
        with self.assertRaises(batch.BatchError):
            self.plan("--tasks", "2005")
        with self.assertRaises(batch.BatchError):
            self.plan("--modes", "takeover", "takeover")
        plan, _ = self.plan("--normal-max-decisions", "39")
        self.assertTrue(plan["trials"])
        for trial in plan["trials"]:
            self.assertEqual(trial["budgets"], {"task": 39, "prefix": None, "resume": None})

    def test_successful_fake_pair_has_independent_prepare_and_verified_cleanup(self):
        code, summary, executor = self.execute()
        self.assertEqual(code, 0)
        self.assertEqual(summary["status"], "COMPLETE")
        self.assertEqual([phase for _, phase in executor.calls], ["prepare", "run", "cleanup"] * 2)
        for trial in summary["trials"]:
            self.assertEqual(trial["status"], "COMPLETE")
            self.assertEqual(trial["stages"]["cleanup"]["verification"]["status"], "true")

    def test_deepseek_fake_pair_retains_actual_model_identity_and_replay_has_no_agent(self):
        code, summary, _ = self.execute("--agent", "deepseek", "--modes", "no_takeover", "takeover", "replay")
        self.assertEqual(code, 0)
        self.assertEqual(summary["agent"], "deepseek")
        for trial in summary["trials"][:2]:
            self.assertEqual(trial["run"]["agent"], {"name": "deepseek", "model": "offline-test-model"})
        self.assertIsNone(summary["trials"][2]["run"]["agent"])

    def test_actual_agent_provider_must_match_planned_provider(self):
        for index, (selected, recorded) in enumerate((("deepseek", {"name": "qwen"}),
                ("qwen", {"name": "deepseek"}), ("deepseek", None), ("deepseek", {}))):
            self.base[-1] = str(self.directory / f"provider-{index}")
            def mismatched(trial, phase, report, config, directory, recorded=recorded):
                if phase == "run":
                    config["metadata"]["agent"] = recorded
            with self.subTest(selected=selected, recorded=recorded):
                code, summary, executor = self.execute("--agent", selected, "--modes", "takeover", change=mismatched)
                self.assertEqual(code, 2)
                self.assertIn("Agent provider", summary["error"]["message"])
                self.assertEqual([phase for _, phase in executor.calls], ["prepare", "run"])

    def test_replay_cannot_claim_an_instantiated_agent(self):
        def unexpected_agent(trial, phase, report, config, directory):
            if phase == "run":
                config["metadata"]["agent"] = {"name": "deepseek", "model": "offline-test-model"}
        code, summary, executor = self.execute("--agent", "deepseek", "--modes", "replay", change=unexpected_agent)
        self.assertEqual(code, 2)
        self.assertIn("instantiated Agent", summary["error"]["message"])
        self.assertEqual([phase for _, phase in executor.calls], ["prepare", "run"])

    def test_reported_counts_must_follow_the_shared_total_and_phase_accounting(self):
        cases = [
            ("no_takeover", [], {"task": 31, "prefix": 0, "resume": 0}),
            ("takeover", [], {"task": 0, "prefix": 11, "resume": 20}),
            ("takeover", ["--max-decisions", "12"], {"task": 0, "prefix": 7, "resume": 6}),
            ("takeover", ["--max-decisions", "30"], {"task": 0, "prefix": 4, "resume": 27}),
            ("takeover", ["--max-decisions", "250"], {"task": 0, "prefix": 7, "resume": 244}),
            ("no_takeover", [], {"task": 1, "prefix": 1, "resume": 0}),
            ("takeover", [], {"task": 1, "prefix": 1, "resume": 1}),
            ("takeover", [], {"task": 0, "prefix": -1, "resume": 2}),
            ("takeover", [], {"task": 0, "prefix": True, "resume": 1}),
        ]
        for index, (mode, arguments, decisions) in enumerate(cases):
            self.base[-1] = str(self.directory / f"counts-{index}")
            def invalid(trial, phase, report, config, directory, decisions=decisions):
                if phase == "run":
                    report["counts"]["decisions"] = decisions
            with self.subTest(index=index):
                code, summary, executor = self.execute("--modes", mode, *arguments, change=invalid)
                self.assertEqual(code, 2)
                self.assertIn("decision", summary["error"]["message"])
                self.assertEqual([phase for _, phase in executor.calls], ["prepare", "run"])

    def test_done_at_twenty_is_allowed_and_exhaustion_at_twenty_is_preserved_failure(self):
        for mode in ("no_takeover", "takeover"):
            for done in (True, False):
                self.base[-1] = str(self.directory / f"boundary-{mode}-{done}")
                def boundary(trial, phase, report, config, directory, mode=mode, done=done):
                    if phase == "run":
                        report["counts"]["decisions"] = ({"task": 20, "prefix": 0, "resume": 0}
                            if mode == "no_takeover" else {"task": 0, "prefix": 7, "resume": 13})
                        report.update(agent_done=done, termination_reason="agent_done" if done else "budget_exhausted",
                                      task_success=done, recovery_success=done if mode == "takeover" else None)
                        return 0 if done else 1
                with self.subTest(mode=mode, done=done):
                    code, summary, executor = self.execute("--modes", mode, "--max-decisions", "20", change=boundary)
                    self.assertEqual(code, 0 if done else 1)
                    self.assertEqual(summary["status"], "COMPLETE")
                    self.assertEqual(summary["trials"][0]["run"]["passed"], done)
                    self.assertEqual([phase for _, phase in executor.calls], ["prepare", "run", "cleanup"])

    def test_declared_failure_is_scored_and_cleaned_without_retry(self):
        def failure(trial, phase, report, config, directory):
            if phase == "run":
                report.update(agent_done=False, termination_reason="agent_failed", task_success=False,
                              recovery_success=False if trial["mode"] == "takeover" else None)
                return 1
        code, summary, executor = self.execute("--agent", "ui_voyager", change=failure)
        self.assertEqual(code, 1)
        self.assertEqual(summary["status"], "COMPLETE")
        self.assertEqual([phase for _, phase in executor.calls], ["prepare", "run", "cleanup"] * 2)
        for trial in summary["trials"]:
            self.assertFalse(trial["run"]["passed"])
            self.assertEqual(trial["run"]["termination_reason"], "agent_failed")

    def test_missing_or_old_budget_policy_cannot_reuse_historical_forty_step_results(self):
        for index, location in enumerate(("report", "config")):
            self.base[-1] = str(self.directory / f"policy-{index}")
            def legacy(trial, phase, report, config, directory, location=location):
                if phase == "run":
                    (report if location == "report" else config).pop("budget_policy")
            with self.subTest(location=location):
                code, _, executor = self.execute("--modes", "takeover", change=legacy)
                self.assertEqual(code, 2)
                self.assertEqual([phase for _, phase in executor.calls], ["prepare", "run"])

    def test_benchmark_failure_is_not_retried_and_next_planned_trial_runs_after_cleanup(self):
        def failure(trial, phase, report, config, directory):
            if phase == "run" and trial["mode"] == "no_takeover":
                report["task_success"] = False
                report["task_check"]["status"] = "false"
                return 1
        code, summary, executor = self.execute(change=failure)
        self.assertEqual(code, 1)
        self.assertEqual(summary["status"], "COMPLETE")
        self.assertFalse(summary["trials"][0]["run"]["passed"])
        self.assertTrue(summary["trials"][1]["run"]["passed"])
        self.assertEqual([phase for _, phase in executor.calls].count("run"), 2)

    def test_not_triggered_is_preserved_and_never_written_as_valid(self):
        def not_triggered(trial, phase, report, config, directory):
            if phase == "run":
                report.update(takeover_status="NOT_TRIGGERED", recovery_success=None, resume_check=None)
                return 1
        code, summary, executor = self.execute("--modes", "takeover", change=not_triggered)
        self.assertEqual(code, 1)
        self.assertEqual(summary["trials"][0]["run"]["takeover_status"], "NOT_TRIGGERED")
        self.assertEqual([phase for _, phase in executor.calls], ["prepare", "run", "cleanup"])

    def test_replay_records_no_agent_scores_or_calls(self):
        code, summary, _ = self.execute("--modes", "replay")
        self.assertEqual(code, 0)
        self.assertIsNone(summary["trials"][0]["run"]["task_success"])
        self.assertEqual(summary["trials"][0]["run"]["scope"], "takeover_replay_only")

    def test_prepare_failure_stops_without_run_or_guessing_cleanup(self):
        def failed(trial, phase, report, config, directory):
            report["passed"] = False
            return 1
        code, summary, executor = self.execute(change=failed)
        self.assertEqual(code, 2)
        self.assertEqual([phase for _, phase in executor.calls], ["prepare"])
        self.assertEqual([t["status"] for t in summary["trials"]], ["FAILED", "NOT_RUN"])

    def test_cleanup_failure_preserves_collected_score_and_stops_remaining_trials(self):
        def failed(trial, phase, report, config, directory):
            if phase == "cleanup":
                report["passed"] = False
                return 1
        code, summary, executor = self.execute(change=failed)
        self.assertEqual(code, 2)
        self.assertTrue(summary["trials"][0]["run"]["passed"])
        self.assertEqual(summary["trials"][1]["status"], "NOT_RUN")
        self.assertEqual([phase for _, phase in executor.calls], ["prepare", "run", "cleanup"])

    def test_fake_successful_cleanup_must_still_prove_actual_two_record_inventory(self):
        def mismatch(trial, phase, report, config, directory):
            if phase == "cleanup":
                state = ui("baseline")
                batch.write_json(Path(report["captures"][-1]) / "state.json", state)
                report["final_inventory"] = clock.inspect_alarm_list(state)
        code, summary, _ = self.execute(change=mismatch)
        self.assertEqual(code, 2)
        self.assertIn("inventory", summary["error"]["message"])

    def test_bad_session_release_or_result_identity_or_verifier_error_stops_before_cleanup(self):
        mutations = [lambda r, c: r.update(session_cleanup={"status": "error"}),
                     lambda r, c: r.update(task_id=2005),
                     lambda r, c: r.update(evaluation_status="error"),
                     lambda r, c: c.update(task={"id": 2005}),
                     lambda r, c: r.update(run_dir="/tmp/not-this-run")]
        for index, mutation in enumerate(mutations):
            self.base[-1] = str(self.directory / f"batch-{index}")
            def change(trial, phase, report, config, directory, mutation=mutation):
                if phase == "run":
                    mutation(report, config)
            code, summary, executor = self.execute(change=change)
            self.assertEqual(code, 2)
            self.assertEqual([phase for _, phase in executor.calls], ["prepare", "run"])

    def test_missing_or_duplicate_result_and_stdout_mismatch_refuse_collection(self):
        for kind in ("missing", "duplicate", "wrong_receipt"):
            self.base[-1] = str(self.directory / kind)
            plan, contexts = self.plan()
            fake = RecordedFakeExecutor(plan, contexts)
            def damaged(stage, kind=kind):
                code = fake(stage)
                output = Path(stage["output"])
                path = next(output.glob("*/result.json"))
                if kind == "missing":
                    path.unlink()
                elif kind == "duplicate":
                    (output / "second").mkdir()
                    batch.write_json(output / "second/result.json", {})
                else:
                    (output.parent / "stdout.log").write_text('{"directory":"/tmp/stale"}\n')
                return code
            code, summary = batch.run_plan(plan, contexts, executor=damaged)
            self.assertEqual(code, 2)
            self.assertEqual(len(fake.calls), 1)

    def test_source_change_and_executor_timeout_stop_without_retry(self):
        plan, contexts = self.plan()
        extra = self.directory / "frozen.txt"
        extra.write_text("before")
        plan["sources"].append({"path": str(extra), "sha256": batch.hashlib.sha256(extra.read_bytes()).hexdigest()})
        extra.write_text("after")
        fake = RecordedFakeExecutor(plan, contexts)
        code, _ = batch.run_plan(plan, contexts, executor=fake)
        self.assertEqual(code, 2)
        self.assertEqual(fake.calls, [])
        self.base[-1] = str(self.directory / "timeout")
        plan, contexts = self.plan()
        calls = []
        def timeout(stage):
            calls.append(stage)
            raise batch.subprocess.TimeoutExpired(stage["argv"], 1)
        code, summary = batch.run_plan(plan, contexts, executor=timeout)
        self.assertEqual(code, 2)
        self.assertEqual(len(calls), 1)
        self.assertEqual(summary["trials"][1]["status"], "NOT_RUN")

    def test_existing_batch_directory_is_not_reused_or_overwritten(self):
        plan, contexts = self.plan()
        Path(plan["directory"]).mkdir()
        with self.assertRaises(FileExistsError):
            batch.run_plan(plan, contexts, executor=RecordedFakeExecutor(plan, contexts))


if __name__ == "__main__":
    unittest.main()

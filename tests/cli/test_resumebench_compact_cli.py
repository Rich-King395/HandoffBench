"""Direct CLI compact retention with synthetic devices and no model/network calls."""
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

from resumebench import cli
from resumebench.batch import retention


class CompactCliTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.output = self.root / "experiment"
        self.tasks = [{"id": value, "description": "Synthetic task", "app": "org.example.app",
                       "rule_key": "goal", "environment": {"width": 100, "height": 200},
                       "preparation": {"initial_check": "initial", "instructions": "Prepared test fixture"}}
                      for value in (2001, 2002)]
        self.raw_paths = []
        self.closed = []

    def invoke(self, *extra, result_changes=None, runner_hook=None, close_error=False):
        parser = cli.build_parser()
        arguments = ["--mode", "no_takeover", "--device", "test-emulator", "--task-id-space", "legacy",
                     "--start-id", "2001", "--end-id", "2001", "--tasks-config", str(self.root / "tasks.json"),
                     "--output-dir", str(self.output), *extra]
        args = parser.parse_args(arguments)
        scenario = ({"id": args.scenario, "task_id": 2001} if args.mode == "takeover" else None)
        suite = {"tasks": self.tasks, "checks": types.SimpleNamespace(required_evidence=lambda names: set()),
                 "scenario": scenario, "flow": {}, "config_paths": []}
        agent = Mock()
        agent.descriptor = {"name": "qwen", "model": "synthetic-model"}

        def make_device(*arguments, **options):
            device = Mock()
            self.closed.append(device.close)
            if close_error:
                device.close.side_effect = RuntimeError("synthetic close failure")
            return device

        def run(**kwargs):
            directory = kwargs["run_dir"]
            directory.mkdir(parents=True)
            (directory / "private").mkdir()
            (directory / "private/screenshot.png").write_bytes(b"private temporary screenshot")
            (directory / "agent_trace.jsonl").write_text('{"raw_reply":"temporary model response"}\n')
            (directory / "events.jsonl").write_text('{"event":"invalid_decision"}\n')
            self.raw_paths.append(directory)
            if runner_hook:
                runner_hook(kwargs)
            success = not kwargs["preflight_only"] and not kwargs["takeover_only"]
            mode = kwargs["mode"]
            takeover = "VALID" if mode == "takeover" else "NOT_APPLICABLE"
            result = {"run_dir": str(directory), "task_id": kwargs["task"]["id"], "mode": mode,
                      "termination_reason": ("preflight_only" if kwargs["preflight_only"] else
                          "takeover_replay_only" if kwargs["takeover_only"] else "agent_done"),
                      "task_success": success if success else None, "agent_done": success,
                      "task_check": {"status": "true"}, "resume_check": {"status": "true"} if mode == "takeover" else None,
                      "evaluation_status": "ok", "takeover_status": takeover,
                      "phase": "resume" if mode == "takeover" else "task",
                      "budgets": {"task": kwargs["max_decisions"], "prefix": kwargs["prefix_max_decisions"],
                                  "resume": kwargs["resume_max_decisions"]},
                      "recovery_success": success if mode == "takeover" and success else None,
                      "counts": {"decisions": ({"task": 0, "prefix": 1, "resume": 1} if mode == "takeover"
                                               else {"task": 2, "prefix": 0, "resume": 0}),
                                 "agent_gui_actions": 1, "takeover_actions": 0},
                      "seconds": 1.25, "started_at": "2026-09-25T01:00:00+00:00",
                      "finished_at": "2026-09-25T01:00:01.250000+00:00",
                      "timings": {"agent_seconds": 1.0, "takeover_seconds": 0.0, "run_seconds": 1.25}}
            if result_changes:
                result.update(deepcopy(result_changes))
            (directory / "result.json").write_text(json.dumps(result))
            return result

        runner = Mock(side_effect=run)
        modules = {}
        for module_name, symbol, value in (
            ("resumebench.devices.android", "AndroidDevice", make_device),
            ("resumebench.devices.appium", "AppiumDevice", make_device),
            ("resumebench.agents.qwen", "QwenAgent", Mock(return_value=agent)),
            ("resumebench.core.runner", "run_task", runner),
        ):
            module = types.ModuleType(module_name)
            setattr(module, symbol, value)
            modules[module_name] = module
        with ExitStack() as stack:
            stack.enter_context(patch.dict(sys.modules, modules))
            stack.enter_context(patch.object(cli, "ROOT", self.root))
            stack.enter_context(patch.object(cli, "load_suite", return_value=suite))
            stack.enter_context(patch.object(cli, "provenance", return_value=[]))
            stack.enter_context(patch.object(cli, "connected_device", side_effect=AssertionError("No device discovery")))
            stack.enter_context(patch("subprocess.run", side_effect=AssertionError("No subprocesses")))
            stack.enter_context(patch("socket.create_connection", side_effect=AssertionError("No network")))
            stack.enter_context(redirect_stdout(io.StringIO()))
            stack.enter_context(redirect_stderr(io.StringIO()))
            code = cli.main(args, parser)
        return code, runner, agent

    def document(self, name):
        return json.loads((self.output / name).read_text())

    def test_default_is_five_flat_files_with_scores_and_costs(self):
        code, runner, _ = self.invoke()
        self.assertEqual(code, 0)
        self.assertEqual({path.name for path in self.output.iterdir()}, set(retention.FILES))
        self.assertTrue(all(path.is_file() for path in self.output.iterdir()))
        self.assertEqual(runner.call_count, 1)
        self.assertTrue(all(not path.exists() for path in self.raw_paths))
        self.assertEqual(list((self.root / ".runtime/result-work").iterdir()), [])
        summary = self.document("summary.json")
        run = summary["trials"][0]["run"]
        self.assertEqual(run["task_success"], True)
        self.assertEqual(run["budgets"], {"task": 30, "prefix": None, "resume": None})
        self.assertEqual(run["score_basis"], "terminal_evaluation")
        self.assertEqual(run["scoring_policy_version"], 2)
        self.assertEqual(run["seconds"], 1.25)
        self.assertEqual(run["counts"]["invalid_decisions"], 1)
        self.assertIn("total_seconds", summary["timings"])
        self.assertIn("total_seconds", summary["trials"][0]["timings"])
        self.assertEqual(self.document("metrics.json")["by_mode"]["no_takeover"]["task_success_rate"]["value"], 1.0)
        self.assertNotIn("run_dir", json.dumps(summary))
        self.assertNotIn("temporary model response", json.dumps(summary))
        self.closed[0].assert_called_once()

    def test_each_completed_trial_is_published_and_removed_before_next(self):
        def check_previous(_kwargs):
            if len(self.raw_paths) == 2:
                self.assertFalse(self.raw_paths[0].exists())
                self.assertEqual(self.document("summary.json")["trials"][0]["status"], "COMPLETE")
        code, runner, _ = self.invoke("--end-id", "2002", runner_hook=check_previous)
        self.assertEqual(code, 0)
        self.assertEqual(runner.call_count, 2)
        self.assertEqual(len(self.document("summary.json")["trials"]), 2)

    def test_save_details_retains_legacy_run_directories(self):
        code, _, _ = self.invoke("--save-details")
        self.assertEqual(code, 0)
        self.assertFalse((self.output / "summary.json").exists())
        self.assertTrue((self.raw_paths[0] / "agent_trace.jsonl").is_file())
        self.assertEqual(self.raw_paths[0].parent, self.output)
        self.assertFalse((self.root / ".runtime/result-work").exists())

    def test_engineering_modes_keep_detailed_evidence_without_flag(self):
        for flags in (("--check-device",), ("--mode", "takeover", "--scenario", "test_scene", "--replay-takeover")):
            with self.subTest(flags=flags):
                code, _, agent = self.invoke(*flags)
                self.assertEqual(code, 0)
                self.assertTrue(self.raw_paths[-1].exists())
                self.assertFalse((self.output / "metrics.json").exists())
                agent.validate_configuration.assert_not_called()

    def test_offline_validation_does_not_create_output_or_work(self):
        code, runner, agent = self.invoke("--validate-only")
        self.assertEqual(code, 0)
        runner.assert_not_called()
        agent.validate_configuration.assert_not_called()
        self.assertFalse(self.output.exists())
        self.assertFalse((self.root / ".runtime").exists())

    def test_evaluation_errors_are_diagnostics_not_successes(self):
        code, _, _ = self.invoke(result_changes={"evaluation_status": "error", "task_success": None,
                                                "task_check": {"status": "error"}})
        self.assertEqual(code, 1)
        summary = self.document("summary.json")
        self.assertNotIn("run", summary["trials"][0])
        metrics = self.document("metrics.json")["by_mode"]["no_takeover"]
        self.assertEqual(metrics["counts"]["scorable"], 0)
        self.assertEqual(metrics["counts"]["evaluation_errors"], 1)

    def test_budget_failure_survives_terminal_checker_error(self):
        code, _, _ = self.invoke("--max-decisions", "20", result_changes={
            "termination_reason": "budget_exhausted", "agent_done": False, "task_success": False,
            "evaluation_status": "error",
            "task_check": {"status": "error", "reason": "Terminal checker unavailable"},
            "counts": {"decisions": {"task": 20, "prefix": 0, "resume": 0},
                       "agent_gui_actions": 19, "takeover_actions": 0}})
        self.assertEqual(code, 1)
        trial = self.document("summary.json")["trials"][0]
        self.assertEqual(trial["status"], "COMPLETE")
        self.assertNotIn("run_error", trial)
        self.assertEqual(trial["stages"]["run"]["status"], "VERIFIED")
        run = trial["run"]
        self.assertFalse(run["task_success"])
        self.assertFalse(run["agent_done"])
        self.assertEqual(run["score_basis"], "budget_exhausted")
        self.assertEqual(run["scoring_policy_version"], 2)
        self.assertEqual(run["evaluation_status"], "error")
        self.assertEqual(run["task_check"]["reason"], "Terminal checker unavailable")
        metrics = self.document("metrics.json")["by_mode"]["no_takeover"]
        self.assertEqual(metrics["counts"]["scorable"], 1)
        self.assertEqual(metrics["counts"]["task_failure"], 1)
        self.assertEqual(metrics["counts"]["evaluation_errors"], 1)
        self.assertEqual(metrics["task_success_rate"]["denominator"], 1)
        self.assertEqual(metrics["task_success_rate"]["value"], 0.0)
        self.assertEqual({path.name for path in self.output.iterdir()}, set(retention.FILES))
        self.assertTrue(all(path.is_file() for path in self.output.iterdir()))
        self.assertTrue(all(not path.exists() for path in self.raw_paths))
        self.assertEqual(list((self.root / ".runtime/result-work").iterdir()), [])
        text = "\n".join(path.read_text() for path in self.output.iterdir())
        self.assertNotIn("private/screenshot", text)
        self.assertNotIn("temporary model response", text)
        self.assertNotIn("run_dir", text)

    def test_budget_failure_preserves_terminal_capture_error(self):
        error = {"type": "RuntimeError", "message": "Terminal screenshot capture unavailable"}
        code, _, _ = self.invoke("--max-decisions", "20", result_changes={
            "termination_reason": "budget_exhausted", "agent_done": False, "task_success": False,
            "evaluation_status": "error", "task_check": {"status": "error", "reason": "Not evaluated"},
            "error": error, "counts": {"decisions": {"task": 20, "prefix": 0, "resume": 0},
                                         "agent_gui_actions": 20, "takeover_actions": 0}})
        self.assertEqual(code, 1)
        run = self.document("summary.json")["trials"][0]["run"]
        self.assertEqual(run["error"], error)
        self.assertEqual(run["score_basis"], "budget_exhausted")
        metrics = self.document("metrics.json")["by_mode"]["no_takeover"]
        self.assertEqual(metrics["counts"]["task_failure"], 1)
        self.assertEqual(metrics["counts"]["evaluation_errors"], 1)

    def test_declared_failure_survives_terminal_error_before_budget(self):
        code, _, _ = self.invoke(result_changes={
            "termination_reason": "agent_failed", "agent_done": False, "task_success": False,
            "evaluation_status": "error", "task_check": {"status": "error", "reason": "Checker failed"}})
        self.assertEqual(code, 1)
        run = self.document("summary.json")["trials"][0]["run"]
        self.assertEqual(run["score_basis"], "agent_declared_failure")
        metrics = self.document("metrics.json")["by_mode"]["no_takeover"]
        self.assertEqual(metrics["counts"]["task_failure"], 1)
        self.assertEqual(metrics["counts"]["agent_declared_failure"], 1)
        self.assertEqual(metrics["counts"]["evaluation_errors"], 1)

    def test_takeover_budget_failure_with_resume_error_counts_as_failed_recovery(self):
        code, _, _ = self.invoke("--mode", "takeover", "--scenario", "test_scene",
                                "--max-decisions", "20", result_changes={
            "termination_reason": "budget_exhausted", "agent_done": False, "task_success": False,
            "recovery_success": False, "evaluation_status": "error", "task_check": {"status": "true"},
            "resume_check": {"status": "error", "reason": "Resume checker failed"},
            "counts": {"decisions": {"task": 0, "prefix": 8, "resume": 12},
                       "agent_gui_actions": 18, "takeover_actions": 1}})
        self.assertEqual(code, 1)
        run = self.document("summary.json")["trials"][0]["run"]
        self.assertFalse(run["recovery_success"])
        self.assertEqual(run["score_basis"], "budget_exhausted")
        self.assertEqual(run["resume_check"]["reason"], "Resume checker failed")
        metrics = self.document("metrics.json")["by_mode"]["takeover"]
        self.assertEqual(metrics["counts"]["task_failure"], 1)
        self.assertEqual(metrics["counts"]["recovery_scorable"], 1)
        self.assertEqual(metrics["counts"]["evaluation_errors"], 1)
        self.assertEqual(metrics["conditional_recovery_success_rate"]["denominator"], 1)
        self.assertEqual(metrics["conditional_recovery_success_rate"]["value"], 0.0)

    def test_total_budget_exhausted_before_takeover_has_no_recovery_denominator(self):
        code, _, _ = self.invoke("--mode", "takeover", "--scenario", "test_scene",
                                "--max-decisions", "3", result_changes={
            "termination_reason": "budget_exhausted", "agent_done": False, "task_success": False,
            "phase": "prefix", "takeover_status": "NOT_TRIGGERED", "recovery_success": None,
            "evaluation_status": "error", "task_check": {"status": "error", "reason": "Goal check unavailable"},
            "resume_check": None, "counts": {"decisions": {"task": 0, "prefix": 3, "resume": 0},
                                               "agent_gui_actions": 3, "takeover_actions": 0}})
        self.assertEqual(code, 1)
        run = self.document("summary.json")["trials"][0]["run"]
        self.assertEqual(run["score_basis"], "budget_exhausted")
        self.assertIsNone(run["recovery_success"])
        metrics = self.document("metrics.json")["by_mode"]["takeover"]
        self.assertEqual(metrics["counts"]["task_failure"], 1)
        self.assertEqual(metrics["counts"]["not_triggered"], 1)
        self.assertEqual(metrics["counts"]["evaluation_errors"], 1)
        self.assertEqual(metrics["conditional_recovery_success_rate"]["denominator"], 0)

    def test_last_decision_api_error_is_not_a_verified_failure(self):
        error = {"type": "TimeoutError", "message": "Agent API timed out on decision 20"}
        code, _, _ = self.invoke(result_changes={
            "termination_reason": "agent_error", "agent_done": False, "task_success": False,
            "evaluation_status": "not_evaluated", "task_check": {"status": "error", "reason": "Not evaluated"},
            "error": error, "counts": {"decisions": {"task": 20, "prefix": 0, "resume": 0},
                                         "agent_gui_actions": 19, "takeover_actions": 0}})
        self.assertEqual(code, 1)
        trial = self.document("summary.json")["trials"][0]
        self.assertNotIn("run", trial)
        self.assertEqual(trial["run_error"]["error"], error)
        self.assertNotIn("score_basis", trial["run_error"])
        metrics = self.document("metrics.json")["by_mode"]["no_takeover"]
        self.assertEqual(metrics["counts"]["scorable"], 0)
        self.assertEqual(metrics["counts"]["task_failure"], 0)
        self.assertEqual(metrics["counts"]["model_errors"], 1)
        self.assertEqual(metrics["task_success_rate"]["denominator"], 0)

    def test_budget_exhaustion_requires_matching_consumed_budget(self):
        code, _, _ = self.invoke(result_changes={
            "termination_reason": "budget_exhausted", "agent_done": False, "task_success": False,
            "task_check": {"status": "false"}})
        self.assertEqual(code, 1)
        trial = self.document("summary.json")["trials"][0]
        self.assertNotIn("run", trial)
        self.assertEqual(trial["stages"]["run"]["status"], "FAILED")
        self.assertEqual(self.document("metrics.json")["by_mode"]["no_takeover"]["counts"]["scorable"], 0)

    def test_takeover_retains_registered_type_and_verified_recovery(self):
        (self.root / "recipes.yaml").write_text(
            "version: 2\nrecipes:\n- task_id: 2001\n  scenarios:\n"
            "  - id: test_scene\n    takeover_type: [5_additional_user_edit]\n")
        code, _, _ = self.invoke("--mode", "takeover", "--scenario", "test_scene")
        self.assertEqual(code, 0)
        plan = self.document("plan.json")
        self.assertEqual(plan["trials"][0]["takeover_type"], ["5_additional_user_edit"])
        self.assertTrue(self.document("summary.json")["trials"][0]["run"]["recovery_success"])
        self.assertEqual(self.document("metrics.json")["by_mode"]["takeover"]["conditional_recovery_success_rate"]["value"], 1.0)

    def test_inconsistent_terminal_evidence_is_never_a_verified_score(self):
        code, _, _ = self.invoke(result_changes={"task_check": {"status": "false"}})
        self.assertEqual(code, 1)
        self.assertNotIn("run", self.document("summary.json")["trials"][0])
        self.assertEqual(self.document("metrics.json")["by_mode"]["no_takeover"]["counts"]["scorable"], 0)

    def test_success_survives_session_cleanup_failure(self):
        code, _, _ = self.invoke(close_error=True)
        self.assertEqual(code, 1)
        trial = self.document("summary.json")["trials"][0]
        self.assertEqual(trial["status"], "FAILED")
        self.assertTrue(trial["run"]["task_success"])
        self.assertEqual(self.document("metrics.json")["by_mode"]["no_takeover"]["counts"]["task_success"], 1)

    def test_publish_failure_preserves_raw_evidence(self):
        original = retention.publish_compact
        calls = []
        def publish(*arguments):
            calls.append(1)
            if len(calls) == 3:
                raise OSError("synthetic full disk")
            return original(*arguments)
        with patch.object(retention, "publish_compact", side_effect=publish), self.assertRaises(SystemExit):
            self.invoke()
        self.assertTrue((self.raw_paths[0] / "result.json").exists())
        self.assertTrue((self.raw_paths[0] / "private/screenshot.png").exists())

    def test_interruption_preserves_unknown_trial_and_marks_unrun_tasks(self):
        def interrupt(_kwargs):
            raise KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            self.invoke("--end-id", "2002", runner_hook=interrupt)
        summary = self.document("summary.json")
        self.assertEqual(summary["status"], "INTERRUPTED")
        self.assertEqual([row["status"] for row in summary["trials"]], ["FAILED", "NOT_RUN"])
        self.assertTrue(self.raw_paths[0].exists())
        self.assertEqual(self.document("metrics.json")["by_mode"]["no_takeover"]["counts"]["scorable"], 0)

    def test_engineering_orchestrators_explicitly_keep_their_evidence(self):
        from scripts import run_resumebench_acceptance as acceptance
        from scripts import qualify_resumebench_environment as qualification
        from scripts import run_resumebench_batch as batch

        for wrapper, output_flag in ((acceptance, "--output"), (qualification, "--output-dir")):
            with self.subTest(wrapper=wrapper.__name__):
                args = wrapper.parser().parse_args([
                    "--tasks", "2001", "--task-id-space", "legacy", "--device", "test-emulator",
                    "--baseline", str(self.root / "baseline.json"), output_flag, str(self.output)])
                with patch.object(batch, "build_plan", side_effect=RuntimeError("captured")) as build:
                    with self.assertRaisesRegex(RuntimeError, "captured"):
                        wrapper.build_plan(args)
                self.assertTrue(build.call_args.args[0].save_details)
                self.assertFalse(self.output.exists())

    def test_existing_results_are_not_overwritten(self):
        self.output.mkdir()
        historical = self.output / "report.md"
        historical.write_text("older experiment")
        with self.assertRaises(SystemExit):
            self.invoke()
        self.assertEqual(historical.read_text(), "older experiment")
        self.assertEqual(self.raw_paths, [])


if __name__ == "__main__":
    unittest.main()

"""Metric denominator, partial lifecycle and engineering-isolation regressions."""
from copy import deepcopy
import csv
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from resumebench.batch.reporting import summarize, write_reports


class ReportingTests(unittest.TestCase):
    def test_parameter_copies_do_not_dominate_template_average(self):
        for task in range(100, 109):
            trial, _ = self.add(task=task, success=True)
            trial["instance"] = {"template_id": "copied_template"}
        trial, _ = self.add(task=200, success=False)
        trial["instance"] = {"template_id": "other_template"}
        metrics = self.metrics()
        self.assertEqual(metrics["by_mode"]["no_takeover"]["task_success_rate"]["value"], .9)
        macro = metrics["template_equal_weight"]["no_takeover"]
        self.assertEqual(macro["value"], .5)
        self.assertEqual(macro["scorable_templates"], 2)
        self.assertEqual(macro["scorable_instances"], 10)

    def test_template_missing_instances_remain_visible_not_imputed(self):
        trial, _ = self.add(task=100, success=True)
        trial["instance"] = {"template_id": "same_template"}
        trial, _ = self.add(task=101, run=False, status="NOT_RUN")
        trial["instance"] = {"template_id": "same_template"}
        trial, _ = self.add(task=200, run=False, status="NOT_RUN")
        trial["instance"] = {"template_id": "unobserved"}
        macro = self.metrics()["template_equal_weight"]["no_takeover"]
        self.assertEqual(macro["value"], 1)
        self.assertEqual(macro["missing_instances"], [101, 200])
        self.assertEqual(macro["missing_templates"], ["unobserved"])

    def test_macro_hierarchy_does_not_weight_by_repetitions_scenarios_or_copies(self):
        # A/100: normal 1, takeover mean(scene a=1, scene b=0)=.5.
        # A/101: normal 0, takeover 1. Template A gives .5 / .75.
        # Template B has one instance scoring 0 in both modes.
        for mode, task, scene, outcomes in (
                ("no_takeover", 100, None, [True, True, True]),
                ("no_takeover", 101, None, [False]),
                ("no_takeover", 200, None, [False]),
                ("takeover", 100, "a", [True, True, True]),
                ("takeover", 100, "b", [False]),
                ("takeover", 101, "c", [True]),
                ("takeover", 200, "d", [False])):
            for repetition, success in enumerate(outcomes, 1):
                trial, _ = self.add(mode, task=task, scenario=scene, repetition=repetition, success=success)
                trial["instance"] = {"template_id": "A" if task < 200 else "B"}
        macro = self.metrics()["template_equal_weight"]
        self.assertEqual(macro["no_takeover"]["value"], .25)
        self.assertEqual(macro["takeover"]["value"], .375)
        self.assertEqual(macro["takeover"]["template_rates"], {"A": .75, "B": 0})
        self.assertEqual(macro["takeover"]["instance_rates"], {"100": .5, "101": 1, "200": 0})
        self.assertEqual(macro["no_takeover"]["planned_instance_scenarios"], 3)
        self.assertEqual(macro["takeover"]["planned_instance_scenarios"], 4)

    def test_macro_partial_scene_and_repetitions_expose_missing_denominators(self):
        for scene, repetition, run in (("observed", 1, True), ("observed", 2, False), ("missing", 1, False)):
            trial, _ = self.add("takeover", task=100, scenario=scene, repetition=repetition,
                                run=run, status="COMPLETE" if run else "NOT_RUN")
            trial["instance"] = {"template_id": "A"}
        macro = self.metrics()["template_equal_weight"]["takeover"]
        self.assertEqual(macro["value"], 1)
        self.assertEqual(macro["planned_instance_scenarios"], 2)
        self.assertEqual(macro["scorable_instance_scenarios"], 1)
        scenes = {row["scenario_id"]: row for row in macro["scenario_rates"]}
        self.assertEqual(scenes["observed"]["planned_trials"], 2)
        self.assertEqual(scenes["observed"]["task_success_rate"]["denominator"], 1)
        self.assertIsNone(scenes["missing"]["task_success_rate"]["value"])
        self.assertEqual(scenes["missing"]["scorable_trials"], 0)

    def test_macro_excludes_errors_references_replay_and_diagnostics(self):
        self.add(task=100, success=False)
        self.add(task=101, scope="reference_validation_not_model_evaluation")
        self.add("replay", task=102, scope="takeover_replay_only")
        self.add(task=103, success=True, evaluation_status="error")
        _, item = self.add(task=104, run=False, status="FAILED")
        item.update(diagnostic_verified=True, run_error={"scope": "agent_evaluation",
            "termination_reason": "agent_error", "task_success": True, "evaluation_status": "ok"})
        macro = self.metrics()["template_equal_weight"]
        self.assertEqual(macro["no_takeover"]["planned_templates"], 3)
        self.assertEqual(macro["no_takeover"]["scorable_templates"], 1)
        self.assertEqual(macro["no_takeover"]["value"], 0)
        self.assertEqual(macro["no_takeover"]["missing_instances"], [103, 104])
        self.assertIsNone(macro["takeover"]["value"])

    def test_legacy_template_identity_uses_frozen_plan_only_and_does_not_relabel(self):
        self.add(task=2008, success=True)
        trial, _ = self.add(task=2034, success=False)
        trial["instance"] = {"template_id": "historical_clock_template", "parameters_sha256": "a" * 64}
        before = deepcopy((self.plan, self.summary))
        with patch("resumebench.core.instances.load_instances", side_effect=AssertionError("historical report read live metadata")):
            value = self.metrics()
        self.assertEqual(value["template_equal_weight"]["no_takeover"]["template_rates"],
                         {"task_2008.v1": 1, "historical_clock_template": 0})
        self.assertEqual(before, (self.plan, self.summary))

    def setUp(self):
        self.plan = {"batch_id": "offline-report-test", "agent": "qwen", "trials": []}
        self.summary = {"status": "COMPLETE", "trials": []}

    def add(self, mode="no_takeover", *, success=True, takeover="VALID", recovery=None,
            task=2008, repetition=1, scenario="clock_delete", status="COMPLETE", reason="agent_done",
            scope="agent_evaluation", run=True, **overrides):
        trial = {"id": str(len(self.plan["trials"])), "task_id": task, "mode": mode,
                 "app": "clock", "agent": "qwen", "repetition": repetition,
                 "scenario_id": scenario if mode != "no_takeover" else None,
                 "takeover_type": ["4_completion"] if mode == "takeover" else None}
        item = {"id": trial["id"], "status": status, "phase": "cleanup", "stages": {}}
        if run:
            item["run"] = {"scope": scope, "agent": {"name": "qwen", "model": "fixture-model"},
                           "task_success": success, "recovery_success": recovery,
                           "takeover_status": takeover if mode != "no_takeover" else "NOT_APPLICABLE",
                           "termination_reason": reason, "evaluation_status": "ok",
                           "counts": {"decisions": {"task": 3 if mode == "no_takeover" else 0,
                                                    "prefix": 2 if mode == "takeover" else 0,
                                                    "resume": 1 if mode == "takeover" else 0},
                                      "agent_gui_actions": 2, "takeover_actions": 4},
                           "seconds": 5.0}
            item["run"].update(overrides)
        self.plan["trials"].append(trial)
        self.summary["trials"].append(item)
        return trial, item

    def metrics(self):
        return summarize(self.plan, self.summary)

    def test_empty_denominators_are_null_and_no_input_mutation(self):
        before = deepcopy((self.plan, self.summary))
        value = self.metrics()["by_mode"]["no_takeover"]
        self.assertEqual(value["task_success_rate"], {"numerator": 0, "denominator": 0, "value": None, "unit": "fraction"})
        self.assertEqual(value["means"]["decisions_total"]["sample_count"], 0)
        self.assertEqual(before, (self.plan, self.summary))

    def test_task_success_and_recovery_have_different_populations(self):
        self.add(mode="takeover", success=True, recovery=True)
        self.add(mode="takeover", success=False, recovery=False, reason="budget_exhausted")
        self.add(mode="takeover", success=True, takeover="NOT_TRIGGERED", recovery=None)
        _, invalid = self.add(mode="takeover", run=False, status="FAILED")
        invalid.update(phase="run", diagnostic_verified=True,
                       run_error={"scope": "agent_evaluation", "termination_reason": "takeover_invalid",
                                  "takeover_status": "TAKEOVER_INVALID", "task_success": True})
        self.add(mode="takeover", run=False, status="NOT_RUN")
        value = self.metrics()["by_mode"]["takeover"]
        self.assertEqual(value["task_success_rate"]["value"], 2 / 3)
        self.assertEqual(value["trigger_coverage"]["value"], 3 / 4)
        self.assertEqual(value["takeover_validity_rate"]["value"], 2 / 3)
        self.assertEqual(value["conditional_recovery_success_rate"]["value"], 1 / 2)
        self.assertEqual(value["recovery_success_over_scorable"]["value"], 1 / 3)
        self.assertEqual(value["recovery_success_over_planned"]["value"], 1 / 5)
        self.assertEqual(value["counts"]["not_run"], 1)
        self.assertEqual(value["counts"]["takeover_invalid"], 1)

    def test_cleanup_failure_keeps_previously_verified_score(self):
        _, item = self.add(status="FAILED", success=True)
        item["stages"] = {"cleanup": {"status": "FAILED"}}
        self.summary["status"] = "STOPPED"
        self.add(run=False, status="NOT_RUN")
        value = self.metrics()["by_mode"]["no_takeover"]
        self.assertEqual(value["task_success_rate"]["value"], 1)
        self.assertEqual(value["task_success_over_planned"]["value"], .5)
        self.assertEqual(value["counts"]["cleanup_errors"], 1)
        self.assertEqual(value["counts"]["incomplete_lifecycle"], 1)

    def test_api_error_after_valid_takeover_is_valid_but_unscorable(self):
        _, item = self.add(mode="takeover", run=False, status="FAILED")
        item.update(phase="run", diagnostic_verified=True,
                    run_error={"scope": "agent_evaluation", "termination_reason": "agent_error",
                               "takeover_status": "VALID", "task_success": True, "recovery_success": True,
                               "evaluation_status": "ok", "error": {"type": "APIError"},
                               "counts": {"decisions": {"task": 0, "prefix": 1, "resume": 2}}})
        value = self.metrics()["by_mode"]["takeover"]
        self.assertEqual(value["takeover_validity_rate"]["value"], 1)
        self.assertEqual(value["counts"]["model_errors"], 1)
        self.assertEqual(value["counts"]["infrastructure_errors"], 0)
        self.assertIsNone(value["task_success_rate"]["value"])
        self.assertIsNone(value["conditional_recovery_success_rate"]["value"])
        self.assertEqual(value["means"]["decisions_total"]["value"], 3)

    def test_unverified_diagnostic_cannot_inject_scores_status_or_costs(self):
        _, item = self.add(mode="takeover", run=False, status="FAILED")
        item.update(phase="run", run_error={"scope": "agent_evaluation", "task_success": True,
                                           "takeover_status": "VALID", "seconds": 9})
        value = self.metrics()["by_mode"]["takeover"]
        self.assertEqual(value["counts"]["takeover_valid"], 0)
        self.assertEqual(value["means"]["run_seconds"]["sample_count"], 0)
        self.assertEqual(value["counts"]["infrastructure_errors"], 1)

    def test_replay_and_reference_never_enter_model_counts(self):
        self.add()
        self.add(mode="replay", scope="takeover_replay_only")
        self.add(scope="reference_validation_not_model_evaluation")
        _, item = self.add()
        item["run"]["agent"] = {"name": "deterministic_reference", "model_calls": 0}
        value = self.metrics()
        self.assertEqual(value["lifecycle"]["model_planned"], 1)
        self.assertEqual(value["lifecycle"]["excluded"], {"replay": 1, "reference": 2})
        self.assertEqual(value["engineering"]["replay_valid"], 1)
        self.assertEqual(value["by_mode"]["no_takeover"]["counts"]["scorable"], 1)

    def test_explicit_invalid_decisions_and_budget_failure_are_counted(self):
        _, item = self.add(success=False, reason="budget_exhausted")
        item["run"]["counts"].update(invalid_decisions=7)
        item["run"]["counts"]["decisions"]["task"] = 20
        value = self.metrics()["by_mode"]["no_takeover"]
        self.assertEqual(value["task_success_rate"]["value"], 0)
        self.assertEqual(value["counts"]["budget_exhausted"], 1)
        self.assertEqual(value["counts"]["invalid_action_trials"], 1)
        self.assertEqual(value["means"]["invalid_decisions"]["value"], 7)

    def test_terminal_evaluation_error_with_forced_failure_is_unscorable(self):
        self.add(success=False, reason="budget_exhausted", evaluation_status="error")
        value = self.metrics()["by_mode"]["no_takeover"]
        self.assertEqual(value["counts"]["evaluation_errors"], 1)
        self.assertEqual(value["counts"]["scorable"], 0)

    def test_mean_sample_counts_do_not_turn_missing_values_into_zero(self):
        self.add()
        self.add(seconds=None, counts={"decisions": {"task": 9, "prefix": 0, "resume": 0}})
        self.add(seconds=float("nan"), counts={})
        self.add(run=False, status="NOT_RUN")
        value = self.metrics()["by_mode"]["no_takeover"]["means"]
        self.assertEqual(value["decisions_total"]["value"], 6)
        self.assertEqual(value["decisions_total"]["sample_count"], 2)
        self.assertEqual(value["run_seconds"]["sample_count"], 1)
        self.assertEqual(value["agent_gui_actions"]["sample_count"], 1)
        self.assertEqual(value["decisions_prefix"]["sample_count"], 0)

    def test_preflight_initialized_not_triggered_is_not_agent_trigger_failure(self):
        _, item = self.add(mode="takeover", run=False, status="FAILED")
        item.update(phase="run", diagnostic_verified=True,
                    run_error={"termination_reason": "preflight_error", "takeover_status": "NOT_TRIGGERED"})
        value = self.metrics()["by_mode"]["takeover"]
        self.assertEqual(value["counts"]["not_triggered"], 0)
        self.assertEqual(value["counts"]["infrastructure_errors"], 1)
        self.assertEqual(value["trigger_coverage_over_planned"]["value"], 0)

    def test_not_run_is_inferred_from_plan_even_before_summary_initialization(self):
        self.add(run=False)
        self.summary["trials"] = []
        value = self.metrics()["by_mode"]["no_takeover"]
        self.assertEqual(value["counts"]["not_run"], 1)
        self.assertIsNone(value["task_success_rate"]["value"])

    def test_pairing_is_per_scenario_without_reweighting_normal_population(self):
        self.add(success=False)
        self.add(mode="takeover", recovery=True, scenario="first")
        trial, _ = self.add(mode="takeover", recovery=True, scenario="second")
        trial["takeover_type"] = ["2_context_switch", "6_progress_rollback"]
        value = self.metrics()
        self.assertEqual(value["by_mode"]["no_takeover"]["counts"]["planned"], 1)
        self.assertEqual(value["paired"]["by_scenario"]["first"]["failure_to_success"], 1)
        self.assertEqual(value["paired"]["by_scenario"]["second"]["failure_to_success"], 1)
        self.assertEqual(value["groups"]["takeover_type"]["6_progress_rollback"]["takeover"]["counts"]["planned"], 1)
        self.assertNotIn("pooled", value["paired"])

    def test_pairing_rejects_different_model_and_repetition(self):
        self.add()
        _, item = self.add(mode="takeover", recovery=True)
        item["run"]["agent"]["model"] = "different-model"
        self.add(mode="takeover", recovery=True, repetition=2)
        self.assertEqual(self.metrics()["paired"]["by_scenario"], {})

    def test_ambiguous_duplicate_pairs_are_excluded(self):
        self.add()
        self.add()
        self.add(mode="takeover", recovery=True)
        self.assertEqual(self.metrics()["paired"]["ambiguous_pair_keys_excluded"], 1)
        self.assertEqual(self.metrics()["paired"]["by_scenario"], {})

    def test_unknown_or_duplicate_ids_fail_loudly(self):
        self.add()
        self.summary["trials"][0]["id"] = "not-in-plan"
        with self.assertRaisesRegex(ValueError, "belong"):
            self.metrics()
        self.summary["trials"] = [{"id": "0"}, {"id": "0"}]
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            self.metrics()

    def test_write_all_reports_without_scanning_result_paths(self):
        self.add()
        _, item = self.add(mode="takeover", recovery=True)
        item["run"]["result"] = "/not-readable/run/result.json"
        with tempfile.TemporaryDirectory() as directory, \
                patch.object(Path, "read_text", side_effect=AssertionError("Reporting must not read files")), \
                patch.object(Path, "glob", side_effect=AssertionError("Reporting must not scan files")):
            result = write_reports(directory, self.plan, self.summary)
            result_again = write_reports(directory, self.plan, self.summary)
            self.assertEqual(result, result_again)
            with open(Path(directory) / "metrics.json") as stream:
                self.assertEqual(json.load(stream), result)
            with open(Path(directory) / "trials.csv", newline="") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[1]["result"], "/not-readable/run/result.json")
            with open(Path(directory) / "report.md") as stream:
                self.assertIn("100.0% (1/1)", stream.read())
            self.assertFalse((Path(directory) / "summary.json").exists())
            self.assertFalse((Path(directory) / "metrics.json.tmp").exists())

    def test_environment_reset_and_initial_state_have_independent_denominators(self):
        trial, item = self.add()
        trial["environment"] = {"baseline_id": "pilot"}
        item["environment"] = {"baseline_id": "pilot", "generation": "one", "prepare_attempted": True,
                               "initial_state_verified": True, "resets": [
                                   {"attempted": True, "status": "VERIFIED", "receipt": {"passed": True}, "seconds": 2},
                                   {"attempted": True, "status": "FAILED", "receipt": {"passed": False}, "seconds": 3}]}
        trial, item = self.add(run=False, status="NOT_RUN")
        trial["environment"] = {"baseline_id": "pilot"}
        value = self.metrics()
        self.assertEqual(value["environment_reset"]["reset_success_rate"]["value"], .5)
        self.assertEqual(value["environment_reset"]["initial_state_validity_rate"]["value"], 1)
        self.assertEqual(value["environment_reset"]["initial_state_coverage"]["value"], .5)
        self.assertEqual(value["environment_reset"]["trials_without_reset_attempt"], 1)
        self.assertEqual(value["environment_reset"]["reset_seconds"]["value"], 2.5)
        self.assertEqual(value["by_mode"]["no_takeover"]["task_success_rate"]["value"], 1)

    def test_replay_restoration_counts_only_as_environment_work(self):
        trial, item = self.add(mode="replay", scope="takeover_replay_only")
        trial["environment"] = {"baseline_id": "pilot"}
        item["environment"] = {"resets": [{"attempted": True, "status": "VERIFIED", "receipt": {"passed": True}}]}
        value = self.metrics()
        self.assertEqual(value["environment_reset"]["reset_attempts"], 1)
        self.assertIsNone(value["by_mode"]["takeover"]["task_success_rate"]["value"])
        self.assertIsNone(value["by_mode"]["takeover"]["conditional_recovery_success_rate"]["value"])

    def test_sealed_result_waiting_for_next_restore_is_complete_and_scorable(self):
        trial, item = self.add()
        trial["environment"] = {"baseline_id": "catalog", "reset_policy": "before_each_trial",
                                "verification_level": "light"}
        item["environment"] = {**trial["environment"], "result_saved": True, "restore_deferred": True,
                               "prepare_attempted": True, "initial_state_verified": True,
                               "resets": [{"attempted": True, "status": "VERIFIED", "receipt": {"passed": True}}]}
        self.summary["environment_state"] = {"status": "RESULT_SAVED", "needs_recovery": True,
                                             "result_saved": True, "verification_level": "light"}
        before = deepcopy((self.plan, self.summary))
        with tempfile.TemporaryDirectory() as directory:
            value = write_reports(directory, self.plan, self.summary)
            report = (Path(directory) / "report.md").read_text()
            self.assertIn("结果已保存，设备将在下次试验前恢复", report)
        self.assertEqual(value["environment_reset"]["reset_attempts"], 1)
        self.assertEqual(value["environment_reset"]["failed_resets"], 0)
        self.assertEqual(value["environment_reset"]["pending_resets"], 0)
        self.assertEqual(value["environment_reset"]["trials_with_deferred_post_restore"], 1)
        self.assertEqual(value["by_mode"]["no_takeover"]["counts"]["incomplete_lifecycle"], 0)
        self.assertEqual(value["by_mode"]["no_takeover"]["task_success_rate"]["value"], 1)
        self.assertEqual(before, (self.plan, self.summary))

    def test_legacy_report_does_not_infer_current_device_cleanliness(self):
        trial, item = self.add()
        trial["environment"] = {"baseline_id": "old"}
        item["environment"] = {"result_seal": {"path": "/historical/seal.json"},
                               "resets": [{"attempted": True, "status": "VERIFIED", "receipt": {"passed": True}},
                                          {"attempted": True, "status": "VERIFIED", "receipt": {"passed": True}}]}
        value = self.metrics()["environment_reset"]
        self.assertEqual(value["reset_attempts"], 2)
        self.assertEqual(value["sealed_trial_results"], 1)
        self.assertEqual(value["trials_with_deferred_post_restore"], 0)
        self.assertIsNone(value["device_state"])


if __name__ == "__main__":
    unittest.main()

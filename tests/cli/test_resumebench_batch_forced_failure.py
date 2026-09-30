"""Known Agent failures retain a score when terminal evidence is unavailable."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

from scripts import run_resumebench_batch as batch


class Checker:
    config = {"checks": {"goal": {}}}


class ForcedFailureBatchTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "run-id" / "result.json"
        self.path.parent.mkdir()
        self.task = {"id": 2008, "rule_key": "goal"}
        self.context = {"task": self.task, "suite": {"checks": Checker()}}
        self.configure()

    def configure(self, mode="no_takeover", *, triggered=True, reason="budget_exhausted"):
        budgets = {"task": 20, "prefix": 20 if mode == "takeover" else None,
                   "resume": 20 if mode == "takeover" else None}
        self.trial = {"task_id": 2008, "mode": mode, "scenario_id": "scenario" if mode == "takeover" else None,
                      "agent": "qwen", "budgets": budgets}
        config = {"task": self.task, "mode": mode, "checks": Checker.config,
                  "budget_policy": batch.BUDGET_POLICY,
                  "metadata": {"scope": "agent_evaluation", "agent": {"name": "qwen"}}}
        batch.write_json(self.path.parent / "config.json", config)
        decisions = ({"task": 20, "prefix": 0, "resume": 0} if mode == "no_takeover" else
                     {"task": 0, "prefix": 7 if triggered else 20, "resume": 13 if triggered else 0})
        self.report = {"task_id": 2008, "mode": mode, "scenario_id": self.trial["scenario_id"],
                       "run_id": self.path.parent.name, "run_dir": str(self.path.parent),
                       "budgets": budgets, "budget_policy": batch.BUDGET_POLICY,
                       "termination_reason": reason, "agent_done": False, "task_success": False,
                       "takeover_status": "NOT_APPLICABLE" if mode == "no_takeover" else
                                          "VALID" if triggered else "NOT_TRIGGERED",
                       "recovery_success": False if mode == "takeover" and triggered else None,
                       "phase": "task" if mode == "no_takeover" else "resume" if triggered else "prefix",
                       "counts": {"decisions": decisions, "agent_gui_actions": 2,
                                  "takeover_actions": 1 if mode == "takeover" and triggered else 0},
                       "evaluation_status": "error",
                       "task_check": {"status": "error", "reason": "Goal evidence unavailable"},
                       "resume_check": {"status": "error", "reason": "Resume evidence unavailable"}
                                       if mode == "takeover" and triggered else None}

    def verify(self, code=1):
        return batch.verify_run(self.path, self.report, code, self.trial, self.context)

    def record(self, code=1):
        item = {}
        batch.record_run(item, self.path, self.report, code, self.trial, self.context)
        return item

    def test_twentieth_decision_without_done_scores_failure_despite_terminal_check_error(self):
        before = deepcopy(self.report)
        item = self.record()
        run = item["run"]
        self.assertFalse(run["passed"])
        self.assertFalse(run["task_success"])
        self.assertFalse(run["agent_done"])
        self.assertEqual(run["score_basis"], "budget_exhausted")
        self.assertEqual(run["scoring_policy_version"], 2)
        self.assertEqual(run["evaluation_status"], "error")
        self.assertEqual(run["task_check"]["reason"], "Goal evidence unavailable")
        self.assertNotIn("run_error", item)
        self.assertEqual(self.report, before)

    def test_terminal_capture_exception_is_retained_with_the_known_failure(self):
        self.report["error"] = {"type": "RuntimeError", "message": "Terminal capture unavailable"}
        self.report["task_check"] = {"status": "error", "reason": "Not evaluated"}
        run = self.verify()
        self.assertFalse(run["passed"])
        self.assertEqual(run["error"]["message"], "Terminal capture unavailable")
        self.assertEqual(run["error"]["phase"], "terminal_evaluation")

    def test_declared_failure_does_not_require_exhausting_the_budget(self):
        self.configure(reason="agent_failed")
        self.report["counts"]["decisions"]["task"] = 3
        run = self.verify()
        self.assertFalse(run["passed"])
        self.assertEqual(run["score_basis"], "agent_declared_failure")

    def test_takeover_failure_preserves_trigger_and_recovery_consistency(self):
        for triggered in (True, False):
            with self.subTest(triggered=triggered):
                self.configure("takeover", triggered=triggered)
                run = self.verify()
                self.assertFalse(run["passed"])
                self.assertEqual(run["score_basis"], "budget_exhausted")
                self.assertEqual(run["recovery_success"], False if triggered else None)
                self.assertEqual(run["takeover_status"], "VALID" if triggered else "NOT_TRIGGERED")
                if triggered:
                    self.assertEqual(run["resume_check"]["reason"], "Resume evidence unavailable")

    def test_phase_budget_exhaustion_before_shared_total_is_a_known_failure(self):
        self.configure("takeover")
        self.trial["budgets"]["resume"] = 5
        self.report["counts"]["decisions"]["resume"] = 5
        self.assertEqual(self.verify()["score_basis"], "budget_exhausted")

    def test_twentieth_decision_api_device_and_preflight_errors_are_diagnostics_only(self):
        for reason in ("agent_error", "device_error", "preflight_error", "entry_check_error", "takeover_invalid"):
            with self.subTest(reason=reason):
                self.configure()
                self.report["termination_reason"] = reason
                self.report["error"] = {"type": "RuntimeError", "message": "Execution unavailable"}
                item = {}
                with self.assertRaises(batch.BatchError):
                    batch.record_run(item, self.path, self.report, 2, self.trial, self.context)
                self.assertNotIn("run", item)
                self.assertTrue(item["diagnostic_verified"])
                self.assertEqual(item["run_error"]["termination_reason"], reason)
                self.assertEqual(item["run_error"]["task_check"]["reason"], "Goal evidence unavailable")
                self.assertNotIn("score_basis", item["run_error"])

    def test_done_with_terminal_error_is_unscorable_and_retains_check_diagnostics(self):
        self.report.update(termination_reason="agent_done", agent_done=True, task_success=None)
        item = {}
        with self.assertRaisesRegex(batch.BatchError, "terminal evaluation"):
            batch.record_run(item, self.path, self.report, 2, self.trial, self.context)
        self.assertNotIn("run", item)
        self.assertEqual(item["run_error"]["task_check"]["status"], "error")

    def test_short_budget_claim_and_contradictory_completion_remain_unscorable(self):
        for change in ({"agent_done": True}, {"task_success": True}, {"termination_reason": "device_error"}):
            with self.subTest(change=change):
                self.configure()
                self.report.update(change)
                with self.assertRaises(batch.BatchError):
                    self.verify()
        self.configure()
        self.report["counts"]["decisions"]["task"] = 19
        self.report.update(evaluation_status="ok", task_check={"status": "false"})
        with self.assertRaisesRegex(batch.BatchError, "budget"):
            self.verify()

    def test_takeover_invalid_or_contradictory_recovery_cannot_be_a_known_failure(self):
        for change in ({"takeover_status": "INVALID"}, {"recovery_success": True},
                       {"takeover_status": "NOT_TRIGGERED", "recovery_success": None}):
            with self.subTest(change=change):
                self.configure("takeover")
                self.report.update(change)
                with self.assertRaises(batch.BatchError):
                    self.verify()

    def test_known_failure_still_requires_identity_counts_and_process_exit_code(self):
        for change in ("identity", "count", "exit"):
            with self.subTest(change=change):
                self.configure()
                if change == "identity":
                    self.report["task_id"] = 99999
                elif change == "count":
                    self.report["counts"]["decisions"]["task"] = 21
                with self.assertRaises(batch.BatchError):
                    self.verify(code=0 if change == "exit" else 1)

    def test_done_and_available_verdict_keep_terminal_evaluation_scoring(self):
        self.report.update(termination_reason="agent_done", agent_done=True, task_success=True,
                           evaluation_status="ok", task_check={"status": "true"})
        run = self.verify(code=0)
        self.assertTrue(run["passed"])
        self.assertEqual(run["score_basis"], "terminal_evaluation")
        self.assertEqual(run["scoring_policy_version"], 2)


if __name__ == "__main__":
    unittest.main()

"""Verified failure scores and compact diagnostics survive publication together."""
from copy import deepcopy
import csv
import json
from pathlib import Path
import tempfile
import unittest

from resumebench.batch.reporting import summarize
from resumebench.batch.retention import publish_compact, FILES
from tests.core.test_resumebench_terminal_scoring import failure


class ScoringDiagnosticReportTests(unittest.TestCase):
    def records(self, mode="no_takeover"):
        run = failure(mode)
        run.update(scope="agent_evaluation", agent={"name": "fixture-agent"},
                   scoring_policy_version=2, score_basis="budget_exhausted",
                   task_check={"name": "target", "status": "error", "reason": "terminal probe unavailable",
                               "screenshot": "do-not-retain"},
                   resume_check={"status": "error", "reason": "resume probe unavailable"} if mode=="takeover" else None)
        plan = {"batch_id": "offline", "agent": "fixture-agent", "trials": [
            {"id": "one", "task_id": 1, "mode": mode, "budgets": deepcopy(run["budgets"])}]}
        summary = {"status": "COMPLETE", "trials": [{"id": "one", "status": "COMPLETE", "run": run}]}
        return plan, summary

    def test_verified_failure_counts_in_denominator_and_keeps_evaluation_error(self):
        for mode in ("no_takeover", "takeover"):
            plan, summary = self.records(mode)
            value = summarize(plan, summary)["by_mode"][mode]
            self.assertEqual(value["counts"]["scorable"], 1)
            self.assertEqual(value["counts"]["task_failure"], 1)
            self.assertEqual(value["counts"]["evaluation_errors"], 1)
            self.assertEqual(value["counts"]["scored_evaluation_errors"], 1)
            if mode == "takeover":
                self.assertEqual(value["conditional_recovery_success_rate"]["denominator"], 1)
                self.assertEqual(value["conditional_recovery_success_rate"]["numerator"], 0)

    def test_unversioned_legacy_error_and_diagnostic_only_record_are_never_reinterpreted(self):
        plan, summary = self.records()
        for field in ("score_basis", "scoring_policy_version"):
            legacy = deepcopy(summary); legacy["trials"][0]["run"].pop(field)
            self.assertEqual(summarize(plan, legacy)["by_mode"]["no_takeover"]["counts"]["scorable"], 0)
        diagnostic = deepcopy(summary); item = diagnostic["trials"][0]
        item.update(run_error=item.pop("run"), diagnostic_verified=True, status="FAILED")
        self.assertEqual(summarize(plan, diagnostic)["by_mode"]["no_takeover"]["counts"]["scorable"], 0)

    def test_bad_marker_or_counts_do_not_grant_a_score(self):
        plan, summary = self.records()
        for change in ({"score_basis": "terminal_evaluation"}, {"task_success": True},
                       {"termination_reason": "agent_error"}, {"agent_done": True}):
            changed = deepcopy(summary); changed["trials"][0]["run"].update(change)
            self.assertEqual(summarize(plan, changed)["by_mode"]["no_takeover"]["counts"]["scorable"], 0)

    def test_five_files_retain_short_reason_root_error_and_scoring_basis(self):
        plan, summary = self.records()
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            expected = summarize(plan, summary)
            expected["result_retention"] = "compact"
            self.assertEqual(publish_compact(target, plan, summary), expected)
            self.assertEqual({p.name for p in target.iterdir()}, set(FILES))
            compact = json.loads((target/"summary.json").read_text())
            run = compact["trials"][0]["run"]
            self.assertEqual(run["task_check"]["reason"], "terminal probe unavailable")
            self.assertNotIn("screenshot", run["task_check"])
            self.assertEqual(run["score_basis"], "budget_exhausted")
            self.assertIs(run["agent_done"], False)
            self.assertEqual(run["error"]["message"], "terminal capture unavailable")
            with (target/"trials.csv").open() as stream:
                row = next(csv.DictReader(stream))
            self.assertEqual(row["scorable"], "True")
            self.assertEqual(row["task_check_reason"], "terminal probe unavailable")
            self.assertEqual(row["run_error_message"], "terminal capture unavailable")
            self.assertIn("保留失败成绩1次", (target/"report.md").read_text())

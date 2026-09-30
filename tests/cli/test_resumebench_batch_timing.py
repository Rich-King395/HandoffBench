"""Measured stage costs and compact presentation retain full JSON metrics."""
import csv
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

from resumebench.batch.reporting import _rows, summarize, write_reports


def fixtures():
    plan = {"batch_id": "timing", "agent": "qwen", "trials": []}
    summary = {"status": "COMPLETE", "started_at": "2026-09-25T00:00:00+00:00",
               "finished_at": "2026-09-25T00:02:00Z", "trials": []}
    for number, mode in enumerate(("no_takeover", "takeover")):
        trial = {"id": str(number), "task_id": 123, "instance_id": 1, "numbering_version": 1,
                 "app": "clock", "mode": mode, "repetition": 1, "agent": "qwen",
                 "scenario_id": "detailed_scene" if mode == "takeover" else None,
                 "takeover_type": ["4_completion"] if mode == "takeover" else None,
                 "instance": {"template_id": "clock_fixture.v1"}}
        item = {"id": str(number), "status": "COMPLETE", "stages": {}, "run": {
            "agent": {"name": "qwen", "model": "frozen"}, "scope": "agent_evaluation",
            "task_success": True, "recovery_success": mode == "takeover",
            "takeover_status": "VALID" if mode == "takeover" else "NOT_APPLICABLE",
            "termination_reason": "agent_done", "evaluation_status": "ok", "seconds": 20}}
        plan["trials"].append(trial)
        summary["trials"].append(item)
    return plan, summary


class BatchTimingTests(unittest.TestCase):
    def test_explicit_measurements_keep_distinct_denominators(self):
        plan, summary = fixtures()
        item = summary["trials"][0]
        item["timings"] = {"total_seconds": 50}
        item["stages"] = {"environment_restore_before": {"seconds": 15}, "prepare": {"seconds": 10}}
        item["run"]["timings"] = {"run_seconds": 20, "agent_seconds": 12, "takeover_seconds": 0}
        rows = _rows(plan, summary)
        self.assertEqual([rows[0][key] for key in ("total_seconds", "environment_restore_seconds",
                         "preparation_seconds", "agent_seconds", "takeover_seconds", "run_seconds")],
                         [50, 15, 10, 12, 0, 20])
        metrics = summarize(plan, summary)
        self.assertEqual(metrics["timings"]["batch_elapsed_seconds"], 120)
        self.assertEqual(metrics["timings"]["means"]["agent_seconds"]["sample_count"], 1)
        self.assertEqual(metrics["timings"]["means"]["run_seconds"]["sample_count"], 2)
        self.assertIsNone(metrics["by_mode"]["takeover"]["means"]["agent_seconds"]["value"])

    def test_missing_historical_timings_stay_null_and_blank_in_csv(self):
        plan, summary = fixtures()
        with tempfile.TemporaryDirectory() as directory:
            metrics = write_reports(directory, plan, summary)
            with (Path(directory) / "trials.csv").open(newline="") as stream:
                rows = list(csv.DictReader(stream))
        for field in ("total_seconds", "environment_restore_seconds", "preparation_seconds", "agent_seconds", "takeover_seconds"):
            self.assertEqual(rows[0][field], "")
            self.assertIsNone(metrics["timings"]["means"][field]["value"])
            self.assertEqual(metrics["timings"]["means"][field]["sample_count"], 0)
        self.assertEqual(rows[0]["run_seconds"], "20")

    def test_failed_preparation_has_observed_cost_without_claiming_a_model_run(self):
        plan, summary = fixtures()
        item = summary["trials"][0]
        item.pop("run")
        item.update(status="FAILED", phase="prepare", timings={"total_seconds": 12},
                    stages={"prepare": {"status": "FAILED", "seconds": 9}})
        metrics = summarize(plan, summary)["by_mode"]["no_takeover"]
        self.assertEqual(metrics["means"]["preparation_seconds"]["value"], 9)
        self.assertEqual(metrics["means"]["total_seconds"]["value"], 12)
        self.assertIsNone(metrics["means"]["agent_seconds"]["value"])
        self.assertEqual(metrics["counts"]["scorable"], 0)

    def test_invalid_measurements_are_not_treated_as_zero(self):
        plan, summary = fixtures()
        item = summary["trials"][0]
        item["timings"] = {"total_seconds": -1}
        item["stages"] = {"prepare": {"seconds": True}}
        item["run"]["timings"] = {"agent_seconds": float("nan"), "takeover_seconds": "2"}
        row = _rows(plan, summary)[0]
        for field in ("total_seconds", "preparation_seconds", "agent_seconds", "takeover_seconds"):
            self.assertIsNone(row[field])
        for finished in (None, "invalid", "2026-09-24T00:00:00Z", "2026-09-25T00:02:00"):
            summary["finished_at"] = finished
            self.assertIsNone(summarize(plan, summary)["timings"]["batch_elapsed_seconds"])

    def test_compact_markdown_omits_detail_tables_but_preserves_all_metrics(self):
        plan, summary = fixtures()
        baseline = summarize(plan, summary)
        plan["result_retention"] = "compact"
        with tempfile.TemporaryDirectory() as directory:
            metrics = write_reports(directory, plan, summary)
            report = (Path(directory) / "report.md").read_text()
        for group in ("task_id", "scenario_id", "template_id", "instance_id"):
            self.assertEqual(metrics["groups"][group], baseline["groups"][group])
        self.assertEqual(metrics["paired"], baseline["paired"])
        self.assertNotIn("| task_id |", report)
        self.assertNotIn("| scenario_id |", report)
        self.assertNotIn("detailed_scene", report)
        self.assertIn("| app | clock |", report)
        self.assertIn("| takeover_type | 4_completion |", report)
        self.assertIn("已匹配 1 个场景、1 条场景内配对记录", report)
        self.assertIn("按模板等权", report)
        self.assertIn("分阶段耗时", report)
        self.assertIn("120.00 秒", report)

    def test_full_report_keeps_detail_tables_and_does_not_mutate_inputs(self):
        plan, summary = fixtures()
        before = deepcopy((plan, summary))
        with tempfile.TemporaryDirectory() as directory:
            write_reports(directory, plan, summary)
            report = (Path(directory) / "report.md").read_text()
        self.assertIn("| task_id |", report)
        self.assertIn("| scenario_id | detailed_scene |", report)
        self.assertIn("| detailed_scene | 1 |", report)
        self.assertEqual((plan, summary), before)


if __name__ == "__main__":
    unittest.main()

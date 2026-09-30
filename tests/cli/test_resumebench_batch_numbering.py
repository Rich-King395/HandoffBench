"""Public instance selection keeps stable fixture IDs and frozen report identity."""
from contextlib import redirect_stdout
from copy import deepcopy
import csv
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import yaml

from scripts import run_resumebench_batch as batch
from resumebench.batch.reporting import summarize, write_reports
from resumebench.core.numbering import NUMBERING_PATH, RETIRED_PATH
from tests.cli.environment_fixtures import baseline_file


class PublicBatchNumberingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.base = ["--device", "emulator-5998", "--modes", "no_takeover"]

    def plan(self, *args):
        parsed = batch.parser().parse_args(self.base + list(args))
        with patch.object(batch.subprocess, "Popen", side_effect=AssertionError("offline planning executed")):
            return batch.build_plan(parsed)[0]

    def test_default_public_selection_preserves_stable_lifecycle_and_subprocess_ids(self):
        plan = self.plan("--tasks", "1", "2")
        self.assertEqual(plan["task_id_space"], "legacy")
        self.assertEqual(plan["selection_id_space"], "public")
        self.assertEqual(plan["task_ids"], [157, 2001])
        self.assertEqual(plan["instance_ids"], [1, 2])
        sources = {item["path"]: item["sha256"] for item in plan["sources"]}
        for path in (NUMBERING_PATH, RETIRED_PATH):
            self.assertEqual(sources[str(path)], hashlib.sha256(path.read_bytes()).hexdigest())
        for trial, public, legacy in zip(plan["trials"], [1, 2], [157, 2001]):
            self.assertEqual((trial["instance_id"], trial["numbering_version"], trial["task_id"]), (public, 1, legacy))
            self.assertIn(f"_{public}_no_takeover_", trial["id"])
            self.assertEqual(trial["stages"]["prepare"]["lifecycle"]["task_id"], legacy)
            argv = trial["stages"]["run"]["argv"]
            self.assertEqual(argv[argv.index("--task-id-space") + 1], "legacy")
            self.assertEqual(argv[argv.index("--start-id") + 1], str(legacy))
        self.assertFalse(Path(plan["directory"]).exists())

    def test_number_157_requires_explicit_namespace_and_baseline_uses_internal_identity(self):
        legacy = self.plan("--tasks", "157", "--task-id-space", "legacy")
        self.assertEqual(legacy["task_ids"], [157])
        self.assertEqual(legacy["instance_ids"], [1])
        manifest = baseline_file(self.directory, profile="habit_weather_v7")
        public = self.plan("--tasks", "157", "--environment-baseline", str(manifest))
        self.assertEqual(public["task_ids"], [2118])
        self.assertEqual(public["instance_ids"], [157])
        self.assertEqual(public["trials"][0]["stages"]["prepare"]["lifecycle"]["task_id"], 2118)
        with self.assertRaisesRegex(batch.BatchError, "outside"):
            self.plan("--tasks", "157", "--task-id-space", "legacy", "--environment-baseline", str(manifest))

    def test_old_id_not_implicitly_accepted_as_public_and_repeated_selection_rejected(self):
        for values in (("--tasks", "2001"), ("--tasks", "2", "2")):
            with self.subTest(values=values), self.assertRaises(batch.BatchError):
                self.plan(*values)

    def test_v1_recipe_also_resolves_public_ids_once(self):
        recipe = self.directory / "legacy-recipes.yaml"
        recipe.write_text(yaml.safe_dump({"version": 1, "recipes": [{
            "task_id": 2008, "scenario_id": "clock_2008_delete_obsolete_alarm", "adapter": "clock_delete_v1",
            "helper": "scripts/clock/prepare_clock_2008.py", "cleanup_check": "clock_2008_goal",
            "prepare_timeout_seconds": 300, "run_timeout_seconds": 1200, "cleanup_timeout_seconds": 300}]}))
        plan = self.plan("--tasks", "9", "--recipes", str(recipe))
        self.assertEqual((plan["task_ids"], plan["instance_ids"]), ([2008], [9]))
        retirement_source = next(item for item in plan["sources"] if item["path"] == str(RETIRED_PATH))
        self.assertEqual(retirement_source["sha256"], hashlib.sha256(RETIRED_PATH.read_bytes()).hexdigest())
        trial = plan["trials"][0]
        self.assertEqual(trial["task_id"], 2008)
        self.assertEqual(trial["instance_id"], 9)
        argv = trial["stages"]["run"]["argv"]
        self.assertEqual(argv[argv.index("--task-id-space") + 1], "legacy")

    def test_validate_only_console_lists_public_and_stable_ids(self):
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(batch.main(self.base + ["--tasks", "1", "--validate-only"]), 0)
        value = json.loads(output.getvalue())
        self.assertEqual((value["instance_ids"], value["task_ids"]), ([1], [157]))

    def test_reports_use_only_frozen_identity_including_legacy_plans(self):
        trial = {"id": "frozen", "task_id": 157, "instance_id": 999, "numbering_version": 7,
                 "mode": "no_takeover", "agent": "qwen", "app": "maps", "repetition": 1}
        plan = {"batch_id": "frozen-numbering", "trials": [trial]}
        summary = {"status": "STOPPED", "trials": []}
        before = deepcopy(plan)
        with patch("resumebench.core.numbering._mapping", side_effect=AssertionError("live mapping read by report")):
            metrics = write_reports(self.directory, plan, summary)
        self.assertEqual(plan, before)
        self.assertEqual(metrics["task_numbering"], [{"instance_id": 999, "numbering_version": 7, "task_id": 157}])
        self.assertIn("999", metrics["groups"]["instance_id"])
        self.assertIn("157", metrics["groups"]["task_id"])
        self.assertIn("实例 999（task_id 157）", (self.directory / "report.md").read_text())
        row = next(csv.DictReader(io.StringIO((self.directory / "trials.csv").read_text())))
        self.assertEqual((row["instance_id"], row["task_id"], row["numbering_version"]), ("999", "157", "7"))
        del trial["instance_id"]
        del trial["numbering_version"]
        with patch("resumebench.core.numbering._mapping", side_effect=AssertionError("legacy report relabeled")):
            metrics = summarize(plan, summary)
        self.assertEqual(metrics["groups"]["instance_id"], {})
        self.assertEqual(metrics["task_numbering"], [{"instance_id": None, "numbering_version": None, "task_id": 157}])


if __name__ == "__main__":
    unittest.main()

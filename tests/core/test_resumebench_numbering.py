"""Frozen public numbering and CLI boundaries, without a device or model."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from resumebench import cli
from resumebench.core import numbering
from resumebench.core.runner import run_task
from resumebench.paths import CONFIG_DIR
from tests.core.test_resumebench_runner import FakeAgent, FakeChecker, FakeDevice


class NumberingTests(unittest.TestCase):
    def test_all_201_numbers_are_a_bijection_in_frozen_registry_order(self):
        tasks = json.loads((CONFIG_DIR / "tasks.json").read_text())["tasks"]
        document = json.loads(numbering.NUMBERING_PATH.read_text())
        self.assertEqual(document["version"], 1)
        self.assertEqual(len(document["instances"]), 201)
        self.assertEqual([row["instance_id"] for row in document["instances"]], list(range(1, 202)))
        self.assertEqual(numbering.resolve_task_ids(range(1, 202)), [task["id"] for task in tasks])
        self.assertEqual([numbering.instance_id(task["id"]) for task in tasks], list(range(1, 202)))

    def test_collision_requires_an_explicit_namespace(self):
        self.assertEqual(numbering.resolve_task_id(1), 157)
        self.assertEqual(numbering.resolve_task_id(157), 2118)
        self.assertEqual(numbering.resolve_task_id(157, "legacy"), 157)
        self.assertEqual(numbering.resolve_task_id(201), 2200)
        with self.assertRaisesRegex(ValueError, "--task-id-space legacy"):
            numbering.resolve_task_id(2001)
        self.assertEqual(numbering.resolve_task_id(2001, "legacy"), 2001)

    def test_invalid_boundaries_types_and_spaces_are_rejected(self):
        for value in (0, -1, 202, True, "1", 1.0, None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                numbering.resolve_task_id(value)
        with self.assertRaisesRegex(ValueError, "ID space"):
            numbering.resolve_task_id(1, "automatic")
        self.assertIsNone(numbering.instance_id(99999))
        self.assertIsNone(numbering.instance_id(True))
        self.assertEqual(numbering.numbering_metadata(99999), {})
        self.assertEqual(numbering.numbering_metadata(157), {"instance_id": 1, "numbering_version": 1})

    def test_invalid_numbering_registry_fails_closed(self):
        valid = {"version": 1, "instances": [{"instance_id": 1, "task_id": 157},
                                             {"instance_id": 2, "task_id": 2001}]}
        variants = []
        for field, value in (("instance_id", 1), ("instance_id", 3), ("task_id", 157), ("task_id", True)):
            document = deepcopy(valid)
            document["instances"][1][field] = value
            variants.append(document)
        variants += [{**valid, "version": True}, {**valid, "version": 2}]
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "instance_ids.json"
            for document in variants:
                path.write_text(json.dumps(document))
                with self.subTest(document=document), patch.object(numbering, "NUMBERING_PATH", path):
                    with self.assertRaises(ValueError):
                        numbering.resolve_task_id(1)
            path.write_text('{"version":1,"version":1,"instances":[]}')
            with patch.object(numbering, "NUMBERING_PATH", path), self.assertRaisesRegex(ValueError, "Duplicate"):
                numbering.resolve_task_id(1)

    def test_provenance_freezes_numbering_registry(self):
        source = next(item for item in cli.provenance([]) if item["path"] == str(numbering.NUMBERING_PATH))
        self.assertEqual(len(source["sha256"]), 64)


class NumberingCliTests(unittest.TestCase):
    def invoke(self, *argv, tasks=None):
        parser = cli.build_parser()
        args = parser.parse_args(["--mode", "no_takeover", "--validate-only", *map(str, argv)])
        output, errors = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(errors), patch.object(cli, "connected_device", side_effect=AssertionError("device access")):
            if tasks is None:
                code = cli.main(args, parser)
            else:
                suite = {"tasks": tasks, "scenario": None, "flow": None, "checks": None, "config_paths": []}
                with patch.object(cli, "load_suite", return_value=suite):
                    code = cli.main(args, parser)
        return code, json.loads(output.getvalue())

    def test_real_cli_uses_public_bounds_and_reports_both_identities(self):
        for number, legacy in ((1, 157), (157, 2118), (201, 2200)):
            with self.subTest(number=number):
                code, report = self.invoke("--start-id", number, "--end-id", number)
                self.assertEqual(code, 0)
                self.assertEqual(report["task_ids"], [legacy])
                self.assertEqual(report["instance_ids"], [number])
                self.assertEqual(report["task_id_space"], "legacy")
                self.assertEqual(report["selection_id_space"], "public")
                self.assertEqual(report["numbering_version"], 1)
                self.assertIs(report["device_checked"], False)
        _, legacy_report = self.invoke("--task-id-space", "legacy", "--start-id", 157, "--end-id", 157)
        self.assertEqual(legacy_report["instance_ids"], [1])

    def test_subset_keeps_fixed_numbers_and_orders_public_ranges(self):
        tasks = [{"id": tid, "environment": {}} for tid in (2002, 157, 2001)]
        _, report = self.invoke("--start-id", 1, "--end-id", 3, tasks=tasks)
        self.assertEqual(report["task_ids"], [157, 2001, 2002])
        self.assertEqual(report["instance_ids"], [1, 2, 3])
        _, report = self.invoke(tasks=tasks[:1])
        self.assertEqual(report["instance_ids"], [3])
        with self.assertRaises(SystemExit):
            self.invoke("--start-id", 1, tasks=tasks[:1])
        with self.assertRaises(SystemExit):
            self.invoke("--start-id", 3, "--end-id", 1, tasks=tasks)

    def test_unmapped_custom_task_requires_legacy(self):
        tasks = [{"id": 9001, "environment": {}}]
        with self.assertRaises(SystemExit):
            self.invoke(tasks=tasks)
        _, report = self.invoke("--task-id-space", "legacy", tasks=tasks)
        self.assertEqual(report["task_ids"], [9001])
        self.assertEqual(report["instance_ids"], [None])

    def test_scenario_keeps_internal_task_id(self):
        parser = cli.build_parser()
        args = parser.parse_args(["--mode", "takeover", "--scenario", "maps_157_inspect_place",
                                  "--start-id", "1", "--end-id", "1", "--validate-only"])
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(cli.main(args, parser), 0)
        report = json.loads(output.getvalue())
        self.assertEqual(report["task_ids"], [157])
        self.assertEqual(report["instance_ids"], [1])


class NumberingRunnerTests(unittest.TestCase):
    def test_new_run_persists_public_identity_without_changing_task_id(self):
        for task_id, public in ((157, 1), (2118, 157), (9001, None)):
            with self.subTest(task_id=task_id), tempfile.TemporaryDirectory() as temp:
                task = {"id": task_id, "description": "Synthetic goal", "app": "fake",
                        "rule_key": "goal", "environment": {"width": 1080, "height": 2400},
                        "preparation": {"initial_check": "home", "instructions": "Synthetic fixture"}}
                directory = Path(temp) / "run"
                result = run_task(task=task, mode="no_takeover", device=FakeDevice(),
                                  agent=FakeAgent([{"action": "done"}]),
                                  checker=FakeChecker({("goal", "start"): "true"}),
                                  run_dir=directory, max_decisions=1, settle_seconds=0)
                persisted = json.loads((directory / "result.json").read_text())
                start = next(json.loads(line)["data"] for line in (directory / "events.jsonl").read_text().splitlines()
                             if json.loads(line)["event"] == "run_start")
                for record in (result, persisted, start):
                    self.assertEqual(record["task_id"], task_id)
                    if public is None:
                        self.assertNotIn("instance_id", record)
                        self.assertNotIn("numbering_version", record)
                    else:
                        self.assertEqual(record["instance_id"], public)
                        self.assertEqual(record["numbering_version"], 1)
                self.assertEqual(json.loads((directory / "config.json").read_text())["task"], task)


if __name__ == "__main__":
    unittest.main()

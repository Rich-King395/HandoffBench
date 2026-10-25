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
from resumebench.core.instances import instance_metadata
from resumebench.core.runner import run_task
from resumebench.paths import CONFIG_DIR
from tests.core.test_resumebench_runner import FakeAgent, FakeChecker, FakeDevice


RETIRED_PUBLIC_IDS = {73, 74, 76, 78, 101, 102, 103, 104, 106, 107, 108, 120,
                      122, 125, 126, 128, 132, 142, 143, 145, 146, 154, 155, 183}


class NumberingTests(unittest.TestCase):
    def test_all_224_numbers_are_a_bijection_in_frozen_registry_order(self):
        tasks = json.loads((CONFIG_DIR / "tasks.json").read_text())["tasks"]
        document = json.loads(numbering.NUMBERING_PATH.read_text())
        self.assertEqual(document["version"], 1)
        self.assertEqual(len(document["instances"]), 224)
        self.assertEqual([row["instance_id"] for row in document["instances"]], list(range(1, 225)))
        self.assertEqual(numbering.resolve_task_ids(range(1, 225), allow_retired=True),
                         [row["task_id"] for row in document["instances"]])
        active_numbers = sorted(set(range(1, 225)) - RETIRED_PUBLIC_IDS)
        self.assertEqual(len(tasks), 200)
        self.assertEqual(numbering.resolve_task_ids(active_numbers), [task["id"] for task in tasks])
        self.assertEqual([numbering.instance_id(task["id"]) for task in tasks], active_numbers)

    def test_retired_identities_remain_queryable_but_cannot_be_selected(self):
        retired = numbering.retired_instances()
        self.assertEqual({row["instance_id"] for row in retired.values()}, RETIRED_PUBLIC_IDS)
        active_ids = {task["id"] for task in json.loads((CONFIG_DIR / "tasks.json").read_text())["tasks"]}
        for task_id, row in retired.items():
            with self.subTest(task_id=task_id):
                self.assertTrue(numbering.is_retired_task(task_id))
                self.assertEqual(numbering.instance_id(task_id), row["instance_id"])
                self.assertEqual(numbering.numbering_metadata(task_id),
                                 {"instance_id": row["instance_id"], "numbering_version": 1})
                self.assertEqual(instance_metadata(task_id), {key: row[key] for key in
                                 ("template_id", "source_task_id", "parameters_sha256")})
                self.assertIn(row["source_task_id"], active_ids)
                self.assertEqual(numbering.instance_id(row["source_task_id"]), row["source_instance_id"])
                self.assertEqual(row["retired_on"], "2026-09-26")
                self.assertTrue(row["reason"])
                for value, space in ((row["instance_id"], "public"), (task_id, "legacy")):
                    with self.assertRaisesRegex(ValueError, "retired"):
                        numbering.resolve_task_id(value, space)
                    self.assertEqual(numbering.resolve_task_id(value, space, allow_retired=True), task_id)
        self.assertFalse(numbering.is_retired_task(True))
        self.assertFalse(numbering.is_retired_task(2001))

    def test_next_public_number_is_appended_after_reserved_history(self):
        document = json.loads(numbering.NUMBERING_PATH.read_text())
        document["instances"].append({"instance_id": 225, "task_id": 2224})
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "instance_ids.json"
            path.write_text(json.dumps(document))
            with patch.object(numbering, "NUMBERING_PATH", path):
                self.assertEqual(numbering.resolve_task_id(225), 2224)
                self.assertEqual(numbering.instance_id(2136), 73)

    def test_malformed_retirement_registry_is_rejected(self):
        original = json.loads(numbering.RETIRED_PATH.read_text())
        variants = []
        for field, value in (("instance_id", 1), ("task_id", True),
                             ("source_instance_id", 1), ("reason", ""),
                             ("retired_on", "2026-02-30"), ("parameters_sha256", "bad")):
            document = deepcopy(original)
            document["instances"][0][field] = value
            variants.append(document)
        duplicate = deepcopy(original)
        duplicate["instances"].append(duplicate["instances"][0])
        variants.extend([duplicate, {**original, "version": True}])
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "retired_instances.json"
            for document in variants:
                path.write_text(json.dumps(document))
                with self.subTest(document=document), patch.object(numbering, "RETIRED_PATH", path):
                    with self.assertRaises(ValueError):
                        numbering.retired_instances()

    def test_collision_requires_an_explicit_namespace(self):
        self.assertEqual(numbering.resolve_task_id(1), 157)
        self.assertEqual(numbering.resolve_task_id(157), 2118)
        self.assertEqual(numbering.resolve_task_id(157, "legacy"), 157)
        self.assertEqual(numbering.resolve_task_id(201), 2200)
        with self.assertRaisesRegex(ValueError, "--task-id-space legacy"):
            numbering.resolve_task_id(2001)
        self.assertEqual(numbering.resolve_task_id(2001, "legacy"), 2001)

    def test_invalid_boundaries_types_and_spaces_are_rejected(self):
        for value in (0, -1, 225, True, "1", 1.0, None):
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
        sources = {item["path"]: item for item in cli.provenance([])}
        for path in (numbering.NUMBERING_PATH, numbering.RETIRED_PATH):
            self.assertEqual(len(sources[str(path)]["sha256"]), 64)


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

    def test_default_and_ranges_skip_retired_numbers_including_range_bounds(self):
        _, report = self.invoke()
        self.assertEqual(len(report["task_ids"]), 200)
        self.assertTrue(RETIRED_PUBLIC_IDS.isdisjoint(report["instance_ids"]))
        tasks = json.loads((CONFIG_DIR / "tasks.json").read_text())["tasks"]
        for start, end, expected in ((72, 79, [72, 75, 77, 79]),
                                     (73, 78, [75, 77]), (74, 75, [75])):
            for space in ("public", "legacy"):
                bounds = (start, end) if space == "public" else tuple(
                    numbering.resolve_task_id(value, allow_retired=True) for value in (start, end))
                with self.subTest(start=start, end=end, space=space):
                    _, report = self.invoke("--start-id", bounds[0], "--end-id", bounds[1],
                                            "--task-id-space", space, tasks=tasks)
                    self.assertEqual(report["instance_ids"], expected)

    def test_retired_single_selection_and_scenario_fail_before_suite_or_device(self):
        for number, legacy in ((73, 2136), (101, 2036), (183, 2182)):
            for value, space in ((number, "public"), (legacy, "legacy")):
                parser = cli.build_parser()
                args = parser.parse_args(["--mode", "no_takeover", "--validate-only",
                                          "--start-id", str(value), "--end-id", str(value),
                                          "--task-id-space", space])
                errors = io.StringIO()
                with self.subTest(value=value, space=space), redirect_stderr(errors), \
                        patch.object(cli, "load_suite", side_effect=AssertionError("suite accessed")):
                    with self.assertRaises(SystemExit):
                        cli.main(args, parser)
                self.assertIn("retired", errors.getvalue())
        parser = cli.build_parser()
        args = parser.parse_args(["--mode", "takeover", "--validate-only", "--scenario",
                                  "gallery_2136_browse_weekend"])
        errors = io.StringIO()
        with redirect_stderr(errors), self.assertRaises(SystemExit):
            cli.main(args, parser)
        self.assertIn("retired", errors.getvalue())

    def test_stale_custom_scenario_cannot_restore_retired_identity(self):
        parser = cli.build_parser()
        args = parser.parse_args(["--mode", "takeover", "--validate-only", "--scenario", "old_alias"])
        suite = {"tasks": [{"id": 2136}], "scenario": {"id": "old_alias", "task_id": 2136}}
        errors = io.StringIO()
        with redirect_stderr(errors), patch.object(cli, "load_suite", return_value=suite), \
                self.assertRaises(SystemExit):
            cli.main(args, parser)
        self.assertIn("retired", errors.getvalue())

    def test_stale_custom_task_selection_cannot_restore_retired_identity(self):
        tasks = [{"id": tid, "environment": {}} for tid in (2135, 2136, 2137, 2138)]
        _, report = self.invoke(tasks=tasks)
        self.assertEqual(report["instance_ids"], [72, 75])
        with self.assertRaises(SystemExit):
            self.invoke("--start-id", 73, "--end-id", 74, tasks=tasks)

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

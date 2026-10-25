"""The active catalog and generation boundary preserve permanent retirement."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import yaml

from resumebench.core.instances import load_instances
from resumebench.core.numbering import retired_instances
from scripts import build_instance_suite as builder
from scripts.translate.instance_config import instance_records as translate_records
from scripts.vlc.deletion_config import instance_records as vlc_records
from tests.paths import PROJECT_ROOT


class PrunedCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = PROJECT_ROOT / "resumebench/configs"
        cls.documents = {
            name: yaml.load((cls.config / filename).read_text(), Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))
            for name, filename in builder.FILES.items()
        }
        cls.records = load_instances()
        cls.retired = retired_instances()

    def test_active_modes_recipes_and_instances_share_one_catalog(self):
        docs = self.documents
        tasks = {row["id"] for row in docs["tasks"]["tasks"]}
        recipes = {row["task_id"]: row for row in docs["recipes"]["recipes"]}
        entries = docs["scenarios"]["entries"]
        scenarios = {row["id"]: row for row in docs["scenarios"]["scenarios"]}
        # Keep the pruned seed frozen while admitting the 23 reviewed extensions.
        extensions = set(range(2201, 2224))
        self.assertLessEqual(extensions, tasks)
        seed_scenarios = {name for name, row in scenarios.items()
                          if entries[row["entry_id"]]["task_id"] not in extensions}
        self.assertEqual((len(tasks - extensions), len(seed_scenarios)), (177, 181))
        for task_id in extensions:
            self.assertEqual(sum(entries[row["entry_id"]]["task_id"] == task_id
                                 for row in scenarios.values()), 1)
        self.assertEqual(tasks, set(recipes))
        self.assertEqual(tasks, {row["task_id"] for row in entries.values()})
        self.assertEqual(set(scenarios), {row["id"] for recipe in recipes.values()
                                          for row in recipe["scenarios"]})
        self.assertEqual(set(entries), {row["entry_id"] for row in scenarios.values()})
        self.assertEqual(set(docs["flows"]["flows"]), {row["flow_id"] for row in scenarios.values()})
        self.assertFalse(tasks & set(self.retired))
        self.assertLessEqual(extensions, set(self.records))
        self.assertEqual(len(set(self.records) - extensions), 107)
        bindings = json.loads((self.config / "suite_bindings.json").read_text())["instances"]
        self.assertEqual(set(map(int, bindings)), set(self.records))
        self.assertLessEqual(set(self.records), tasks)
        for record in self.records.values():
            self.assertEqual(entries[scenarios[record["scenario_id"]]["entry_id"]]["task_id"],
                             record["task_id"])

    def test_all_apps_and_original_operation_templates_remain(self):
        tasks = self.documents["tasks"]["tasks"]
        identities = {row["id"] for row in tasks}
        self.assertEqual(len({row["app"] for row in tasks}), 18)
        self.assertEqual(len(identities - set(self.records)), 70)
        self.assertLessEqual({row["source_task_id"] for row in self.records.values()}, identities)
        self.assertLessEqual({row["source_task_id"] for row in self.retired.values()}, identities)

    def test_maintained_generator_seed_lists_only_declare_active_instances(self):
        readera = json.loads((PROJECT_ROOT / "scripts/readera/instances.json").read_text())["instances"]
        for rows in (vlc_records(), translate_records(), readera):
            self.assertTrue(rows)
            for row in rows:
                with self.subTest(task_id=row["task_id"]):
                    self.assertNotIn(row["task_id"], self.retired)
                    self.assertEqual(row, self.records[row["task_id"]])

    def test_archived_base_cannot_reintroduce_retired_task_or_write_output(self):
        documents = deepcopy(self.documents)
        documents["tasks"]["tasks"].append({"id": next(iter(self.retired))})
        by_filename = {builder.FILES[name]: doc for name, doc in documents.items()}
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "rendered"
            with patch.object(builder, "_read", side_effect=lambda path: by_filename[path.name]):
                with self.assertRaisesRegex(ValueError, "retired"):
                    builder.render(self.config, output)
            self.assertFalse(output.exists())

    def test_offline_parameter_variants_do_not_register_benchmark_identities(self):
        fixture = PROJECT_ROOT / "tests/fixtures/pruning_parameter_variants/records.json"
        variants = json.loads(fixture.read_text())["instances"]
        active = {row["id"] for row in self.documents["tasks"]["tasks"]}
        for record in variants:
            self.assertNotIn(record["task_id"], active | set(self.records) | set(self.retired))

    def test_explicit_retired_generation_records_are_rejected(self):
        with patch.object(builder, "_read", side_effect=lambda path:
                          self.documents[next(name for name, filename in builder.FILES.items()
                                              if filename == path.name)]):
            with self.assertRaisesRegex(ValueError, "retired"):
                builder._base(self.config, {next(iter(self.retired)): {}})


if __name__ == "__main__":
    unittest.main()

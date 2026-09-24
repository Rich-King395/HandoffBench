"""Stale parameters and generated rules are rejected before device access."""
from copy import deepcopy
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import yaml

from resumebench.core.config import ConfigError, load_suite
from resumebench.core.instances import (
    INSTANCE_PATH, SUITE_BINDINGS_FILE, load_instances, build_suite_bindings,
    validate_suite_bindings, InstanceError,
)
from scripts import build_instance_suite as builder
from tests.paths import PROJECT_ROOT


def write_document(directory, name, value):
    (directory / builder.FILES[name]).write_text(
        json.dumps(value, ensure_ascii=False, indent=2) if name == "tasks"
        else yaml.safe_dump(value, allow_unicode=True, sort_keys=False))


class InstanceBindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temporary.name)
        cls.base = cls.root / "base"
        cls.base.mkdir()
        cls.records = load_instances()
        cls.old_documents = builder._base(PROJECT_ROOT / "resumebench/configs", cls.records)
        for name, value in cls.old_documents.items():
            write_document(cls.base, name, value)
        cls.rendered = cls.root / "rendered"
        builder.render(cls.base, cls.rendered)

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name) / "suite"
        shutil.copytree(self.rendered, self.directory)

    def load(self, **kwargs):
        return load_suite(self.directory / "tasks.json", mode="no_takeover", **kwargs)

    def test_valid_render_is_bound_and_pins_all_derived_inputs(self):
        for mode in ("no_takeover", "takeover"):
            suite = load_suite(self.directory / "tasks.json", mode=mode,
                               **({"scenario_id": "contacts_2036_view_nora"} if mode == "takeover" else {}))
            self.assertEqual({task["id"] for task in suite["tasks"]},
                             {task["id"] for task in self.old_documents["tasks"]["tasks"]} | set(self.records))
            paths = {Path(path) for path in suite["config_paths"]}
            self.assertTrue({self.directory / SUITE_BINDINGS_FILE, self.directory / "instances.json", INSTANCE_PATH} <= paths)
            if mode == "no_takeover":
                self.assertNotIn(self.directory / "scenarios.yaml", paths)

    def test_legacy_only_suite_does_not_require_parameter_files(self):
        suite = load_suite(self.base / "tasks.json", mode="no_takeover")
        self.assertEqual({task["id"] for task in suite["tasks"]},
                         {task["id"] for task in self.old_documents["tasks"]["tasks"]})
        self.assertFalse((self.base / "instances.json").exists())
        self.assertFalse(any(Path(path).name == SUITE_BINDINGS_FILE for path in suite["config_paths"]))

    def test_missing_render_receipt_is_rejected(self):
        (self.directory / SUITE_BINDINGS_FILE).unlink()
        with self.assertRaises(ConfigError):
            self.load()

    def test_canonical_parameter_change_cannot_use_stale_fixture_or_rules(self):
        changed = deepcopy(self.records)
        changed[2036]["parameters"]["contacts"]["target"].update(
            display_name="ResumeBench Different", family_name="Different")
        original = load_instances
        def records(path=None):
            return changed if path is None else original(path)
        with patch("resumebench.core.instances.load_instances", side_effect=records):
            with self.assertRaisesRegex(ConfigError, "canonical parameter registry"):
                self.load()

    def test_local_parameter_change_is_not_silently_ignored(self):
        path = self.directory / "instances.json"
        value = json.loads(path.read_text())
        record = next(row for row in value["instances"] if row["task_id"] == 2036)
        record["parameters"]["contacts"]["target"]["phone"] = "2025550198"
        path.write_text(json.dumps(value))
        with self.assertRaisesRegex(ConfigError, "canonical parameter registry"):
            self.load()

    def test_matching_local_and_canonical_changes_still_need_a_new_receipt(self):
        path = self.directory / "instances.json"
        changed = deepcopy(self.records)
        changed[2036]["parameters"]["contacts"]["target"]["phone"] = "2025550198"
        path.write_text(json.dumps({"version": 1, "instances": list(changed.values())}))
        with patch("resumebench.core.instances.load_instances", return_value=changed):
            with self.assertRaisesRegex(ConfigError, "suite_bindings.json"):
                self.load()

    def test_all_six_derived_sections_are_sealed(self):
        mutations = {
            "tasks": lambda doc: next(row for row in doc["tasks"] if row["id"] == 2036).update(description="Wrong target"),
            "checks": lambda doc: doc["checks"]["contacts_2036_entry"]["conditions"][0]["equals"].update(text="Wrong target"),
            "locators": lambda doc: doc["locators"]["contacts_2036_protected_row"].update(value="//*[@text='Wrong target']"),
            "flows": lambda doc: doc["flows"]["contacts_2036_view_nora"].update(timeout_seconds=61),
            "scenarios": lambda doc: next(row for row in doc["scenarios"] if row["id"] == "contacts_2036_view_nora").update(goal_policy="Wrong policy"),
            "recipes": lambda doc: next(row for row in doc["recipes"] if row["task_id"] == 2036).update(prepare_timeout_seconds=1199),
        }
        for name, mutation in mutations.items():
            path = self.directory / builder.FILES[name]
            original = path.read_text()
            try:
                document = yaml.safe_load(original)
                mutation(document)
                write_document(self.directory, name, document)
                with self.subTest(section=name):
                    if name == "recipes":
                        bindings = json.loads((self.directory / SUITE_BINDINGS_FILE).read_text())
                        with self.assertRaisesRegex(InstanceError, "suite_bindings.json"):
                            validate_suite_bindings({"recipes": document}, bindings, self.records, [2036])
                    else:
                        with self.assertRaisesRegex(ConfigError, "suite_bindings.json"):
                            load_suite(self.directory / "tasks.json", mode="takeover", scenario_id="contacts_2036_view_nora")
            finally:
                path.write_text(original)

    def test_fragment_binding_does_not_freeze_unrelated_legacy_task_description(self):
        path = self.directory / "tasks.json"
        value = json.loads(path.read_text())
        next(row for row in value["tasks"] if row["id"] == 2009)["description"] += " Shared template documentation."
        path.write_text(json.dumps(value))
        self.load()

    def test_rebuild_only_removes_instances_with_existing_ownership_binding(self):
        collision = self.root / "collision"
        collision.mkdir(exist_ok=True)
        for name, original in self.old_documents.items():
            document = deepcopy(original)
            if name == "tasks":
                unrelated = deepcopy(document["tasks"][0]); unrelated["id"] = 2036
                document["tasks"].append(unrelated)
            write_document(collision, name, document)
        with self.assertRaises((OSError, ValueError)):
            builder._base(collision, self.records)
        self.assertEqual(builder._base(self.rendered, self.records), self.old_documents)

    def test_render_refuses_to_overwrite_previous_output(self):
        before = (self.rendered / "tasks.json").read_bytes()
        with self.assertRaisesRegex(ValueError, "new or empty"):
            builder.render(self.base, self.rendered)
        self.assertEqual((self.rendered / "tasks.json").read_bytes(), before)

    def test_no_takeover_does_not_read_takeover_or_recipe_files(self):
        for name in ("scenarios", "flows", "locators", "recipes"):
            (self.directory / builder.FILES[name]).unlink()
        self.assertEqual({task["id"] for task in self.load()["tasks"]},
                         {task["id"] for task in self.old_documents["tasks"]["tasks"]} | set(self.records))

    def test_empty_or_tampered_binding_is_rejected(self):
        documents = {name: yaml.safe_load((self.directory / filename).read_text())
                     for name, filename in builder.FILES.items()}
        expected = build_suite_bindings(documents, self.records)
        for value in ({"version": True, "instances": expected["instances"]},
                      {"version": 1, "instances": {}}):
            with self.assertRaises(InstanceError):
                validate_suite_bindings(documents, value, self.records, [2036])


if __name__ == "__main__":
    unittest.main()

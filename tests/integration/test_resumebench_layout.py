"""Bundled data and recursive provenance survive package reorganization."""

from tests.paths import PROJECT_ROOT

import builtins
from contextlib import ExitStack, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch


ROOT = PROJECT_ROOT
NESTED_SOURCES = (
    "core/config.py",
    "core/runner.py",
    "agents/qwen.py",
    "agents/reference.py",
    "devices/android.py",
    "devices/appium.py",
    "evaluation/checks.py",
    "evaluation/apps/tasks_evidence.py",
    "models/api_method_qwen.py",
)


class PackageLayoutTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        original_import = builtins.__import__
        forbidden = ("dashscope", "openai", "dotenv", "appium", "selenium",
                     "resumebench.models.api_method_qwen")

        def guarded_import(name, *args, **kwargs):
            if any(name == prefix or name.startswith(prefix + ".") for prefix in forbidden):
                raise AssertionError("Layout checks must not import SDKs or Qwen transport: " + name)
            return original_import(name, *args, **kwargs)

        def guarded_open(original):
            def open_file(file, *args, **kwargs):
                if not isinstance(file, int):
                    name = os.path.basename(os.fsdecode(file))
                    if name == ".env" or name.startswith(".env."):
                        raise AssertionError("Layout checks must not read credentials")
                return original(file, *args, **kwargs)
            return open_file

        stack.enter_context(patch("builtins.__import__", side_effect=guarded_import))
        stack.enter_context(patch("builtins.open", guarded_open(builtins.open)))
        stack.enter_context(patch("io.open", guarded_open(io.open)))
        for target in ("subprocess.run", "subprocess.Popen", "socket.create_connection",
                       "socket.socket.connect", "socket.socket.connect_ex"):
            stack.enter_context(patch(target, side_effect=AssertionError("No device or network calls")))

    def assert_nested_sources(self, records, *, schema=False):
        recorded = {Path(item["path"]): item["sha256"] for item in records}
        self.assertEqual(len(recorded), len(records), "Provenance paths should be unique")
        expected = [ROOT / "resumebench" / name for name in NESTED_SOURCES]
        if schema:
            expected.append(ROOT / "resumebench/schemas/tasks_schema.json")
        for source in expected:
            with self.subTest(source=str(source.relative_to(ROOT))):
                self.assertIn(source, recorded)
                self.assertEqual(recorded[source], hashlib.sha256(source.read_bytes()).hexdigest())

    def test_bundled_configuration_and_tasks_schema_load_from_separate_directories(self):
        from resumebench.core.config import load_suite
        from resumebench.evaluation.apps import tasks_evidence
        from resumebench.paths import CONFIG_DIR, PROJECT_ROOT, SCHEMA_DIR

        self.assertEqual(PROJECT_ROOT, ROOT)
        self.assertEqual(CONFIG_DIR, ROOT / "resumebench/configs")
        self.assertEqual(SCHEMA_DIR, ROOT / "resumebench/schemas")
        suite = load_suite(CONFIG_DIR / "tasks.json", mode="takeover",
                           scenario_id="tasks_2016_supply_due_date")
        self.assertEqual(suite["scenario"]["task_id"], 2016)
        expected_paths = {CONFIG_DIR / name for name in (
            "tasks.json", "checks.yaml", "scenarios.yaml", "flows.yaml", "locators.yaml")}
        if (CONFIG_DIR / "suite_bindings.json").is_file():
            expected_paths.update(CONFIG_DIR / name for name in ("instances.json", "suite_bindings.json"))
        self.assertEqual({Path(path) for path in suite["config_paths"]}, expected_paths)
        self.assertEqual(tasks_evidence.SCHEMA,
                         json.loads((SCHEMA_DIR / "tasks_schema.json").read_text()))
        self.assertIn("tasks", tasks_evidence.SCHEMA)

    def test_cli_provenance_includes_nested_modules_and_schema(self):
        from resumebench.cli import provenance
        from resumebench.paths import CONFIG_DIR

        self.assert_nested_sources(provenance([CONFIG_DIR / "tasks.json"]), schema=True)

    def test_batch_default_configuration_and_frozen_sources_include_nested_modules(self):
        from scripts import run_resumebench_batch as batch

        args = batch.parser().parse_args(["--task-id-space", "legacy", "--tasks", "2008", "--device", "fake-device", "--dry-run"])
        self.assertEqual(args.tasks_config, ROOT / "resumebench/configs/tasks.json")
        self.assertEqual(args.recipes, ROOT / "resumebench/configs/recipes.yaml")
        plan, _contexts = batch.build_plan(args)
        self.assert_nested_sources(plan["sources"])

    def test_reference_metadata_includes_nested_modules_and_schema_without_a_device(self):
        from scripts import run_resumebench_reference as reference

        captured = {}

        def fake_run(**kwargs):
            captured.update(kwargs["metadata"])
            kwargs["run_dir"].mkdir(parents=True)
            kwargs["agent"].index = len(captured["plan"]["steps"])
            return {"task_success": True}

        device = Mock()
        with tempfile.TemporaryDirectory() as directory, \
                patch("resumebench.devices.appium.AppiumDevice", return_value=device), \
                patch("resumebench.core.runner.run_task", side_effect=fake_run), \
                redirect_stdout(io.StringIO()):
            status = reference.main([
                "--plan", str(ROOT / "scripts/tasks/reference/2016-no_takeover.json"),
                "--output-dir", directory,
            ])
        self.assertEqual(status, 0)
        self.assert_nested_sources(captured["sources"], schema=True)
        device.close.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()

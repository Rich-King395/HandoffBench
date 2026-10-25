"""Reference --validate-only loads config without device, network or model SDKs."""

from tests.paths import PROJECT_ROOT
import builtins
import contextlib
import importlib.util
import io
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace

from tests.integration.test_resumebench_private_apps_integration import task
from resumebench.core.numbering import NUMBERING_PATH, NUMBERING_VERSION, instance_id

ROOT = PROJECT_ROOT


class ReferenceCliTests(unittest.TestCase):
    def validate(self, *, task_id=2016, current_task_id=2016, include_system_windows=False,
                 max_decisions=None, reference_decisions=1):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            current_task = task("android_tasks")
            current_task["id"] = current_task_id
            rules = {name: {"package": "org.tasks", "activity": "org.tasks/.Main",
                "conditions": [{"name": "page", "equals": {"text": "start"}}]} for name in ("home", "goal")}
            (directory / "checks.json").write_text(json.dumps({"version": 7, "checks": rules}))
            (directory / "tasks.json").write_text(json.dumps({"version": 1, "checks_file": "checks.json", "tasks": [current_task]}))
            (directory / "plan.json").write_text(json.dumps({"version": 1, "task_id": task_id, "mode": "no_takeover",
                "include_system_windows": include_system_windows,
                "steps": [{"name": str(i), "action": {"action": "wait"}} for i in range(reference_decisions - 1)]
                         + [{"name": "finish", "action": {"action": "done"}}]}))
            original_import = builtins.__import__
            forbidden = ("appium", "openai", "dashscope", "resumebench.devices.appium", "resumebench.agents.qwen",
                         "resumebench.agents.deepseek", "resumebench.agents.ui_voyager", "resumebench.models")

            def guarded_import(name, *args, **kwargs):
                if any(name == prefix or name.startswith(prefix + ".") for prefix in forbidden):
                    raise AssertionError("Offline reference validation imported " + name)
                return original_import(name, *args, **kwargs)

            output = io.StringIO()
            with patch("builtins.__import__", side_effect=guarded_import), \
                 patch("subprocess.run", side_effect=AssertionError("No process calls")) as process, \
                 patch("socket.socket", side_effect=AssertionError("No network calls")) as network, \
                 contextlib.redirect_stdout(output):
                spec = importlib.util.spec_from_file_location("reference_cli_under_test", ROOT / "scripts/run_resumebench_reference.py")
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                code = module.main(["--plan", str(directory / "plan.json"), "--tasks-config", str(directory / "tasks.json"),
                                    "--output-dir", str(directory / "uncreated"), "--validate-only",
                                    *(["--max-decisions", str(max_decisions)] if max_decisions is not None else [])])
            process.assert_not_called()
            network.assert_not_called()
            self.assertFalse((directory / "uncreated").exists())
            return code, json.loads(output.getvalue())

    def test_offline_validation_without_device_or_model_sdk(self):
        code, result = self.validate()
        self.assertEqual(code, 0)
        self.assertEqual(result["scope"], "reference_validation_not_model_evaluation")
        self.assertEqual(result["model_calls"], 0)
        self.assertEqual(result["max_decisions"], 30)
        self.assertEqual(result["reference_decisions"], 1)
        self.assertEqual(result["configuration"], "valid")
        self.assertEqual(result["task_id"], 2016)
        self.assertEqual(result["instance_id"], instance_id(2016))
        self.assertEqual(result["numbering_version"], NUMBERING_VERSION)
        self.assertEqual(result["observation_profile"], "public_ui_active_window")

    def test_reference_budget_and_long_plan_are_configurable_offline(self):
        code, result = self.validate(max_decisions=250, reference_decisions=250)
        self.assertEqual(code, 0)
        self.assertEqual(result["max_decisions"], 250)
        self.assertEqual(result["reference_decisions"], 250)
        for invalid in (0, -1):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "positive integer"):
                self.validate(max_decisions=invalid)

    def test_reference_plan_keeps_stable_identity_when_public_number_overlaps(self):
        code, result = self.validate(task_id=157, current_task_id=157)
        self.assertEqual(code, 0)
        self.assertEqual(result["task_id"], 157)
        self.assertEqual(result["instance_id"], 1)

    def test_new_reference_result_preserves_task_id_and_freezes_public_numbering(self):
        from scripts import run_resumebench_reference as reference
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plan = {"version": 1, "task_id": 157, "mode": "no_takeover",
                    "steps": [{"name": "finish", "action": {"action": "done"}}]}
            path = root / "plan.json"
            path.write_text(json.dumps(plan))
            original_plan = path.read_bytes()
            suite = {"tasks": [{"id": 157, "environment": {"width": 1080, "height": 2400}}],
                     "checks": None, "scenario": None, "flow": None, "config_paths": []}
            captured = {}

            def run(**kwargs):
                captured.update(kwargs)
                kwargs["run_dir"].mkdir(parents=True)
                kwargs["agent"].index = 1
                return {"task_id": kwargs["task"]["id"], "task_success": True}

            device = Mock()
            fake_transport = SimpleNamespace(AppiumDevice=Mock(return_value=device))
            output = io.StringIO()
            with patch.object(reference, "instance_id", side_effect=[1, 999]) as mapping, \
                 patch.object(reference, "load_suite", return_value=suite), \
                 patch.object(reference, "python_sources", return_value=[]), \
                 patch.dict("sys.modules", {"resumebench.devices.appium": fake_transport}), \
                 patch("resumebench.core.runner.run_task", side_effect=run), \
                 patch("subprocess.run", side_effect=AssertionError("No device processes")), \
                 patch("socket.socket", side_effect=AssertionError("No network calls")), \
                 contextlib.redirect_stdout(output):
                self.assertEqual(reference.main(["--plan", str(path), "--output-dir", str(root / "results"),
                                                 "--max-decisions", "250"]), 0)
            result = json.loads(output.getvalue())
            self.assertEqual(result["task_id"], 157)
            self.assertEqual(result["instance_id"], 1)
            self.assertEqual(result["numbering_version"], NUMBERING_VERSION)
            self.assertEqual(json.loads((captured["run_dir"] / "result.json").read_text()), result)
            self.assertEqual(captured["metadata"]["plan"], plan)
            self.assertEqual(captured["max_decisions"], 250)
            self.assertEqual(captured["metadata"]["instance_id"], 1)
            self.assertEqual(path.read_bytes(), original_plan)
            source = next(row for row in captured["metadata"]["sources"]
                          if row["path"] == str(NUMBERING_PATH.resolve()))
            self.assertEqual(source["sha256"], hashlib.sha256(NUMBERING_PATH.read_bytes()).hexdigest())
            device.close.assert_called_once()
            mapping.assert_called_once_with(157)

    def test_multiwindow_validation_is_still_offline_and_declares_its_profile(self):
        code, result = self.validate(include_system_windows=True)
        self.assertEqual(code, 0)
        self.assertEqual(result["observation_profile"], "public_ui_all_windows")

    def test_foreign_task_plan_rejected_without_device_or_model_sdk(self):
        with self.assertRaisesRegex(ValueError, "do not match"):
            self.validate(task_id=2017)


if __name__ == "__main__":
    unittest.main()

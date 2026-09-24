"""Reference --validate-only loads config without device, network or model SDKs."""

from tests.paths import PROJECT_ROOT
import builtins
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tests.integration.test_resumebench_private_apps_integration import task

ROOT = PROJECT_ROOT


class ReferenceCliTests(unittest.TestCase):
    def validate(self, *, task_id=2016, include_system_windows=False):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            current_task = task("android_tasks")
            rules = {name: {"package": "org.tasks", "activity": "org.tasks/.Main",
                "conditions": [{"name": "page", "equals": {"text": "start"}}]} for name in ("home", "goal")}
            (directory / "checks.json").write_text(json.dumps({"version": 7, "checks": rules}))
            (directory / "tasks.json").write_text(json.dumps({"version": 1, "checks_file": "checks.json", "tasks": [current_task]}))
            (directory / "plan.json").write_text(json.dumps({"version": 1, "task_id": task_id, "mode": "no_takeover",
                "include_system_windows": include_system_windows,
                "steps": [{"name": "finish", "action": {"action": "done"}}]}))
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
                                    "--output-dir", str(directory / "uncreated"), "--validate-only"])
            process.assert_not_called()
            network.assert_not_called()
            self.assertFalse((directory / "uncreated").exists())
            return code, json.loads(output.getvalue())

    def test_offline_validation_without_device_or_model_sdk(self):
        code, result = self.validate()
        self.assertEqual(code, 0)
        self.assertEqual(result["scope"], "reference_validation_not_model_evaluation")
        self.assertEqual(result["model_calls"], 0)
        self.assertEqual(result["reference_decisions"], 1)
        self.assertEqual(result["configuration"], "valid")
        self.assertEqual(result["observation_profile"], "public_ui_active_window")

    def test_multiwindow_validation_is_still_offline_and_declares_its_profile(self):
        code, result = self.validate(include_system_windows=True)
        self.assertEqual(code, 0)
        self.assertEqual(result["observation_profile"], "public_ui_all_windows")

    def test_foreign_task_plan_rejected_without_device_or_model_sdk(self):
        with self.assertRaisesRegex(ValueError, "do not match"):
            self.validate(task_id=2017)


if __name__ == "__main__":
    unittest.main()

"""Cloud providers share the existing runner, task identity and 20-decision budget."""
from contextlib import ExitStack, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

from resumebench import cli
from resumebench.paths import PROJECT_ROOT
from scripts import run_resumebench_batch as batch

PROVIDERS = (("openai", "OpenAIAgent", "gpt-5.6-luna"),
             ("claude", "ClaudeAgent", "claude-haiku-4-5-20251001"))


class CloudCliTests(unittest.TestCase):
    def test_both_modes_dispatch_selected_cloud_agent_before_device_setup(self):
        task = {"id": 2034, "app": "com.google.android.deskclock",
                "environment": {"width": 1080, "height": 2400},
                "preparation": {"initial_check": "initial"}, "rule_key": "complete"}
        for provider, class_name, model_id in PROVIDERS:
            for mode in ("no_takeover", "takeover"):
                with self.subTest(provider=provider, mode=mode), tempfile.TemporaryDirectory() as temp:
                    scenario = {"id": "clock_2034_delete_target", "task_id": 2034} if mode == "takeover" else None
                    checker = Mock(); checker.required_evidence.return_value = []
                    suite = {"tasks": [task], "scenario": scenario, "flow": None,
                             "checks": checker, "config_paths": []}
                    model = Mock(descriptor={"name": provider, "model": model_id})
                    model_class = Mock(return_value=model)
                    module = types.ModuleType(f"resumebench.agents.{provider}")
                    setattr(module, class_name, model_class)
                    events = []
                    model.validate_configuration.side_effect = lambda: events.append("validate")
                    device = Mock()
                    def make_device(*args, **kwargs):
                        events.append("device")
                        return device
                    device_class = Mock(side_effect=make_device)
                    def run(**kwargs):
                        directory = kwargs["run_dir"]
                        directory.mkdir(parents=True)
                        result = {"run_dir": str(directory), "task_id": 2034,
                                  "termination_reason": "agent_done", "task_success": True,
                                  "takeover_status": "VALID" if mode == "takeover" else "NOT_APPLICABLE",
                                  "recovery_success": True if mode == "takeover" else None}
                        (directory / "result.json").write_text(json.dumps(result))
                        return result
                    runner = Mock(side_effect=run)
                    parser = cli.build_parser()
                    argv = ["--mode", mode, "--agent", provider, "--device", "offline-device",
                            "--task-id-space", "legacy", "--adb", "/not/real/adb", "--save-details",
                            "--appium-url", "http://127.0.0.1:9999", "--output-dir", temp]
                    if scenario: argv += ["--scenario", scenario["id"]]
                    with ExitStack() as stack:
                        stack.enter_context(patch.object(cli, "load_suite", return_value=suite))
                        stack.enter_context(patch.object(cli, "provenance", return_value=[]))
                        stack.enter_context(patch("resumebench.devices.appium.AppiumDevice", device_class))
                        stack.enter_context(patch("resumebench.core.runner.run_task", runner))
                        stack.enter_context(patch.dict(sys.modules, {module.__name__: module}))
                        stack.enter_context(patch("subprocess.run", side_effect=AssertionError("Forbidden subprocess")))
                        stack.enter_context(patch("socket.create_connection", side_effect=AssertionError("Forbidden network")))
                        stack.enter_context(redirect_stdout(io.StringIO()))
                        self.assertEqual(cli.main(parser.parse_args(argv), parser), 0)
                    self.assertEqual(events, ["validate", "device"])
                    forwarded = runner.call_args.kwargs
                    self.assertIs(forwarded["agent"], model)
                    self.assertIs(forwarded["device"], device)
                    self.assertEqual(forwarded["max_decisions"], 20)
                    self.assertEqual(forwarded["mode"], mode)
                    self.assertEqual(forwarded["scenario"], scenario)
                    self.assertEqual(forwarded["metadata"]["agent"], model.descriptor)
                    device.close.assert_called_once_with()

    def test_missing_credential_preflight_never_connects_device(self):
        task = {"id": 2034, "app": "clock", "environment": {"width": 1080, "height": 2400}}
        for provider, class_name, model_id in PROVIDERS:
            module = types.ModuleType(f"resumebench.agents.{provider}")
            model = Mock(descriptor={"name": provider, "model": model_id})
            model.validate_configuration.side_effect = ValueError("Missing API key")
            setattr(module, class_name, Mock(return_value=model))
            with self.subTest(provider=provider), tempfile.TemporaryDirectory() as temp:
                parser = cli.build_parser()
                args = parser.parse_args(["--mode", "no_takeover", "--agent", provider,
                                          "--task-id-space", "legacy", "--output-dir", temp, "--save-details"])
                with patch.object(cli, "load_suite", return_value={"tasks": [task], "scenario": None, "config_paths": [], "checks": Mock()}), \
                     patch.dict(sys.modules, {module.__name__: module}), \
                     patch("resumebench.devices.appium.AppiumDevice") as device, \
                     redirect_stdout(io.StringIO()), patch.object(parser, "error", side_effect=ValueError("CLI error")):
                    with self.assertRaises(ValueError): cli.main(args, parser)
                    device.assert_not_called()

    def test_offline_plan_preserves_provider_and_freezes_its_sources(self):
        for provider, _, _ in PROVIDERS:
            with self.subTest(provider=provider):
                args = batch.parser().parse_args(["--tasks", "1", "--agent", provider,
                    "--device", "offline-device", "--modes", "no_takeover", "takeover"])
                with patch("subprocess.Popen", side_effect=AssertionError("Forbidden execution")):
                    plan, _ = batch.build_plan(args)
                self.assertEqual(len(plan["trials"]), 2)
                self.assertEqual(plan["instance_ids"], [1])
                self.assertEqual(plan["agent"], provider)
                for trial in plan["trials"]:
                    argv = trial["stages"]["run"]["argv"]
                    self.assertEqual(argv[argv.index("--agent") + 1], provider)
                    self.assertEqual(argv[argv.index("--max-decisions") + 1], "20")
                sources = {item["path"]: item["sha256"] for item in plan["sources"]}
                for relative in (f"resumebench/agents/{provider}.py", "resumebench/agents/cloud.py",
                                 f"resumebench/models/api_method_{provider}.py", "resumebench/models/cloud_common.py"):
                    source = PROJECT_ROOT / relative
                    self.assertEqual(sources[str(source)], hashlib.sha256(source.read_bytes()).hexdigest())
                self.assertFalse(Path(plan["directory"]).exists())

    def test_validate_only_requires_neither_credentials_nor_provider_import(self):
        for provider, _, _ in PROVIDERS:
            parser = cli.build_parser()
            args = parser.parse_args(["--mode", "no_takeover", "--start-id", "1", "--end-id", "1",
                                      "--agent", provider, "--validate-only"])
            with self.subTest(provider=provider), patch.dict(sys.modules, {f"resumebench.agents.{provider}": None}), \
                 patch("subprocess.Popen", side_effect=AssertionError("Forbidden execution")), redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(args, parser), 0)


if __name__ == "__main__":
    unittest.main()

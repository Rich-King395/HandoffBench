"""GUI-Owl selection does not change the device, modes, or shared budget."""
from contextlib import ExitStack, redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

from resumebench import cli
from resumebench.cli import build_parser
from scripts.run_resumebench_batch import parser


class GUIOwlCliTests(unittest.TestCase):
    def test_single_task_modes(self):
        for mode in ("no_takeover", "takeover"):
            args = build_parser().parse_args(["--mode", mode, "--agent", "gui_owl", "--validate-only"])
            self.assertEqual(args.agent, "gui_owl")
            self.assertTrue(args.validate_only)

    def test_both_modes_dispatch_to_gui_owl_with_shared_runner(self):
        # This test exercises real CLI dispatch with one public task identity,
        # while the suite loader, provider, runner and device remain offline.
        task = {"id": 2034, "app": "com.google.android.deskclock",
                "environment": {"width": 1080, "height": 2400},
                "preparation": {"initial_check": "initial"}, "rule_key": "complete"}
        checker = Mock()
        checker.required_evidence.return_value = []
        for mode in ("no_takeover", "takeover"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as temporary:
                directory = Path(temporary)
                scenario = {"id": "clock_2034_delete_target", "task_id": 2034} if mode == "takeover" else None
                suite = {"tasks": [task], "scenario": scenario, "flow": None,
                         "checks": checker, "config_paths": []}
                model = Mock(descriptor={"name": "gui_owl", "model": "GUI-Owl-1.5-4B-Instruct"})
                model_class = Mock(return_value=model)
                module = types.ModuleType("resumebench.agents.gui_owl")
                module.GUIOwlAgent = model_class
                device = Mock()
                device_class = Mock(return_value=device)

                def fake_run(**kwargs):
                    run_dir = kwargs["run_dir"]
                    run_dir.mkdir(parents=True)
                    result = {"run_dir": str(run_dir), "task_id": 2034,
                              "termination_reason": "agent_done", "task_success": True,
                              "takeover_status": "VALID" if mode == "takeover" else "NOT_APPLICABLE",
                              "recovery_success": True if mode == "takeover" else None}
                    (run_dir / "result.json").write_text(json.dumps(result))
                    return result

                runner = Mock(side_effect=fake_run)
                argument_parser = build_parser()
                arguments = ["--mode", mode, "--agent", "gui_owl", "--device", "fake-emulator",
                             "--task-id-space", "legacy", "--adb", "/not/real/adb", "--save-details",
                             "--appium-url", "http://127.0.0.1:9999", "--output-dir", str(directory)]
                if scenario:
                    arguments += ["--scenario", scenario["id"]]
                args = argument_parser.parse_args(arguments)
                with ExitStack() as stack:
                    stack.enter_context(patch.object(cli, "load_suite", return_value=suite))
                    stack.enter_context(patch.object(cli, "provenance", return_value=[]))
                    stack.enter_context(patch("resumebench.devices.appium.AppiumDevice", device_class))
                    stack.enter_context(patch("resumebench.core.runner.run_task", runner))
                    stack.enter_context(patch.dict(sys.modules, {"resumebench.agents.gui_owl": module}))
                    stack.enter_context(patch("subprocess.run", side_effect=AssertionError("Forbidden child process")))
                    stack.enter_context(patch("socket.create_connection", side_effect=AssertionError("Forbidden network")))
                    stack.enter_context(redirect_stdout(io.StringIO()))
                    self.assertEqual(cli.main(args, argument_parser), 0)
                model_class.assert_called_once_with()
                model.validate_configuration.assert_called_once_with()
                runner.assert_called_once()
                forwarded = runner.call_args.kwargs
                self.assertIs(forwarded["agent"], model)
                self.assertIs(forwarded["device"], device)
                self.assertEqual(forwarded["mode"], mode)
                self.assertEqual(forwarded["max_decisions"], 30)
                self.assertEqual(forwarded["scenario"], scenario)
                self.assertEqual(forwarded["metadata"]["agent"]["name"], "gui_owl")
                self.assertFalse(forwarded["preflight_only"])
                self.assertFalse(forwarded["takeover_only"])
                device_class.assert_called_once_with("fake-emulator", adb_path="/not/real/adb",
                                                     width=1080, height=2400,
                                                     appium_url="http://127.0.0.1:9999")
                device.close.assert_called_once_with()

    def test_batch_selection_and_budget(self):
        args = parser().parse_args(["--tasks", "97", "--agent", "gui_owl", "--device", "emulator-5554",
                                  "--modes", "no_takeover", "takeover", "--max-decisions", "20"])
        self.assertEqual(args.agent, "gui_owl")
        self.assertEqual(args.device, "emulator-5554")
        self.assertEqual(args.normal_max_decisions, 20)
        self.assertEqual(args.modes, ["no_takeover", "takeover"])
        self.assertEqual(args.scenario_policy, "first")


if __name__ == "__main__":
    unittest.main()

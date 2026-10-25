"""Real CLI dispatch with fake devices and an enforced offline/secret guard."""
import builtins
from contextlib import ExitStack, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

from resumebench import cli
from resumebench.devices.android import DeviceError


def parser():
    return cli.build_parser()


class AppiumCliTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)
        self.parser = parser()
        self.model = Mock(descriptor={"name": "mock-model"})
        self.model_class = Mock(return_value=self.model)
        self.model_module = types.ModuleType("resumebench.agents.qwen")
        self.model_module.QwenAgent = self.model_class
        self.deepseek_model = Mock(descriptor={"name": "deepseek", "model": "test-vision-model"})
        self.deepseek_class = Mock(return_value=self.deepseek_model)
        self.deepseek_module = types.ModuleType("resumebench.agents.deepseek")
        self.deepseek_module.DeepSeekAgent = self.deepseek_class
        self.voyager_model = Mock(descriptor={"name": "ui_voyager", "model": "UI-Voyager"})
        self.voyager_class = Mock(return_value=self.voyager_model)
        self.voyager_module = types.ModuleType("resumebench.agents.ui_voyager")
        self.voyager_module.UIVoyagerAgent = self.voyager_class
        self.appium = Mock(name="appium-device")
        # ADB's base backend deliberately has no close method or Appium session.
        self.adb = types.SimpleNamespace(serial="fake-emulator")
        self.appium_factory = Mock(return_value=self.appium)
        self.adb_factory = Mock(return_value=self.adb)
        self.last_result = None
        self.runner = Mock(side_effect=self.fake_run)
        self.stdout, self.stderr = io.StringIO(), io.StringIO()

    def fake_run(self, **kwargs):
        directory = kwargs["run_dir"]
        directory.mkdir(parents=True)
        replay, preflight = kwargs["takeover_only"], kwargs["preflight_only"]
        result = {
            "run_dir": str(directory), "task_id": kwargs["task"]["id"],
            "termination_reason": "preflight_only" if preflight else "takeover_replay_only" if replay else "agent_done",
            "task_success": None if replay or preflight else True,
            "takeover_status": "VALID" if kwargs["mode"] == "takeover" and not preflight else "NOT_APPLICABLE",
            "recovery_success": None if replay or preflight or kwargs["mode"] == "no_takeover" else True,
            "retained_evidence": {"marker": "runner-result"},
        }
        (directory / "result.json").write_text(json.dumps(result))
        (directory / "events.jsonl").write_text(json.dumps({"event": "run_end", "data": result}) + "\n")
        self.last_result = result
        return result

    def invoke(self, *arguments, forbid_agent=False, default_output=False):
        args = self.parser.parse_args([
            "--task-id-space", "legacy", "--device", "fake-emulator", "--adb", "/not/a/real/adb",
            "--save-details",
            *([] if default_output else ["--output-dir", str(self.directory / "runs")]), *arguments])
        original_import = builtins.__import__

        def guard_import(name, *positional, **keywords):
            blocked = ("resumebench.models", "openai", "dashscope", "dotenv", "appium", "selenium")
            if any(name == prefix or name.startswith(prefix + ".") for prefix in blocked):
                raise AssertionError(f"CLI imported a forbidden SDK: {name}")
            if forbid_agent and (name in {"resumebench.agents.qwen", "resumebench.agents.deepseek", "resumebench.agents.ui_voyager"} or
                                 (name in {"agent", "deepseek_agent", "ui_voyager_agent"} and keywords.get("level", positional[3] if len(positional) > 3 else 0))):
                raise AssertionError("Replay/preflight imported the Agent")
            return original_import(name, *positional, **keywords)

        def guard_open(original):
            def open_file(file, *positional, **keywords):
                if not isinstance(file, int):
                    name = os.path.basename(os.fsdecode(file))
                    if name == ".env" or name.startswith(".env."):
                        raise AssertionError("CLI tried to access a credentials file")
                return original(file, *positional, **keywords)
            return open_file

        with ExitStack() as stack:
            if default_output:
                stack.enter_context(patch.object(cli, "ROOT", self.directory))
                stack.enter_context(patch.object(cli, "provenance", return_value=[]))
            # Resolve patch targets before enforcing imports. Their constructors
            # remain mocked and Appium's SDK is lazily loaded by the real module.
            stack.enter_context(patch("resumebench.devices.appium.AppiumDevice", self.appium_factory))
            stack.enter_context(patch("resumebench.devices.android.AndroidDevice", self.adb_factory))
            stack.enter_context(patch("resumebench.core.runner.run_task", self.runner))
            stack.enter_context(patch.dict(sys.modules, {"resumebench.agents.qwen": self.model_module,
                                                        "resumebench.agents.deepseek": self.deepseek_module,
                                                        "resumebench.agents.ui_voyager": self.voyager_module}))
            stack.enter_context(patch("builtins.__import__", side_effect=guard_import))
            stack.enter_context(patch("builtins.open", side_effect=guard_open(builtins.open)))
            stack.enter_context(patch("io.open", side_effect=guard_open(io.open)))
            stack.enter_context(patch("subprocess.run", side_effect=AssertionError("Forbidden child process")))
            stack.enter_context(patch("subprocess.Popen", side_effect=AssertionError("Forbidden child process")))
            stack.enter_context(patch("socket.create_connection", side_effect=AssertionError("Forbidden network")))
            stack.enter_context(patch("socket.socket.connect", side_effect=AssertionError("Forbidden network")))
            stack.enter_context(redirect_stdout(self.stdout))
            stack.enter_context(redirect_stderr(self.stderr))
            return cli.main(args, self.parser)

    def test_detailed_multi_task_command_shares_one_named_experiment_directory(self):
        self.assertEqual(self.invoke("--mode", "no_takeover", "--start-id", "157", "--end-id", "2001",
                                     default_output=True), 0)
        calls = self.runner.call_args_list
        self.assertEqual([call.kwargs["task"]["id"] for call in calls], [157, 2001])
        directories = [call.kwargs["run_dir"] for call in calls]
        self.assertEqual(len(set(directories)), 2)
        self.assertEqual(len({directory.parent for directory in directories}), 1)
        experiment = directories[0].parent
        self.assertEqual(experiment.parent, self.directory / "results")
        self.assertTrue(experiment.name.startswith("qwen_no_takeover_2tasks_30steps_"), experiment.name)
        self.assertEqual(set(experiment.iterdir()), set(directories))
        messages = [json.loads(line) for line in self.stdout.getvalue().splitlines()]
        self.assertEqual([Path(message["run_dir"]) for message in messages if "run_dir" in message], directories)
        for directory in directories:
            self.assertEqual(json.loads((directory / "result.json").read_text())["run_dir"], str(directory))
        retained = {directory / "result.json": (directory / "result.json").read_bytes() for directory in directories}
        self.runner.reset_mock()
        self.assertEqual(self.invoke("--mode", "no_takeover", "--start-id", "157", "--end-id", "2001",
                                     default_output=True), 0)
        next_parents = {call.kwargs["run_dir"].parent for call in self.runner.call_args_list}
        self.assertEqual(len(next_parents), 1)
        self.assertNotIn(experiment, next_parents)
        self.assertTrue(all(path.read_bytes() == original for path, original in retained.items()))

    def test_detailed_single_task_directory_uses_selected_provider_and_mode(self):
        for provider, mode, extra in (
            ("qwen", "no_takeover", ["--start-id", "2001", "--end-id", "2001"]),
            ("deepseek", "no_takeover", ["--start-id", "2001", "--end-id", "2001"]),
            ("ui_voyager", "takeover", ["--scenario", "clock_2001_label_alarm"]),
        ):
            with self.subTest(provider=provider, mode=mode):
                self.runner.reset_mock()
                self.assertEqual(self.invoke("--mode", mode, "--agent", provider, *extra, default_output=True), 0)
                self.runner.assert_called_once()
                experiment = self.runner.call_args.kwargs["run_dir"].parent
                self.assertEqual(experiment.parent, self.directory / "results")
                self.assertTrue(experiment.name.startswith(f"{provider}_{mode}_1tasks_30steps_"), experiment.name)

    def test_default_non_model_directories_distinguish_replay_and_check_device(self):
        for option, mode_label in (("--replay-takeover", "replay"), ("--check-device", "check_device")):
            with self.subTest(option=option):
                self.assertEqual(self.invoke("--mode", "takeover", "--agent", "deepseek",
                    "--scenario", "clock_2001_label_alarm", option, default_output=True, forbid_agent=True), 0)
                experiment = self.runner.call_args.kwargs["run_dir"].parent
                self.assertEqual(experiment.parent, self.directory / "results")
                self.assertTrue(experiment.name.startswith(f"no_model_{mode_label}_1tasks_0steps_"), experiment.name)
                self.assertIsNone(self.runner.call_args.kwargs["agent"])

    def test_detailed_explicit_output_remains_the_immediate_parent_of_each_task_run(self):
        with patch.object(cli, "experiment_name", side_effect=AssertionError("Explicit output must not add a group")):
            self.assertEqual(self.invoke("--mode", "no_takeover", "--start-id", "157", "--end-id", "2001"), 0)
        directories = [call.kwargs["run_dir"] for call in self.runner.call_args_list]
        self.assertEqual(len(directories), 2)
        self.assertEqual(len(set(directories)), 2)
        self.assertTrue(all(directory.parent == self.directory / "runs" for directory in directories))
        self.assertEqual(set((self.directory / "runs").glob("*/result.json")),
                         {directory / "result.json" for directory in directories})

    def test_validate_only_does_not_name_or_create_default_or_explicit_output(self):
        with patch.object(cli, "experiment_name", side_effect=AssertionError("Validation must not name a live run")), \
             patch.object(cli.uuid, "uuid4", side_effect=AssertionError("Validation must not allocate a run ID")):
            for default_output in (True, False):
                with self.subTest(default_output=default_output):
                    self.assertEqual(self.invoke("--mode", "no_takeover", "--start-id", "157", "--end-id", "2001",
                                                "--validate-only", default_output=default_output, forbid_agent=True), 0)
        self.runner.assert_not_called()
        self.appium_factory.assert_not_called()
        self.adb_factory.assert_not_called()
        self.model_class.assert_not_called()
        self.assertEqual(list(self.directory.iterdir()), [])

    def test_standalone_replay_never_imports_or_constructs_an_agent(self):
        code = self.invoke("--mode", "takeover", "--scenario", "maps_157_inspect_place",
                           "--replay-takeover", forbid_agent=True)
        self.assertEqual(code, 0, self.stderr.getvalue())
        self.model_class.assert_not_called()
        self.appium_factory.assert_called_once()
        self.adb_factory.assert_not_called()
        kwargs = self.runner.call_args.kwargs
        self.assertIsNone(kwargs["agent"])
        self.assertTrue(kwargs["takeover_only"])
        self.assertFalse(kwargs["preflight_only"])
        self.assertEqual(kwargs["metadata"]["scope"], "takeover_replay_only")
        self.assertIsNone(kwargs["metadata"]["agent"])
        self.assertIsNone(self.last_result["task_success"])
        self.assertIsNone(self.last_result["recovery_success"])
        self.appium.close.assert_called_once_with()

    def test_agent_runs_in_both_modes_share_appium_observation_backend(self):
        for mode in ("no_takeover", "takeover"):
            with self.subTest(mode=mode):
                self.model_class.reset_mock()
                self.model.reset_mock()
                self.appium_factory.reset_mock()
                self.appium.reset_mock()
                self.runner.reset_mock()
                extra = (["--scenario", "maps_157_inspect_place"] if mode == "takeover"
                         else ["--start-id", "157", "--end-id", "157"])
                code = self.invoke("--mode", mode, "--appium-url", "http://127.0.0.1:4999", *extra)
                self.assertEqual(code, 0)
                self.appium_factory.assert_called_once_with(
                    "fake-emulator", adb_path="/not/a/real/adb", width=1080, height=2400,
                    appium_url="http://127.0.0.1:4999")
                self.adb_factory.assert_not_called()
                self.model_class.assert_called_once_with()
                self.model.validate_configuration.assert_called_once_with()
                kwargs = self.runner.call_args.kwargs
                self.assertIs(kwargs["agent"], self.model)
                self.assertIs(kwargs["device"], self.appium)
                self.assertFalse(kwargs["takeover_only"])
                self.assertEqual(kwargs["metadata"]["scope"], "agent_evaluation")
                self.appium.close.assert_called_once_with()

    def test_check_device_uses_only_adb_without_agent_or_appium_session(self):
        for mode in ("no_takeover", "takeover"):
            with self.subTest(mode=mode):
                self.adb_factory.reset_mock()
                self.runner.reset_mock()
                extra = (["--scenario", "maps_157_inspect_place"] if mode == "takeover"
                         else ["--start-id", "157", "--end-id", "157"])
                code = self.invoke("--mode", mode, "--check-device", *extra, forbid_agent=True)
                self.assertEqual(code, 0)
                self.appium_factory.assert_not_called()
                self.model_class.assert_not_called()
                self.adb_factory.assert_called_once_with(
                    "fake-emulator", adb_path="/not/a/real/adb", width=1080, height=2400)
                kwargs = self.runner.call_args.kwargs
                self.assertIs(kwargs["device"], self.adb)
                self.assertIsNone(kwargs["agent"])
                self.assertTrue(kwargs["preflight_only"])
                self.assertFalse(kwargs["takeover_only"])
                self.assertEqual(kwargs["metadata"]["scope"], "preflight_only")

    def test_deepseek_selection_in_both_modes_preserves_shared_thirty_step_budget(self):
        for mode in ("no_takeover", "takeover"):
            with self.subTest(mode=mode):
                self.deepseek_class.reset_mock()
                self.deepseek_model.reset_mock()
                extra = (["--scenario", "maps_157_inspect_place"] if mode == "takeover"
                         else ["--start-id", "157", "--end-id", "157"])
                self.assertEqual(self.invoke("--mode", mode, "--agent", "deepseek", *extra), 0)
                self.deepseek_class.assert_called_once_with()
                self.deepseek_model.validate_configuration.assert_called_once_with()
                self.model_class.assert_not_called()
                kwargs = self.runner.call_args.kwargs
                self.assertIs(kwargs["agent"], self.deepseek_model)
                self.assertEqual(kwargs["metadata"]["agent"], self.deepseek_model.descriptor)
                self.assertEqual(kwargs["max_decisions"], 30)
                self.assertEqual(kwargs["metadata"]["scope"], "agent_evaluation")
                self.assertTrue(any(source["path"].endswith("api_method_deepseek.py")
                                    for source in kwargs["metadata"]["sources"]))

    def test_ui_voyager_uses_same_runner_and_budget_in_both_modes(self):
        for mode in ("no_takeover", "takeover"):
            with self.subTest(mode=mode):
                self.voyager_class.reset_mock()
                self.voyager_model.reset_mock()
                extra = (["--scenario", "clock_2001_label_alarm"] if mode == "takeover"
                         else ["--start-id", "2001", "--end-id", "2001"])
                self.assertEqual(self.invoke("--mode", mode, "--agent", "ui_voyager", *extra), 0)
                self.voyager_class.assert_called_once_with()
                self.voyager_model.validate_configuration.assert_called_once_with()
                self.model_class.assert_not_called()
                self.deepseek_class.assert_not_called()
                kwargs = self.runner.call_args.kwargs
                self.assertIs(kwargs["agent"], self.voyager_model)
                self.assertEqual(kwargs["max_decisions"], 30)
                self.assertEqual(kwargs["metadata"]["agent"], self.voyager_model.descriptor)
                self.assertTrue(any(source["path"].endswith("api_method_ui_voyager.py")
                                    for source in kwargs["metadata"]["sources"]))

    def test_ui_voyager_replay_and_preflight_need_no_model_or_server(self):
        for flag in ("--replay-takeover", "--check-device"):
            with self.subTest(flag=flag):
                self.assertEqual(self.invoke("--mode", "takeover", "--agent", "ui_voyager",
                    "--scenario", "clock_2001_label_alarm", flag, forbid_agent=True), 0)
                self.voyager_class.assert_not_called()
                self.assertIsNone(self.runner.call_args.kwargs["agent"])

    def test_deepseek_replay_and_preflight_do_not_load_either_agent(self):
        for flag in ("--replay-takeover", "--check-device"):
            with self.subTest(flag=flag):
                self.assertEqual(self.invoke("--mode", "takeover", "--scenario", "maps_157_inspect_place",
                    "--agent", "deepseek", flag, forbid_agent=True), 0)
                self.deepseek_class.assert_not_called()
                self.model_class.assert_not_called()
                self.assertIsNone(self.runner.call_args.kwargs["agent"])
                self.assertIsNone(self.runner.call_args.kwargs["metadata"]["agent"])

    def test_missing_deepseek_credentials_fail_before_any_device_or_runner_access(self):
        self.deepseek_model.validate_configuration.side_effect = ValueError("DEEPSEEK_API_KEY is not configured")
        with self.assertRaises(SystemExit) as caught:
            self.invoke("--mode", "no_takeover", "--agent", "deepseek", "--start-id", "157", "--end-id", "157")
        self.assertEqual(caught.exception.code, 2)
        self.assertIn("DEEPSEEK_API_KEY", self.stderr.getvalue())
        self.model_class.assert_not_called()
        self.appium_factory.assert_not_called()
        self.adb_factory.assert_not_called()
        self.runner.assert_not_called()

    def test_clock_dispatch_uses_its_task_and_only_its_selected_takeover(self):
        for mode in ("no_takeover", "takeover"):
            with self.subTest(mode=mode):
                self.model_class.reset_mock()
                self.appium_factory.reset_mock()
                self.appium.reset_mock()
                self.runner.reset_mock()
                extra = (["--scenario", "clock_2001_label_alarm"] if mode == "takeover"
                         else ["--start-id", "2001", "--end-id", "2001"])
                code = self.invoke("--mode", mode, *extra)
                self.assertEqual(code, 0, self.stderr.getvalue())
                self.runner.assert_called_once()
                kwargs = self.runner.call_args.kwargs
                self.assertEqual(kwargs["task"]["id"], 2001)
                self.assertEqual(kwargs["task"]["app"], "com.google.android.deskclock")
                self.assertIs(kwargs["agent"], self.model)
                self.assertEqual(kwargs["mode"], mode)
                self.assertEqual(self.last_result["task_id"], 2001)
                if mode == "takeover":
                    self.assertEqual(kwargs["scenario"]["id"], "clock_2001_label_alarm")
                    self.assertEqual(kwargs["scenario"]["task_id"], 2001)
                    self.assertIsNotNone(kwargs["flow"])
                else:
                    self.assertIsNone(kwargs["scenario"])
                    self.assertIsNone(kwargs["flow"])
                self.appium_factory.assert_called_once()
                self.appium.close.assert_called_once_with()

    def test_replay_rejects_incompatible_flags_before_any_runtime_dispatch(self):
        combinations = [
            ["--mode", "no_takeover", "--replay-takeover"],
            ["--mode", "takeover", "--scenario", "maps_157_inspect_place", "--replay-takeover", "--validate-only"],
            ["--mode", "takeover", "--scenario", "maps_157_inspect_place", "--replay-takeover", "--check-device"],
        ]
        for arguments in combinations:
            with self.subTest(arguments=arguments), self.assertRaises(SystemExit) as caught:
                self.invoke(*arguments, forbid_agent=True)
            self.assertEqual(caught.exception.code, 2)
        self.runner.assert_not_called()
        self.appium_factory.assert_not_called()
        self.adb_factory.assert_not_called()
        self.model_class.assert_not_called()

    def test_new_flags_require_explicit_resume_mode(self):
        for arguments in (["--replay-takeover"], ["--appium-url", "http://127.0.0.1:4723"], ["--agent", "deepseek"]):
            with self.subTest(arguments=arguments), redirect_stderr(self.stderr), self.assertRaises(SystemExit) as caught:
                self.parser.parse_args(arguments)
            self.assertEqual(caught.exception.code, 2)

    def test_cleanup_error_preserves_run_result_and_logs_and_returns_failure(self):
        self.appium.close.side_effect = DeviceError("Appium delete_session failed (TimeoutError)")
        code = self.invoke("--mode", "takeover", "--scenario", "maps_157_inspect_place",
                           "--replay-takeover", forbid_agent=True)
        self.assertEqual(code, 1)
        directory = Path(self.last_result["run_dir"])
        result = json.loads((directory / "result.json").read_text())
        self.assertEqual(result["termination_reason"], "takeover_replay_only")
        self.assertEqual(result["takeover_status"], "VALID")
        self.assertEqual(result["retained_evidence"], {"marker": "runner-result"})
        self.assertEqual(result["session_cleanup"]["status"], "error")
        self.assertEqual(result["session_cleanup"]["error"]["type"], "DeviceError")
        events = [json.loads(line) for line in (directory / "events.jsonl").read_text().splitlines()]
        self.assertEqual([event["event"] for event in events], ["run_end", "session_cleanup"])
        self.assertEqual(events[0]["data"]["termination_reason"], "takeover_replay_only")
        self.assertEqual(events[1]["data"]["status"], "error")
        messages = [json.loads(line) for line in self.stdout.getvalue().splitlines()]
        self.assertTrue(any("session_cleanup_error" in message for message in messages))
        self.assertTrue(any(message.get("termination_reason") == "takeover_replay_only" for message in messages))

    def test_cleanup_success_is_recorded_after_runner_result(self):
        self.assertEqual(self.invoke("--mode", "no_takeover", "--start-id", "157", "--end-id", "157"), 0)
        directory = Path(self.last_result["run_dir"])
        result = json.loads((directory / "result.json").read_text())
        self.assertEqual(result["session_cleanup"], {"status": "ok", "error": None})
        self.assertTrue(result["task_success"])
        self.assertEqual(json.loads((directory / "events.jsonl").read_text().splitlines()[-1])["event"], "session_cleanup")

    def test_session_is_closed_even_when_runner_raises_unexpected_error(self):
        self.runner.side_effect = RuntimeError("unexpected runner failure")
        with self.assertRaisesRegex(RuntimeError, "unexpected runner failure"):
            self.invoke("--mode", "takeover", "--scenario", "maps_157_inspect_place",
                        "--replay-takeover", forbid_agent=True)
        self.appium.close.assert_called_once_with()

    def test_cleanup_failure_does_not_replace_original_runner_exception(self):
        self.runner.side_effect = RuntimeError("original runner failure")
        self.appium.close.side_effect = DeviceError("cleanup failure")
        with self.assertRaisesRegex(RuntimeError, "original runner failure"):
            self.invoke("--mode", "takeover", "--scenario", "maps_157_inspect_place",
                        "--replay-takeover", forbid_agent=True)
        self.appium.close.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()

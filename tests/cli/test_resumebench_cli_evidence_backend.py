"""CLI preflight backend selection with every device/Agent boundary mocked.

No emulator, Appium server, subprocess, .env or model is used. Existing CLI
subprocess tests cover --validate-only import/network isolation separately.
"""
import argparse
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


def task(task_id, name, package):
    return {"id": task_id, "description": name, "app": package,
            "rule_key": name + "_goal", "environment": {"width": 1080, "height": 2400},
            "preparation": {"initial_check": name + "_initial", "instructions": "Synthetic offline test fixture"}}


class EvidenceChecker:
    def __init__(self, sources):
        self.sources, self.requests = sources, []

    def required_evidence(self, names):
        self.requests.append(list(names))
        return set().union(*(self.sources.get(name, set()) for name in names))


class CliEvidenceBackendTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.output = Path(temporary.name)
        self.tasks = [task(2008, "clock", "com.google.android.deskclock"),
                      task(2009, "contacts", "com.android.contacts"),
                      task(2011, "maps_units", "com.google.android.apps.maps"),
                      task(2010, "calendar", "com.google.android.calendar"),
                      task(157, "maps_route", "com.google.android.apps.maps")]
        self.sources = {"contacts_initial": {"android_contacts"}, "contacts_goal": {"android_contacts"},
                        "calendar_initial": {"android_calendar"}, "calendar_goal": {"android_calendar"},
                        "maps_units_initial": {"maps_preferences"}, "maps_units_goal": {"maps_preferences"}}

    def args(self, **overrides):
        values = dict(task_id_space="legacy", mode="no_takeover", tasks_config=None, takeover_config=None, scenario=None,
                      max_decisions=None, prefix_max_decisions=None, resume_max_decisions=None,
                      validate_only=False, check_device=True, replay_takeover=False,
                      adb="/synthetic/adb", output_dir=self.output, appium_url="http://synthetic-appium.invalid:4723",
                      device="synthetic-emulator", interference=False, max_interferences=None, step=None,
                      width=None, height=None, start_id=None, end_id=None)
        values.update(overrides)
        return argparse.Namespace(**values)

    def invoke(self, args, *, sources=None, scenario=None):
        checker = EvidenceChecker(self.sources if sources is None else sources)
        suite = {"tasks": self.tasks, "checks": checker, "scenario": scenario, "flow": None,
                 "config_paths": []}
        created = []
        def factory(kind):
            def create(*args, **kwargs):
                device = Mock(name=kind + "Device")
                created.append({"kind": kind, "device": device, "args": args, "kwargs": kwargs})
                return device
            return Mock(side_effect=create)
        android, appium = factory("android"), factory("appium")
        agent = Mock(side_effect=AssertionError("Device checking initialized a GUI Agent"))
        android_module = types.ModuleType("resumebench.devices.android"); android_module.AndroidDevice = android
        appium_module = types.ModuleType("resumebench.devices.appium"); appium_module.AppiumDevice = appium
        agent_module = types.ModuleType("resumebench.agents.qwen"); agent_module.QwenAgent = agent
        def run(**kwargs):
            directory = kwargs["run_dir"]; directory.mkdir(parents=True)
            return {"run_dir": str(directory), "task_id": kwargs["task"]["id"],
                    "termination_reason": "preflight_only", "task_success": None,
                    "takeover_status": "NOT_TRIGGERED", "recovery_success": None}
        runner = Mock(side_effect=run)
        runner_module = types.ModuleType("resumebench.core.runner"); runner_module.run_task = runner
        modules = {"resumebench.devices.android": android_module, "resumebench.devices.appium": appium_module,
                   "resumebench.agents.qwen": agent_module, "resumebench.core.runner": runner_module}
        with ExitStack() as stack:
            stack.enter_context(patch.dict(sys.modules, modules))
            stack.enter_context(patch.object(cli, "load_suite", return_value=suite))
            stack.enter_context(patch.object(cli, "provenance", return_value=[]))
            connected = stack.enter_context(patch.object(cli, "connected_device", side_effect=AssertionError("No real device discovery")))
            process = stack.enter_context(patch("subprocess.run", side_effect=AssertionError("No child process")))
            connection = stack.enter_context(patch("socket.create_connection", side_effect=AssertionError("No network")))
            stack.enter_context(redirect_stdout(io.StringIO()))
            code = cli.main(args, argparse.ArgumentParser())
        agent.assert_not_called(); connected.assert_not_called(); process.assert_not_called(); connection.assert_not_called()
        for call in runner.call_args_list:
            kw = call.kwargs
            self.assertIsNone(kw["agent"])
            self.assertTrue(kw["preflight_only"])
            self.assertTrue(kw["preflight"])
            self.assertFalse(kw["takeover_only"])
            self.assertIsNone(kw["metadata"]["agent"])
            self.assertEqual(kw["metadata"]["scope"], "preflight_only")
        return code, checker, created, runner, android, appium

    def test_each_preflight_task_uses_only_its_required_evidence_backend_and_no_agent(self):
        expected = {2008: "android", 2009: "android", 2011: "appium", 2010: "android", 157: "android"}
        for task_id, kind in expected.items():
            with self.subTest(task_id=task_id):
                code, checker, created, runner, android, appium = self.invoke(self.args(start_id=task_id, end_id=task_id))
                self.assertEqual(code, 0)
                self.assertEqual(len(created), 1)
                self.assertEqual(created[0]["kind"], kind)
                self.assertEqual(runner.call_count, 1)
                self.assertEqual(created[0]["args"], ("synthetic-emulator",))
                options = created[0]["kwargs"]
                self.assertEqual(options["adb_path"], "/synthetic/adb")
                self.assertEqual((options["width"], options["height"]), (1080, 2400))
                self.assertEqual("appium_url" in options, kind == "appium")
                selected = next(t for t in self.tasks if t["id"] == task_id)
                self.assertEqual(checker.requests, [[selected["preparation"]["initial_check"], selected["rule_key"]]])
                created[0]["device"].close.assert_called_once_with()
                (android if kind == "appium" else appium).assert_not_called()

    def test_mixed_suite_chooses_backend_per_task_and_closes_each_session(self):
        code, _, created, runner, android, appium = self.invoke(self.args())
        self.assertEqual(code, 0)
        self.assertEqual([item["kind"] for item in created], ["android", "android", "appium", "android", "android"])
        self.assertEqual((android.call_count, appium.call_count, runner.call_count), (4, 1, 5))
        for item, call in zip(created, runner.call_args_list):
            item["device"].close.assert_called_once_with()
            self.assertIs(call.kwargs["device"], item["device"])
            result = json.loads((call.kwargs["run_dir"] / "result.json").read_text())
            self.assertEqual(result["session_cleanup"]["status"], "ok")

    def test_maps_ui_evidence_in_either_initial_or_goal_is_sufficient_for_appium(self):
        for check in ("maps_units_initial", "maps_units_goal"):
            with self.subTest(check=check):
                code, _, created, _, _, _ = self.invoke(self.args(start_id=2011, end_id=2011), sources={check: {"maps_preferences"}})
                self.assertEqual(code, 0)
                self.assertEqual(created[0]["kind"], "appium")

    def test_app_package_alone_does_not_enable_appium_for_readonly_device_check(self):
        code, _, created, _, _, appium = self.invoke(self.args(start_id=2011, end_id=2011), sources={})
        self.assertEqual(code, 0)
        self.assertEqual(created[0]["kind"], "android")
        appium.assert_not_called()

    def test_check_device_takeover_selection_remains_preflight_only_and_no_agent(self):
        scenario = {"id": "synthetic_maps_scenario", "task_id": 2011}
        code, _, created, runner, _, _ = self.invoke(self.args(mode="takeover", scenario=scenario["id"]), scenario=scenario)
        self.assertEqual(code, 0)
        self.assertEqual([item["kind"] for item in created], ["appium"])
        self.assertEqual(runner.call_args.kwargs["task"]["id"], 2011)
        self.assertEqual(runner.call_args.kwargs["mode"], "takeover")

    def test_default_appium_url_is_only_added_for_maps_preferences(self):
        code, _, created, _, _, _ = self.invoke(self.args(start_id=2011, end_id=2011, appium_url=None))
        self.assertEqual(code, 0)
        self.assertEqual(created[0]["kwargs"]["appium_url"], "http://127.0.0.1:4723")


if __name__ == "__main__":
    unittest.main()

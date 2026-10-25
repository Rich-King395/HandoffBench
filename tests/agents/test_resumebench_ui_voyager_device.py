"""UI-Voyager action/termination regression tests; no Android or model calls."""

import json
from pathlib import Path
import shlex
import subprocess
import unittest
from unittest.mock import patch

from resumebench.devices.appium import AppiumDevice
from resumebench.devices.android import AndroidDevice, DeviceError, validate_action
from tests.core import test_resumebench_runner as runner_fakes


def success():
    return subprocess.CompletedProcess([], 0, stdout=b"", stderr=b"")


class ExtendedActionTests(unittest.TestCase):
    def test_long_press_default_and_key_allowlist(self):
        action = validate_action({"action": "long_press", "coords": [9, 19],
                                  "reason": "Open the item menu"}, 10, 20)
        self.assertEqual(action["duration_ms"], 1000)
        self.assertEqual(action["coords"], [9, 19])
        self.assertEqual(action["reason"], "Open the item menu")
        for key in ("ENTER", "APP_SWITCH"):
            self.assertEqual(validate_action({"action": "keyevent", "key": key}, 10, 20),
                             {"action": "keyevent", "key": key, "coords": [], "wait_seconds": 0})

    def test_invalid_fields_coordinates_durations_and_keys_never_execute(self):
        invalid = [
            {"action": "long_press", "coords": coords}
            for coords in ([], [0], [0, 0, 0, 0], [-1, 0], [10, 0], [0, 20],
                           [0, True], [0, 1.5], [0, "1;id"])
        ]
        invalid.extend({"action": "long_press", "coords": [1, 2], "duration_ms": duration}
                       for duration in (0, -1, True, 1.5, float("nan"), float("inf"),
                                        "1000;id", None, []))
        invalid.extend({"action": "keyevent", "key": key}
                       for key in (None, 66, [], {}, "BOGUS", "KEYCODE_BOGUS", "289",
                                   "ENTER;id", "ENTER\ninput keyevent HOME", "$(id)"))
        invalid.extend([
            {"action": "keyevent", "key": "ENTER", "coords": [1, 2]},
            {"action": "keyevent", "key": "ENTER", "command": "id"},
            {"action": "long_press", "coords": [1, 2], "key": "ENTER"},
            {"action": "fail", "coords": []},
        ])
        device = AndroidDevice("fake-device", width=10, height=20)
        with patch("resumebench.devices.android.subprocess.run") as process:
            for action in invalid:
                with self.subTest(action=action), self.assertRaises(ValueError):
                    device.execute(action)
            process.assert_not_called()

    def test_fail_is_a_coordinate_free_agent_terminal_only(self):
        self.assertEqual(validate_action({"action": "FAIL", "coords": [], "reason": "Blocked"},
                                         10, 20, allow_done=True),
                         {"action": "fail", "coords": [], "reason": "Blocked", "wait_seconds": 0})
        for action in ({"action": "fail", "coords": [1, 2]},
                       {"action": "fail", "key": "ENTER"}):
            with self.subTest(action=action), self.assertRaises(ValueError):
                validate_action(action, 10, 20, allow_done=True)
        with self.assertRaises(ValueError):
            validate_action({"action": "fail"}, 10, 20)

    def test_android_and_appium_long_press_use_stationary_adb_swipe(self):
        for backend in (AndroidDevice, AppiumDevice):
            for duration in (None, 1250):
                with self.subTest(backend=backend.__name__, duration=duration):
                    action = {"action": "long_press", "coords": [120, 450]}
                    if duration is not None:
                        action["duration_ms"] = duration
                    device = backend("fake-device")
                    with patch("resumebench.devices.android.subprocess.run", return_value=success()) as process:
                        result = device.execute(action)
                    self.assertTrue(result["success"])
                    process.assert_called_once()
                    argv = process.call_args.args[0]
                    self.assertEqual(argv[:4], ["adb", "-s", "fake-device", "shell"])
                    self.assertEqual(shlex.split(argv[4]),
                                     ["input", "swipe", "120", "450", "120", "450",
                                      str(duration or 1000)])
                    self.assertNotIn("shell", process.call_args.kwargs)
                    if isinstance(device, AppiumDevice):
                        self.assertIsNone(device._driver)

    def test_android_and_appium_map_only_named_keyevents(self):
        for backend in (AndroidDevice, AppiumDevice):
            for key, code in (("ENTER", "ENTER"), ("APP_SWITCH", "APP_SWITCH"),
                              ("enter", "ENTER"), ("KEYCODE_ENTER", "ENTER"), ("BACK", "BACK")):
                with self.subTest(backend=backend.__name__, key=key):
                    device = backend("fake-device")
                    with patch("resumebench.devices.android.subprocess.run", return_value=success()) as process:
                        device.execute({"action": "keyevent", "key": key, "coords": []})
                    process.assert_called_once()
                    self.assertEqual(shlex.split(process.call_args.args[0][-1]),
                                     ["input", "keyevent", "KEYCODE_" + code])
                    if isinstance(device, AppiumDevice):
                        self.assertIsNone(device._driver)

    def test_deadline_reserves_hold_and_settle_and_bounds_command(self):
        device = AndroidDevice("fake-device")
        with patch("resumebench.devices.android.time.monotonic", return_value=100), \
                patch("resumebench.devices.android.time.sleep") as sleep, \
                patch("resumebench.devices.android.subprocess.run", return_value=success()) as process:
            cases = [
                ({"action": "long_press", "coords": [1, 2]}, 100.9),
                ({"action": "long_press", "coords": [1, 2], "wait_seconds": 0.5}, 101.4),
                ({"action": "long_press", "coords": [1, 2], "duration_ms": 30001}, 190),
                ({"action": "keyevent", "key": "ENTER"}, 99),
                ({"action": "keyevent", "key": "ENTER", "wait_seconds": 3}, 102),
            ]
            for action, deadline in cases:
                with self.subTest(action=action, deadline=deadline), self.assertRaises(DeviceError):
                    device.execute(action, deadline=deadline)
            process.assert_not_called()
            sleep.assert_not_called()
            device.execute({"action": "long_press", "coords": [1, 2], "wait_seconds": 0.5},
                           deadline=102)
            self.assertEqual(process.call_args.kwargs["timeout"], 2)
            sleep.assert_called_once_with(0.5)

    def test_extended_actions_check_deadline_after_adb_returns(self):
        for action in ({"action": "long_press", "coords": [1, 2]},
                       {"action": "keyevent", "key": "APP_SWITCH"}):
            with self.subTest(action=action):
                clock = [100.0]

                def late_command(*args, **kwargs):
                    clock[0] = 103.0
                    return success()

                with patch("resumebench.devices.android.time.monotonic", side_effect=lambda: clock[0]), \
                        patch("resumebench.devices.android.subprocess.run", side_effect=late_command) as process:
                    with self.assertRaisesRegex(DeviceError, "deadline exceeded"):
                        AndroidDevice("fake-device").execute(action, deadline=102)
                process.assert_called_once()


class AgentFailureTests(unittest.TestCase):
    # Reuse the established fake task/device fixtures without inheriting and
    # accidentally rerunning the existing runner suite in this module.
    setUp = runner_fakes.RunnerTests.setUp
    run_case = runner_fakes.RunnerTests.run_case

    def test_fail_is_counted_and_independently_evaluated_but_never_success(self):
        for status in ("true", "false", "error"):
            with self.subTest(status=status):
                checker = runner_fakes.FakeChecker({("task_target", "start"): status})
                agent = runner_fakes.FakeAgent([{"action": "fail", "reason": "Cannot continue"},
                                                 {"action": "done"}])
                device = runner_fakes.FakeDevice()
                result = self.run_case(device=device, agent=agent, checker=checker)
                self.assertEqual(result["termination_reason"], "agent_failed")
                self.assertFalse(result["agent_done"])
                self.assertIs(result["task_success"], False)
                self.assertEqual(result["task_check"]["status"], status)
                self.assertEqual(result["evaluation_status"], "error" if status == "error" else "ok")
                self.assertEqual(result["counts"]["decisions"]["task"], 1)
                self.assertEqual(result["counts"]["agent_gui_actions"], 0)
                self.assertEqual(len(agent.requests), 1)
                self.assertEqual(device.actions, [])
                self.assertEqual(result["agent_history"][-1]["action"], "fail")
                self.assertEqual(checker.calls, [("task_target", "start")])
                self.assertEqual(len(device.captures), 2)
                self.assertEqual(result["goal_satisfied_without_done"], status == "true")
                saved = json.loads((Path(result["run_dir"]) / "result.json").read_text())
                self.assertIs(saved["task_success"], False)

    def test_prefix_failure_prevents_later_entry_detection_and_takeover(self):
        agent = runner_fakes.FakeAgent([{"action": "fail"}])
        checker = runner_fakes.FakeChecker({("task_target", "start"): "true"})
        original_check = checker.check

        def check(name, state):
            if name == "entry" and agent.requests:
                self.fail("The runner polled the takeover entry after Agent failure")
            return original_check(name, state)

        checker.check = check
        with patch("resumebench.core.runner.execute_takeover") as takeover:
            result = self.run_case(device=runner_fakes.FakeDevice(), agent=agent, checker=checker,
                                   mode="takeover", prefix_max_decisions=1)
        takeover.assert_not_called()
        self.assertEqual(result["termination_reason"], "agent_failed")
        self.assertEqual(result["not_triggered_reason"], "agent_failed")
        self.assertEqual(result["takeover_status"], "NOT_TRIGGERED")
        self.assertEqual(result["counts"]["decisions"], {"task": 0, "prefix": 1, "resume": 0})
        self.assertEqual(result["counts"]["takeover_actions"], 0)
        self.assertIs(result["task_success"], False)

    def test_failure_after_takeover_is_false_even_when_task_or_resume_checks_error(self):
        for task_status, resume_status in (("true", "true"), ("error", "true"),
                                           ("true", "error"), ("error", "error")):
            with self.subTest(task_status=task_status, resume_status=resume_status):
                checks = runner_fakes.RunnerTests.successful_takeover_checks()
                checks[("task_target", "handoff")] = task_status
                checks[("resume_guard", "handoff")] = resume_status
                device = runner_fakes.FakeDevice("entry", ["handoff"])
                agent = runner_fakes.FakeAgent([{"action": "fail"}])
                result = self.run_case(device=device, agent=agent, mode="takeover",
                                       checker=runner_fakes.FakeChecker(checks))
                self.assertEqual(result["takeover_status"], "VALID")
                self.assertEqual(result["termination_reason"], "agent_failed")
                self.assertIs(result["task_success"], False)
                self.assertIs(result["recovery_success"], False)
                self.assertEqual(result["counts"]["agent_gui_actions"], 0)
                self.assertEqual(result["counts"]["takeover_actions"], 1)
                self.assertEqual(len(device.actions), 1)
                self.assertEqual(agent.requests[0]["history"], [])
                self.assertEqual(len(agent.requests), 1)
                self.assertEqual(set(agent.requests[0]["observation"]),
                                 {"xml", "screenshot", "width", "height"})

    def test_failure_survives_terminal_capture_exception(self):
        for mode in ("no_takeover", "takeover"):
            with self.subTest(mode=mode):
                device = (runner_fakes.FakeDevice("entry", ["handoff"]) if mode == "takeover"
                          else runner_fakes.FakeDevice())

                class FailingCaptureAgent(runner_fakes.FakeAgent):
                    def decide(self, *args):
                        decision = super().decide(*args)
                        device.capture_error = DeviceError("Terminal capture unavailable")
                        return decision

                result = self.run_case(device=device, agent=FailingCaptureAgent([{"action": "fail"}]),
                                       mode=mode, checker=runner_fakes.FakeChecker(
                                           runner_fakes.RunnerTests.successful_takeover_checks()))
                self.assertEqual(result["termination_reason"], "agent_failed")
                self.assertIs(result["task_success"], False)
                self.assertFalse(result["agent_done"])
                self.assertEqual(result["evaluation_status"], "error")
                self.assertEqual(result["error"]["type"], "DeviceError")
                if mode == "takeover":
                    self.assertIs(result["recovery_success"], False)

    def test_fail_on_twentieth_decision_preserves_reason_in_each_agent_phase(self):
        for phase in ("task", "prefix", "resume"):
            with self.subTest(phase=phase):
                mode = "no_takeover" if phase == "task" else "takeover"
                device = (runner_fakes.FakeDevice("entry", ["handoff"]) if phase == "resume"
                          else runner_fakes.FakeDevice())
                checks = runner_fakes.RunnerTests.successful_takeover_checks()
                checks[("task_target", "start")] = "true"
                agent = runner_fakes.FakeAgent([{"action": "back"}] * 19 +
                                               [{"action": "fail"}, {"action": "done"}])
                phase_budgets = ({"prefix_max_decisions": 20, "resume_max_decisions": 20}
                                 if mode == "takeover" else {})
                result = self.run_case(device=device, agent=agent, checker=runner_fakes.FakeChecker(checks),
                                       mode=mode, **phase_budgets)
                self.assertEqual(result["termination_reason"], "agent_failed")
                self.assertEqual(sum(result["counts"]["decisions"].values()), 20)
                self.assertEqual(result["counts"]["decisions"][phase], 20)
                self.assertEqual(result["counts"]["agent_gui_actions"], 19)
                self.assertEqual(len(agent.requests), 20)
                self.assertEqual(len(agent.actions), 1)
                self.assertIs(result["task_success"], False)
                if phase == "resume":
                    self.assertIs(result["recovery_success"], False)
                elif phase == "prefix":
                    self.assertEqual(result["takeover_status"], "NOT_TRIGGERED")

    def test_malformed_fail_is_invalid_output_and_consumes_one_decision(self):
        agent = runner_fakes.FakeAgent([{"action": "fail", "coords": [1, 2]}, {"action": "fail"}])
        device = runner_fakes.FakeDevice()
        result = self.run_case(device=device, agent=agent, checker=runner_fakes.FakeChecker())
        self.assertEqual(result["termination_reason"], "agent_failed")
        self.assertEqual(result["counts"]["decisions"]["task"], 2)
        self.assertEqual(len(result["agent_history"]), 1)
        self.assertEqual(device.actions, [])

    def test_new_gui_actions_share_existing_decision_and_action_accounting(self):
        actions = [{"action": "long_press", "coords": [1, 2]},
                   {"action": "keyevent", "key": "ENTER"},
                   {"action": "keyevent", "key": "APP_SWITCH"}]
        device = runner_fakes.FakeDevice()
        agent = runner_fakes.FakeAgent(actions + [{"action": "done"}])
        result = self.run_case(device=device, agent=agent,
                               checker=runner_fakes.FakeChecker({("task_target", "start"): "true"}))
        self.assertTrue(result["task_success"])
        self.assertEqual(result["counts"]["decisions"]["task"], 4)
        self.assertEqual(result["counts"]["agent_gui_actions"], 3)
        self.assertEqual([action["action"] for action in device.actions],
                         ["long_press", "keyevent", "keyevent"])
        self.assertEqual(device.actions[0]["duration_ms"], 1000)
        self.assertEqual(len(agent.requests[-1]["history"]), 3)


if __name__ == "__main__":
    unittest.main()

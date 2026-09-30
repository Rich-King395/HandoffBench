"""Wait deadlines explain capture failures without changing takeover actions."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from resumebench.core.takeover import execute_takeover
from resumebench.devices.android import DeviceError


class Clock:
    def __init__(self):
        self.now = 0.0

    def sleep(self, seconds):
        self.now += seconds


class Device:
    def __init__(self, clock, observations):
        self.clock = clock
        self.observations = iter([(0, "entry"), *observations])
        self.captures, self.actions = [], []

    def capture(self, *, deadline):
        self.captures.append({"started": self.clock.now, "deadline": deadline})
        seconds, observation = next(self.observations)
        self.clock.now += seconds
        if isinstance(observation, Exception):
            raise observation
        return {"page": observation}

    def execute_control(self, action, *, deadline):
        self.actions.append(deepcopy(action))
        return {"success": True}


class Recorder:
    def __init__(self):
        self.events = []

    def capture(self, device, *, deadline, **kwargs):
        return device.capture(deadline=deadline)

    def execute_control(self, device, action, *, deadline):
        return device.execute_control(action, deadline=deadline)

    def event(self, name, payload, **kwargs):
        self.events.append({"event": name, "payload": deepcopy(payload), **kwargs})


class Checker:
    @staticmethod
    def check(name, state):
        return {"status": "true" if name == state["page"] else "false"}


class FlowWaitDiagnosticsTests(unittest.TestCase):
    def flow(self, *, branches=False, wait_timeout=1, flow_timeout=10):
        return {
            "timeout_seconds": flow_timeout, "before_check": "entry", "after_check": "gallery",
            "initial_state": "entry", "max_transitions": 1,
            "locators": {"open": {"by": "id", "value": "open"}},
            "states": {
                "entry": {"check": "entry", "action": {"op": "click", "target": "open"},
                          "next": ["gallery", "other"] if branches else "gallery",
                          "timeout_seconds": wait_timeout},
                # The source owns branch selection; a candidate's shorter
                # timeout applies only after that candidate is selected.
                "gallery": {"check": "gallery", "terminal": True,
                            "timeout_seconds": 0.01 if branches else wait_timeout},
                "other": {"check": "other", "terminal": True, "timeout_seconds": 0.01},
            },
        }

    def execute(self, observations, **kwargs):
        clock = Clock()
        device, recorder = Device(clock, observations), Recorder()
        with patch("resumebench.core.takeover.time.monotonic", side_effect=lambda: clock.now), \
                patch("resumebench.core.takeover.time.sleep", side_effect=clock.sleep):
            result = execute_takeover(device=device, checker=Checker(),
                                      flow=self.flow(**kwargs), recorder=recorder)
        return result, device, recorder, clock

    def assert_one_action(self, result, device):
        self.assertEqual(device.actions, [{"op": "click", "target": {"by": "id", "value": "open"}}])
        self.assertEqual(len(result["actions"]), 1)
        self.assertTrue(result["actions"][0]["completed"])
        self.assertEqual(result["agent_calls"], 0)

    def test_capture_failure_at_wait_deadline_preserves_last_checks_and_cause(self):
        class ReadTimeoutError(Exception):
            pass

        for branches in (False, True):
            with self.subTest(branches=branches):
                failure = DeviceError("Appium screenshot failed (ReadTimeoutError)")
                failure.__cause__ = ReadTimeoutError("private remote details")
                result, device, recorder, clock = self.execute(
                    [(0.4, "wrong"), (0.1, failure)], branches=branches)
                label = "Successor selection" if branches else "State gallery wait"
                self.assertEqual(result["status"], "TAKEOVER_INVALID")
                self.assertEqual(result["error"], {
                    "type": "TimeoutError", "message": f"{label} exceeded its deadline",
                    "cause_type": "DeviceError"})
                expected_checks = {"gallery": {"status": "false"}}
                if branches:
                    expected_checks["other"] = {"status": "false"}
                self.assertEqual(result["wait_failure"], {
                    "label": label, "deadline": 1, "deadline_exceeded": True,
                    "last_checks": expected_checks,
                    "capture_error": {"type": "DeviceError", "message": str(failure),
                                      "cause_type": "ReadTimeoutError"}})
                failures = [event for event in recorder.events if event["event"] == "flow_wait_failure"]
                self.assertEqual(len(failures), 1)
                self.assertEqual(failures[0]["payload"], result["wait_failure"])
                self.assertEqual((failures[0]["actor"], failures[0]["phase"]), ("evaluator", "takeover"))
                self.assertNotIn("private remote details", str(result))
                self.assertEqual([capture["deadline"] for capture in device.captures], [10, 1, 1])
                self.assertAlmostEqual(device.captures[-1]["started"], 0.9)
                self.assertEqual(clock.now, 1)
                self.assert_one_action(result, device)

    def test_device_failure_before_deadline_keeps_its_original_classification(self):
        for branches in (False, True):
            for error_type in (DeviceError, RuntimeError, TimeoutError):
                with self.subTest(branches=branches, error_type=error_type.__name__):
                    failure = error_type("connection failed before wait deadline")
                    result, device, _, clock = self.execute(
                        [(0.4, "wrong"), (0.05, failure)], branches=branches)
                    self.assertEqual(result["status"], "TAKEOVER_INVALID")
                    self.assertEqual(result["error"], {"type": error_type.__name__, "message": str(failure)})
                    self.assertFalse(result["wait_failure"]["deadline_exceeded"])
                    self.assertEqual(result["wait_failure"]["capture_error"], result["error"])
                    self.assertLess(clock.now, 1)
                    self.assertEqual(len(device.captures), 3)
                    self.assert_one_action(result, device)

    def test_last_fraction_of_a_second_can_still_observe_a_valid_successor(self):
        for branches in (False, True):
            with self.subTest(branches=branches):
                result, device, recorder, clock = self.execute(
                    [(0.4, "wrong"), (0.05, "gallery")], branches=branches)
                self.assertEqual(result["status"], "VALID")
                self.assertEqual(result["visited_states"], ["entry", "gallery"])
                self.assertAlmostEqual(clock.now, 0.95)
                self.assertEqual(len(device.captures), 3)
                self.assertEqual([capture["deadline"] for capture in device.captures], [10, 1, 1])
                self.assertNotIn("wait_failure", result)
                self.assertFalse(any(event["event"] == "flow_wait_failure" for event in recorder.events))
                self.assert_one_action(result, device)

    def test_first_wait_capture_failure_does_not_reuse_the_entry_check(self):
        for branches in (False, True):
            with self.subTest(branches=branches):
                result, device, _, _ = self.execute([(1, DeviceError("capture expired"))], branches=branches)
                self.assertEqual(result["error"]["type"], "TimeoutError")
                self.assertEqual(result["wait_failure"]["last_checks"], {})
                self.assertEqual(len(device.captures), 2)
                self.assert_one_action(result, device)

    def test_flow_deadline_still_caps_the_wait_deadline(self):
        for branches in (False, True):
            with self.subTest(branches=branches):
                result, device, _, clock = self.execute(
                    [(0.25, "wrong"), (0.125, DeviceError("capture expired"))],
                    branches=branches, flow_timeout=0.875)
                self.assertEqual(result["error"]["type"], "TimeoutError")
                self.assertEqual(result["wait_failure"]["deadline"], 0.875)
                self.assertEqual([capture["deadline"] for capture in device.captures], [0.875, 0.875, 0.875])
                self.assertAlmostEqual(clock.now, 0.875)
                self.assert_one_action(result, device)

    def test_sleep_reaching_deadline_records_last_false_without_another_capture(self):
        for branches in (False, True):
            with self.subTest(branches=branches):
                result, device, _, clock = self.execute([(0.5, "wrong")], branches=branches)
                self.assertEqual(result["error"]["type"], "TimeoutError")
                self.assertTrue(result["wait_failure"]["deadline_exceeded"])
                self.assertEqual(result["wait_failure"]["last_checks"]["gallery"], {"status": "false"})
                self.assertNotIn("capture_error", result["wait_failure"])
                self.assertEqual(len(device.captures), 2)
                self.assertEqual(clock.now, 1)
                self.assert_one_action(result, device)

    def test_successful_capture_returning_after_deadline_does_not_accept_a_match(self):
        for branches in (False, True):
            with self.subTest(branches=branches):
                result, device, _, clock = self.execute([(1.1, "gallery")], branches=branches)
                self.assertEqual(result["status"], "TAKEOVER_INVALID")
                self.assertEqual(result["error"]["type"], "TimeoutError")
                self.assertEqual(result["visited_states"], ["entry"])
                self.assertTrue(result["wait_failure"]["deadline_exceeded"])
                self.assertEqual(result["wait_failure"]["last_checks"]["gallery"], {"status": "true"})
                self.assertNotIn("capture_error", result["wait_failure"])
                self.assertEqual(len(device.captures), 2)
                self.assertEqual(clock.now, 1.1)
                self.assert_one_action(result, device)


if __name__ == "__main__":
    unittest.main()

"""Explicit post-action settling observes late UI changes without mutation retries."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from resumebench.core.config import ConfigError, _flows
from resumebench.core.takeover import execute_takeover


class Clock:
    def __init__(self, oversleep=0):
        self.now, self.oversleep, self.sleeps = 0.0, oversleep, []

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds + self.oversleep


class Device:
    def __init__(self, clock, *, late_popup=False, action_seconds=0):
        self.clock, self.late_popup, self.action_seconds = clock, late_popup, action_seconds
        self.actions, self.captures, self.phase = [], [], "entry"

    def capture(self):
        page = self.phase
        if self.phase == "menu" and self.late_popup and self.clock.now >= 1:
            page = "popup"
        state = {"page": page, "frame": len(self.captures), "time": self.clock.now}
        self.captures.append(state)
        return state

    def execute(self, action):
        self.actions.append(deepcopy(action))
        self.clock.now += self.action_seconds
        self.phase = "menu" if len(self.actions) == 1 and self.late_popup else "end"
        return {"success": True}


class Recorder:
    def __init__(self):
        self.events = []

    def event(self, name, payload, **kwargs):
        self.events.append({"event": name, "payload": deepcopy(payload), **kwargs})

    def capture(self, device, **kwargs):
        return device.capture()

    def execute_control(self, device, action, **kwargs):
        return device.execute(action)


class Checker:
    names = {"entry", "menu", "popup", "end"}

    @staticmethod
    def required_evidence(names):
        return set()

    @staticmethod
    def check(name, state):
        return {"status": "true" if name == state["page"] else "false"}


class FlowSettleTests(unittest.TestCase):
    def flow(self, *, settle=None, branches=False, timeout=20, state_timeout=5):
        states = {"entry": {"check": "entry", "action": {"op": "click", "target": "open"},
                  "next": ["menu", "popup"] if branches else "end", "timeout_seconds": state_timeout},
                  "end": {"check": "end", "terminal": True}}
        if settle is not None:
            states["entry"]["settle_seconds"] = settle
        if branches:
            for name in ("menu", "popup"):
                states[name] = {"check": name, "action": {"op": "click", "target": name}, "next": "end"}
        return {"timeout_seconds": timeout, "before_check": "entry", "after_check": "end",
                "initial_state": "entry", "max_transitions": 2 if branches else 1, "states": states}

    def validate(self, flow):
        return _flows({"version": 2, "locators_file": "locators.yaml", "flows": {"f": flow}},
            Checker(), {name: {"by": "id", "value": name} for name in ("open", "menu", "popup")})["f"]

    def execute(self, flow, *, late_popup=False, action_seconds=0, oversleep=0):
        clock = Clock(oversleep)
        device = Device(clock, late_popup=late_popup, action_seconds=action_seconds)
        recorder = Recorder()
        with patch("resumebench.core.takeover.time.monotonic", side_effect=lambda: clock.now), \
                patch("resumebench.core.takeover.time.sleep", side_effect=clock.sleep):
            result = execute_takeover(device=device, checker=Checker(), flow=self.validate(flow), recorder=recorder)
        return result, device, recorder, clock

    def test_configuration_rejects_invalid_waits_and_terminal_even_with_zero(self):
        for value in (True, False, -0.01, 10.01, float("nan"), float("inf"), "2", None):
            flow = self.flow()
            flow["states"]["entry"]["settle_seconds"] = value
            with self.subTest(value=value), self.assertRaises(ConfigError):
                self.validate(flow)
        for flow in (self.flow(settle=3,state_timeout=2), self.flow(settle=4,timeout=3,state_timeout=3)):
            with self.assertRaises(ConfigError): self.validate(flow)
        flow = self.flow(settle=0)
        flow["states"]["end"]["settle_seconds"] = 0
        with self.assertRaisesRegex(ConfigError,"terminal"):
            self.validate(flow)
        self.validate(self.flow(settle=10,state_timeout=10))
        self.validate(self.flow(settle=0))

    def test_absent_or_zero_preserves_immediate_fresh_successor_without_sleep(self):
        for wait in (None,0):
            with self.subTest(wait=wait):
                result,device,recorder,clock = self.execute(self.flow(settle=wait))
                self.assertEqual(result["status"],"VALID")
                self.assertEqual(clock.sleeps,[])
                self.assertEqual(len(device.actions),1)
                self.assertEqual([s["frame"] for s in device.captures],[0,1])
                self.assertFalse(any(e["event"].startswith("flow_settle") for e in recorder.events))

    def test_settle_observes_late_popup_from_a_fresh_frame_and_never_repeats_open(self):
        result,device,recorder,clock = self.execute(self.flow(settle=2,branches=True),late_popup=True)
        self.assertEqual(result["status"],"VALID")
        self.assertEqual(result["visited_states"],["entry","popup","end"])
        self.assertEqual([a["target"]["value"] for a in device.actions],["open","popup"])
        self.assertEqual(clock.sleeps,[2])
        self.assertEqual(device.captures[1],{"page":"popup","frame":1,"time":2})
        events = [e for e in recorder.events if e["event"].startswith("flow_settle")]
        self.assertEqual([e["event"] for e in events],["flow_settle_start","flow_settle_end"])
        self.assertTrue(all(e["actor"] == "evaluator" and e["phase"] == "takeover" for e in events))
        self.assertTrue(events[-1]["payload"]["completed"])
        self.assertEqual(events[-1]["payload"]["elapsed_seconds"],2)
        # With no explicit wait the immediate menu is selected, confirming that
        # the popup result above comes from the later observation.
        immediate,device,_,clock = self.execute(self.flow(branches=True),late_popup=True)
        self.assertEqual(immediate["visited_states"],["entry","menu","end"])
        self.assertEqual(clock.sleeps,[])

    def test_remaining_flow_budget_insufficient_stops_before_capture_or_next_action(self):
        result,device,recorder,clock = self.execute(self.flow(settle=2,timeout=3,state_timeout=3),action_seconds=2)
        self.assertEqual(result["status"],"TAKEOVER_INVALID")
        self.assertEqual(result["error"]["type"],"TimeoutError")
        self.assertEqual(len(device.actions),1)
        self.assertEqual(len(device.captures),1)
        self.assertEqual(clock.sleeps,[])
        self.assertFalse(next(e for e in recorder.events if e["event"]=="flow_settle_end")["payload"]["completed"])

    def test_sleep_overrun_is_timeout_without_successor_or_second_mutation(self):
        result,device,_,clock = self.execute(self.flow(settle=2,timeout=3,state_timeout=3),oversleep=5)
        self.assertEqual(result["status"],"TAKEOVER_INVALID")
        self.assertEqual(result["error"]["type"],"TimeoutError")
        self.assertEqual(clock.sleeps,[2])
        self.assertEqual(len(device.actions),1)
        self.assertEqual(len(device.captures),1)

    def test_linear_successor_also_captures_after_wait(self):
        result,device,_,clock = self.execute(self.flow(settle=.25))
        self.assertEqual(result["status"],"VALID")
        self.assertEqual(clock.sleeps,[.25])
        self.assertEqual(device.captures[1]["time"],.25)
        self.assertEqual(len(device.actions),1)


if __name__ == "__main__": unittest.main()

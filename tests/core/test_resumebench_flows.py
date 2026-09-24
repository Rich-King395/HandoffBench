"""State waits, bounded transitions and standalone replay ownership."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from resumebench.core.runner import RunRecorder, run_task
from resumebench.core.takeover import execute_takeover, scroll_evidence
from tests.core.test_resumebench_runner import FakeAgent, FakeChecker, FakeDevice


class FlowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.flow = {
            "timeout_seconds": 5, "before_check": "entry", "after_check": "end",
            "initial_state": "entry", "max_transitions": 1,
            "locators": {"photo": {"by": "accessibility_id", "value": "Photo"}},
            "states": {
                "entry": {"check": "entry", "action": {"op": "click", "target": "photo"}, "next": "end"},
                "end": {"check": "end", "terminal": True, "timeout_seconds": 0.01},
            },
        }
        self.checker = FakeChecker({("entry", "entry"): "true", ("end", "end"): "true"})

    def execute(self, device, checker=None, flow=None):
        return execute_takeover(device=device, checker=checker or self.checker,
                                flow=flow or self.flow,
                                recorder=RunRecorder(Path(self.temp.name) / "run"))

    def test_wrong_entry_executes_no_action(self):
        device = FakeDevice("elsewhere")
        result = self.execute(device)
        self.assertEqual(result["status"], "TAKEOVER_INVALID")
        self.assertEqual(device.actions, [])

    def test_drag_resolves_both_declared_locators_without_extra_agent_action(self):
        flow = deepcopy(self.flow)
        flow["locators"]["destination"] = {"by": "id", "value": "destination"}
        flow["states"]["entry"]["action"] = {"op": "drag", "target": "photo", "destination": "destination",
                                               "destination_anchor": [.5, .75]}
        device = FakeDevice("entry", ["end"])
        result = self.execute(device, flow=flow)
        self.assertEqual(result["status"], "VALID")
        self.assertEqual(len(device.actions), 1)
        self.assertEqual(result["actions"][0]["action"], {"op": "drag",
            "target": flow["locators"]["photo"], "destination": flow["locators"]["destination"],
            "destination_anchor": [.5, .75]})

    def test_waits_for_expected_page_without_repeating_mutation(self):
        class LoadingDevice(FakeDevice):
            def capture(self, directory, deadline=None):
                result = super().capture(directory, deadline)
                if self.state == "loading":
                    self.state = "end"
                return result
        device = LoadingDevice("entry", ["loading"])
        with patch("resumebench.core.takeover.time.sleep"):
            result = self.execute(device)
        self.assertEqual(result["status"], "VALID")
        self.assertEqual(len(device.actions), 1)
        self.assertIn({"label": "end", "check": "end", "status": "false"}, result["checks"])

    def test_unreached_state_times_out_after_one_action(self):
        device = FakeDevice("entry", ["wrong"])
        result = self.execute(device)
        self.assertEqual(result["status"], "TAKEOVER_INVALID")
        self.assertEqual(result["error"]["type"], "TimeoutError")
        self.assertEqual(len(device.actions), 1)

    def test_check_error_stops_without_guessing_or_retry(self):
        device = FakeDevice("entry", ["broken"])
        checker = FakeChecker({("entry", "entry"): "true", ("end", "broken"): "error"})
        result = self.execute(device, checker)
        self.assertEqual(result["status"], "TAKEOVER_INVALID")
        self.assertIn("cannot be verified", result["error"]["message"])
        self.assertEqual(len(device.actions), 1)

    def test_runtime_transition_guard_even_for_unvalidated_input(self):
        flow = deepcopy(self.flow)
        flow["states"]["entry"]["next"] = "entry"
        device = FakeDevice("entry")
        result = self.execute(device, flow=flow)
        self.assertEqual(result["status"], "TAKEOVER_INVALID")
        self.assertIn("max_transitions", result["error"]["message"])
        self.assertEqual(len(device.actions), 1)

    def test_replay_only_never_calls_agent_or_scores_recovery(self):
        task = {"id": 1, "description": "Public goal", "rule_key": "goal",
                "environment": {"width": 1080, "height": 2400}}
        scenario = {"id": "private", "task_id": 1, "entry_check": "entry",
                    "prefix_max_decisions": 1, "resume_max_decisions": 1,
                    "resume_checks": ["goal"]}
        agent = FakeAgent([])
        result = run_task(task=task, scenario=scenario, flow=self.flow, mode="takeover",
                          device=FakeDevice("entry", ["end"]), agent=agent, checker=self.checker,
                          run_dir=Path(self.temp.name) / "replay", takeover_only=True)
        self.assertEqual(result["termination_reason"], "takeover_replay_only")
        self.assertEqual(result["takeover_status"], "VALID")
        self.assertEqual(agent.requests, [])
        self.assertIsNone(result["task_success"])
        self.assertIsNone(result["recovery_success"])

    def test_scroll_threshold_scales_with_container_and_requires_motion(self):
        def state(top):
            return {"xml": '<hierarchy><node resource-id="gallery" bounds="[0,0][500,1000]">'
                           f'<node content-desc="Thumbnail #2" bounds="[0,{top}][200,{top+100}]"/>'
                           '</node></hierarchy>'}
        change = {"container_resource_id": "gallery", "min_up_fraction": 0.1}
        self.assertEqual(scroll_evidence(state(500), state(300), change)["status"], "true")
        self.assertEqual(scroll_evidence(state(500), state(450), change)["status"], "false")
        self.assertEqual(scroll_evidence({"xml": "bad"}, state(300), change)["status"], "error")

    def test_same_gallery_page_waits_for_scroll_motion_without_repeating_swipe(self):
        class AnimatedDevice(FakeDevice):
            captures_after_swipe = 0

            def capture(self, directory, deadline=None):
                result = super().capture(directory, deadline)
                top = 500
                if self.actions:
                    self.captures_after_swipe += 1
                    if self.captures_after_swipe > 1:
                        top = 300
                result["xml"] = ('<hierarchy marker="entry"><node resource-id="gallery" '
                                 'bounds="[0,0][500,1000]">'
                                 f'<node content-desc="Thumbnail #2" bounds="[0,{top}][200,{top+100}]"/>'
                                 '</node></hierarchy>')
                return result
        flow = deepcopy(self.flow)
        flow["states"]["entry"]["action"] = {"op": "swipe", "target": "photo", "direction": "up", "percent": 0.5}
        flow["states"]["end"]["check"] = flow["after_check"] = "entry"
        flow["change_check"] = {"type": "thumbnail_scroll", "before_state": "entry", "after_state": "end",
                                "container_resource_id": "gallery", "min_up_fraction": 0.1}
        device = AnimatedDevice("entry")
        with patch("resumebench.core.takeover.time.sleep"):
            result = self.execute(device, flow=flow)
        self.assertEqual(result["status"], "VALID")
        self.assertEqual(len(device.actions), 1)
        self.assertEqual(device.captures_after_swipe, 2)


if __name__ == "__main__":
    unittest.main()

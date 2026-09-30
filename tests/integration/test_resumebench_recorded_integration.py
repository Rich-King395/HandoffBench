"""Compose the real runner/config/checks with recorded Android observations.

XML and UI state came from a real device; screenshots are synthetic placeholders.
Agent decisions and device state transitions are deterministic fixtures: this is neither an Agent score
nor a replayable sequence for navigating Maps. No ADB/model/network is invoked.

Optional persistent evidence:
    python tests/integration/test_resumebench_recorded_integration.py --write-evidence DIR
"""

from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resumebench.core.config import load_suite
from resumebench.devices.android import validate_action
from resumebench.core.runner import run_task
from tests.apps.maps.test_resumebench_maps_photo_flow import PHOTO_ENTRY_SELECTOR


CALIBRATION = ROOT / "tests/fixtures/recorded_inputs/maps_157"
PHOTO_TAB_CALIBRATION = ROOT / "tests/fixtures/maps_157_photo_tab"
SCOPE = "recorded_evidence_integration_not_agent_evaluation"
HOME = "27_final_home"
ENTRY = "replay01_00_entry"
EXPANDED = "photo_tab_expanded"
GALLERY = "photo_tab_gallery"
HANDOFF = "photo_tab_scrolled"
RETURNED = "22_after_replay_back"
ROUTE = "23_recovered_route"
# Use the recorded native Photos-tab branch for the prescribed click/scroll
# transitions. The legacy expanded view has only a carousel and cannot support
# these actions; retain its recordings unchanged for the terminal-state tests.
PHOTO_TAB_RECORDINGS = {EXPANDED: "expanded", GALLERY: "gallery", HANDOFF: "scrolled"}

# The home -> entry fixture deliberately abstracts the whole search sequence.
# Its text action does not claim that real Maps opens a place in one operation.
PREFIX_ACTION = {"action": "text", "coords": [400, 140], "input_text": "Golden Gate Bridge"}
RETURN_ACTION = {"action": "back"}
ROUTE_ACTION = {"action": "tap", "coords": [200, 448]}
DONE = {"action": "done"}

# Independent expectations for the declared control flow. Recorded observations
# still validate semantic state/check integration, not live Appium interaction.
CALIBRATED_ACTIONS = [
    {"op": "click", "target": {"by": "xpath",
     "value": './/android.widget.TextView[@text="Golden Gate Bridge" and @content-desc="Golden Gate Bridge" and @enabled="true"]',
     "within": {"by": "id", "value": "com.google.android.apps.maps:id/business_place_card"}}},
    {"op": "click", "target": deepcopy(PHOTO_ENTRY_SELECTOR)},
    {"op": "swipe", "target": {"by": "id", "value": "com.google.android.apps.maps:id/photo_gallery_recyclerview_id"},
     "direction": "up", "percent": 0.4, "duration_ms": 500},
]


def _execution_fields(action):
    if "op" in action:
        return deepcopy(action)
    normalized = validate_action(action, 1080, 2400)
    return {key: value for key, value in normalized.items()
            if key not in {"target", "thought", "reason", "meaning"}}


class RecordedDevice:
    """Each execute advances a prescribed fixture; each capture is a fresh copy."""

    def __init__(self, initial, transitions, trace):
        self.current = initial
        self.transitions = deepcopy(transitions)
        self.trace = trace
        self.actions = []
        self.captures = []
        self.event_callback = None

    def execute_control(self, action, *, deadline=None):
        return self.execute(action, deadline=deadline)

    def execute(self, action, *, deadline=None):
        if not self.transitions:
            raise AssertionError("Unexpected extra GUI action")
        expected, next_capture, scripted = self.transitions[0]
        observed = _execution_fields(action)
        if observed != _execution_fields(expected):
            raise AssertionError(f"Unexpected action for fixture transition: {observed!r}")
        if scripted != (deadline is not None):
            raise AssertionError("Script actions must receive the script deadline")
        self.transitions.pop(0)
        record = {"action": deepcopy(action), "from": self.current, "to": next_capture,
                  "scripted": scripted, "received_deadline": deadline is not None}
        self.actions.append(record)
        self.trace.append({"event": "execute", **record})
        self.current = next_capture
        # Delays are validated above but never slept in this offline fixture.
        return {"success": True, "scope": SCOPE}

    def capture(self, directory, *, deadline=None):
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=False)
        if self.current in PHOTO_TAB_RECORDINGS:
            recording = PHOTO_TAB_RECORDINGS[self.current]
            xml_source = PHOTO_TAB_CALIBRATION / (recording + ".xml")
            state_source = PHOTO_TAB_CALIBRATION / (recording + ".json")
        else:
            source = CALIBRATION / "captures" / self.current
            xml_source, state_source = source / "ui.xml", source / "state.json"
        shutil.copyfile(xml_source, directory / "ui.xml")
        shutil.copyfile(state_source, directory / "state.json")
        shutil.copyfile(CALIBRATION / "observation.png", directory / "screen.png")
        state = json.loads((directory / "state.json").read_text())
        state.update(xml=(directory / "ui.xml").read_text(),
                     screenshot=str(directory / "screen.png"), width=1080, height=2400,
                     source_recording=self.current, fixture_scope=SCOPE)
        record = {"source": self.current, "screenshot": state["screenshot"],
                  "received_deadline": deadline is not None}
        self.captures.append(record)
        self.trace.append({"event": "capture", **record})
        return state


class ScriptedAgent:
    def __init__(self, decisions, device, trace):
        self.decisions = deepcopy(decisions)
        self.device, self.trace = device, trace
        self.requests = []

    def decide(self, observation, goal, history):
        if not self.decisions:
            raise AssertionError("Unexpected extra Agent decision")
        self.requests.append(deepcopy({"observation": observation, "goal": goal, "history": history}))
        self.trace.append({"event": "decide", "source": self.device.current})
        return self.decisions.pop(0)


def run_recorded_case(mode, run_dir):
    """Run one representative composition and return result plus fixture audit."""
    options = {"mode": mode}
    if mode == "takeover":
        options["scenario_id"] = "maps_157_inspect_place"
    suite = load_suite(ROOT / "resumebench/configs/tasks.json", **options)
    trace = []
    transitions = [(PREFIX_ACTION, ENTRY, False)]
    if mode == "takeover":
        transitions += [(action, capture, True) for action, capture in
                        zip(CALIBRATED_ACTIONS, (EXPANDED, GALLERY, HANDOFF))]
        transitions += [(RETURN_ACTION, RETURNED, False), (ROUTE_ACTION, ROUTE, False)]
        decisions = [PREFIX_ACTION, RETURN_ACTION, ROUTE_ACTION, DONE]
    else:
        transitions += [(ROUTE_ACTION, ROUTE, False)]
        decisions = [PREFIX_ACTION, ROUTE_ACTION, DONE]
    device = RecordedDevice(HOME, transitions, trace)
    agent = ScriptedAgent(decisions, device, trace)
    maps_task = next(task for task in suite["tasks"] if task["id"] == 157)
    result = run_task(task=maps_task, mode=mode, device=device, agent=agent,
                      checker=suite["checks"], run_dir=run_dir,
                      scenario=suite["scenario"], flow=suite["flow"],
                      settle_seconds=0, metadata={
                          "scope": SCOPE, "agent": "deterministic_fixture",
                          "device": "recorded_observations_only", "model_calls": 0, "adb_calls": 0,
                          "calibration_source": str(CALIBRATION),
                          "photo_tab_calibration_source": str(PHOTO_TAB_CALIBRATION),
                          "limitations": "Agent transitions are synthetic fixture edges; no live device replay or Agent performance evaluation.",
                      })
    audit = {"scope": SCOPE, "actions": device.actions, "captures": device.captures,
             "trace": trace, "agent_requests": agent.requests,
             "unused_device_transitions": len(device.transitions), "unused_agent_decisions": len(agent.decisions)}
    return result, audit


def write_recorded_smoke(output_parent):
    """Persist two inspectable runs under a unique directory, never overwrite."""
    parent = Path(output_parent).resolve()
    parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    directory = Path(tempfile.mkdtemp(prefix=f"{stamp}-", dir=parent))
    summary = {"scope": SCOPE, "model_calls": 0, "adb_calls": 0, "runs": [],
               "note": "Only observations are recorded device evidence. Fixture success does not measure GUI Agent task or recovery ability."}
    for mode in ("no_takeover", "takeover"):
        result, audit = run_recorded_case(mode, directory / mode)
        (directory / mode / "fixture_audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n")
        summary["runs"].append({"mode": mode, "run_dir": result["run_dir"],
                                "termination_reason": result["termination_reason"],
                                "fixture_task_success": result["task_success"],
                                "fixture_recovery_success": result["recovery_success"],
                                "counts": result["counts"]})
    (directory / "metadata.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    if any(not item["fixture_task_success"]
           or (item["mode"] == "takeover" and item["fixture_recovery_success"] is not True)
           for item in summary["runs"]):
        raise AssertionError(f"Recorded smoke failed; inspect {directory}")
    return directory


class RecordedIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_no_takeover_uses_real_goal_check_without_loading_script(self):
        result, audit = run_recorded_case("no_takeover", self.root / "normal")
        self.assertTrue(result["task_success"])
        self.assertIsNone(result["recovery_success"])
        self.assertEqual(result["takeover_status"], "NOT_APPLICABLE")
        self.assertEqual(result["counts"], {"decisions": {"task": 3, "prefix": 0, "resume": 0},
                                             "agent_gui_actions": 2, "takeover_actions": 0})
        self.assertEqual([item["source"] for item in audit["trace"] if item["event"] == "decide"],
                         [HOME, ENTRY, ROUTE])
        self.assertEqual(audit["unused_device_transitions"], 0)
        self.assertEqual(audit["unused_agent_decisions"], 0)
        snapshot = json.loads((Path(result["run_dir"]) / "config.json").read_text())
        self.assertIsNone(snapshot["scenario"])
        self.assertIsNone(snapshot["flow"])
        self.assertEqual(snapshot["metadata"]["scope"], SCOPE)

    def test_takeover_actual_xml_scroll_and_fresh_private_public_boundary(self):
        result, audit = run_recorded_case("takeover", self.root / "takeover")
        self.assertEqual(result["termination_reason"], "agent_done")
        self.assertEqual(result["takeover_status"], "VALID")
        self.assertTrue(result["task_success"])
        self.assertTrue(result["recovery_success"])
        self.assertEqual(result["counts"], {"decisions": {"task": 0, "prefix": 1, "resume": 3},
                                             "agent_gui_actions": 3, "takeover_actions": 3})
        self.assertEqual(result["takeover"]["agent_calls"], 0)
        self.assertEqual(result["takeover"]["change_check"]["status"], "true")
        self.assertGreater(len(result["takeover"]["change_check"]["moved"]), 0)
        self.assertEqual(audit["unused_device_transitions"], 0)
        self.assertEqual(audit["unused_agent_decisions"], 0)
        self.assertEqual([item["source"] for item in audit["trace"] if item["event"] == "decide"],
                         [HOME, HANDOFF, RETURNED, ROUTE])
        script_executions = [i for i, item in enumerate(audit["trace"])
                             if item["event"] == "execute" and item["scripted"]]
        self.assertFalse(any(item["event"] == "decide"
                             for item in audit["trace"][script_executions[0]:script_executions[-1] + 1]))
        requests = audit["agent_requests"]
        self.assertEqual(len(requests[1]["history"]), 1)
        self.assertEqual(requests[1]["history"][0]["action"], "text")
        self.assertEqual(requests[1]["history"][0]["input_text"], "Golden Gate Bridge")
        self.assertEqual(requests[0]["goal"], requests[1]["goal"])
        for request in requests:
            self.assertEqual(set(request["observation"]), {"xml", "screenshot", "width", "height"})
            self.assertIn("observations", Path(request["observation"]["screenshot"]).parts)
        for private_text in ("maps_157_open_photos", "maps_157_inspect_place", "after_check",
                             "thumbnail_scroll", "View destination photographs"):
            self.assertNotIn(private_text, repr(requests))
        handoff_captures = [item for item in audit["captures"] if item["source"] == HANDOFF]
        self.assertEqual(len(handoff_captures), 2)
        self.assertIn("private", Path(handoff_captures[0]["screenshot"]).parts)
        self.assertNotEqual(handoff_captures[0]["screenshot"], handoff_captures[1]["screenshot"])
        self.assertEqual(requests[1]["observation"]["screenshot"], handoff_captures[1]["screenshot"])
        # Identical placeholder bytes live in distinct captures; private snapshots
        # are never recycled as the Agent's observation object or filename.
        self.assertEqual(Path(handoff_captures[0]["screenshot"]).read_bytes(),
                         Path(handoff_captures[1]["screenshot"]).read_bytes())

    def test_all_recorded_terminal_views_keep_failure_and_unknown_separate(self):
        suite = load_suite(ROOT / "resumebench/configs/tasks.json", mode="no_takeover")
        maps_task = next(task for task in suite["tasks"] if task["id"] == 157)
        rows = json.loads((CALIBRATION / "offline_summary.json").read_text())["table"]
        self.assertEqual(len(rows), 37)
        supported_wrong = {"09_wrong_mode_walking", "10_reversed_route", "13_wrong_origin", "18_wrong_destination_route"}
        counts = {"true": 0, "false": 0, "error": 0}
        for row in rows:
            with self.subTest(capture=row["capture"]):
                trace = []
                device = RecordedDevice(row["capture"], [], trace)
                agent = ScriptedAgent([DONE], device, trace)
                result = run_task(task=maps_task, mode="no_takeover", device=device,
                                  agent=agent, checker=suite["checks"],
                                  run_dir=self.root / row["capture"], metadata={"scope": SCOPE})
                expected = "true" if row["route"] == "true" else "false" if row["capture"] in supported_wrong else "error"
                self.assertEqual(result["task_check"]["status"], expected)
                self.assertIs(result["task_success"], None if expected == "error" else expected == "true")
                self.assertTrue(result["agent_done"])
                self.assertEqual(result["counts"]["decisions"]["task"], 1)
                counts[expected] += 1
        self.assertEqual(counts, {"true": 2, "false": 4, "error": 31})


if __name__ == "__main__":
    if "--write-evidence" in sys.argv:
        import argparse
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--write-evidence", required=True, type=Path)
        args = parser.parse_args()
        print(write_recorded_smoke(args.write_evidence))
    else:
        unittest.main()

"""Registered Calendar-2006 guards; synthetic variants are not calibration."""

from tests.paths import PROJECT_ROOT
from copy import deepcopy
import json
import hashlib
from pathlib import Path
import tempfile
import unittest
import yaml
import xml.etree.ElementTree as ET

from resumebench.evaluation.checks import Checker
from resumebench.core.config import load_suite
from scripts.calendar.prepare_calendar_2006 import PREFIX, inspect_editor, inspect_saved_detail
from tests.apps.calendar.test_resumebench_calendar_reschedule_preparation import edit_observation, inventory, mutate_observation, observation

ROOT = PROJECT_ROOT
RECORDED = ROOT / "tests/fixtures/calendar_2006"


def recorded_observation(name):
    state = json.loads((RECORDED / (name + ".json")).read_text())
    state["xml"] = (RECORDED / (name + ".xml")).read_text()
    return state


def registered_task_fragment():
    """Read deployed files so device-calibration edits are covered by regression."""
    directory = ROOT / "resumebench/configs"
    tasks = json.loads((directory / "tasks.json").read_text())
    checks_config = yaml.safe_load((directory / "checks.yaml").read_text())
    checks = checks_config["checks"]
    scenarios = yaml.safe_load((directory / "scenarios.yaml").read_text())
    flows = yaml.safe_load((directory / "flows.yaml").read_text())["flows"]
    locators = yaml.safe_load((directory / "locators.yaml").read_text())["locators"]
    task = next(item for item in tasks["tasks"] if item["id"] == 2006)
    scenario = next(item for item in scenarios["scenarios"] if item["id"] == "calendar_2006_set_start")
    flow = flows[scenario["flow_id"]]
    # Keep complete check/locator registries because deployed rules may reuse
    # names belonging to the app rather than to this single task instance.
    return {"task": task, "checks": checks, "checks_version": checks_config["version"], "locators": locators,
            "flow": {scenario["flow_id"]: flow},
            "entry": {scenario["entry_id"]: scenarios["entries"][scenario["entry_id"]]},
            "scenario": scenario}


class CalendarRescheduleFragmentTests(unittest.TestCase):
    def setUp(self):
        self.fragment = registered_task_fragment()
        self.checker = Checker({"version": self.fragment["checks_version"], "checks": self.fragment["checks"]})
        self.editor = edit_observation()

    def test_fragment_forms_a_valid_suite_in_both_modes_without_device_access(self):
        fragment = self.fragment
        files = {
            "tasks.json": {"version": 1, "checks_file": "checks.json", "tasks": [fragment["task"]]},
            "checks.json": {"version": fragment["checks_version"], "checks": fragment["checks"]},
            "locators.json": {"version": 1, "locators": fragment["locators"]},
            "flows.json": {"version": 2, "locators_file": "locators.json", "flows": fragment["flow"]},
            "scenarios.json": {"version": 2, "flows_file": "flows.json", "entries": fragment["entry"],
                               "scenarios": [fragment["scenario"]]},
        }
        with tempfile.TemporaryDirectory() as name:
            directory = Path(name)
            for filename, data in files.items():
                (directory / filename).write_text(json.dumps(data))
            normal = load_suite(directory / "tasks.json", mode="no_takeover")
            takeover = load_suite(directory / "tasks.json", mode="takeover", scenario_id=fragment["scenario"]["id"],
                                  takeover_path=directory / "scenarios.json")
        self.assertEqual(normal["tasks"], takeover["tasks"])
        self.assertEqual(takeover["scenario"]["task_id"], 2006)
        self.assertEqual(takeover["flow"]["max_transitions"], 5)
        for state in takeover["flow"]["states"].values():
            self.assertEqual(self.checker.required_evidence([state["check"]]), set())

    def test_baseline_needs_both_original_provider_event_and_visible_schedule(self):
        provider = {**inventory(), "status": "ok", "source_authority": "content://com.android.calendar"}
        state = {**observation("saved_schedule"), "calendar_provider": provider}
        self.assertEqual(self.checker.check("calendar_2006_home", state)["status"], "true")
        state["calendar_provider"] = {**provider, "events": [], "event_count": 0}
        self.assertEqual(self.checker.check("calendar_2006_home", state)["status"], "false")

    def test_entry_allows_agent_to_have_changed_end_time_first(self):
        for end in ("10:30 AM", "4:00 PM"):
            state = mutate_observation(self.editor, lambda root: next(node for node in root.iter()
                if node.get("content-desc", "").startswith("End time:")).set("content-desc", "End time: " + end))
            with self.subTest(end=end):
                self.assertEqual(self.checker.check("calendar_2006_entry", state)["status"], "true")
                self.assertEqual(self.checker.check("calendar_2006_ready", state)["status"], "true")

    def test_handoff_does_not_assume_automatic_end_time_linkage(self):
        for end in ("10:30 AM", "3:30 PM", "4:00 PM", "9:00 PM"):
            def change(root):
                for node in root.iter():
                    if node.get("content-desc", "").startswith("Start time:"):
                        node.set("content-desc", "Start time: 3:00 PM")
                    if node.get("content-desc", "").startswith("End time:"):
                        node.set("content-desc", "End time: " + end)
            state = mutate_observation(self.editor, change)
            with self.subTest(end=end):
                self.assertEqual(self.checker.check("calendar_2006_handoff", state)["status"], "true")

    def test_missing_end_or_wrong_title_date_notes_and_all_day_do_not_pass_entry(self):
        changes = [
            lambda root: next(node for node in root.iter() if node.get("content-desc", "").startswith("End time:")).set("content-desc", ""),
            lambda root: next(node for node in root.iter() if node.get("resource-id") == PREFIX + "title").set("text", "Unrelated meeting"),
            lambda root: next(node for node in root.iter() if node.get("hint") == "Add description").set("text", "Different notes"),
            lambda root: next(node for node in root.iter() if node.get("content-desc", "").startswith("Start date:")).set("content-desc", "Start date: Tue, Sep 22, 2026"),
            lambda root: next(node for node in root.iter() if node.get("class") == "android.widget.Switch").set("checked", "true"),
        ]
        for change in changes:
            with self.subTest(change=change):
                self.assertEqual(self.checker.check("calendar_2006_entry", mutate_observation(self.editor, change))["status"], "false")

    def test_final_goal_requires_target_time_and_original_provider_identity(self):
        initial = {**inventory(), "status": "ok", "source_authority": "content://com.android.calendar"}
        final = {**inventory(state="target"), "status": "ok", "source_authority": "content://com.android.calendar"}
        state = {"calendar_provider": final, "initial_calendar_provider": initial}
        self.assertEqual(self.checker.check("calendar_2006_goal", state)["status"], "true")
        final["events"][0]["_id"] += 1
        self.assertEqual(self.checker.check("calendar_2006_goal", state)["status"], "false")
        state["calendar_provider"] = {**inventory(state="partial"), "status": "ok", "source_authority": "content://com.android.calendar"}
        self.assertEqual(self.checker.check("calendar_2006_goal", state)["status"], "false")
        state.pop("initial_calendar_provider")
        self.assertEqual(self.checker.check("calendar_2006_goal", state)["status"], "error")

    def test_real_preparation_home_detail_and_existing_editor_with_private_initial(self):
        provider = json.loads((RECORDED / "provider_initial.json").read_text())
        manifest = json.loads((RECORDED / "fixture_manifest.json").read_text())
        extracted = json.loads((RECORDED / "preparation_provider_baseline.json").read_text())["inventory"]
        self.assertEqual(provider["events"], extracted["events"])
        self.assertEqual(provider["events"][0]["_id"], manifest["event_id"])
        self.assertEqual(manifest["event_id"], 4)
        self.assertEqual(manifest["calendar_id"], 1)
        baseline = {**recorded_observation("baseline"), "calendar_provider": provider}
        self.assertEqual(self.checker.check("calendar_2006_home", baseline)["status"], "true")
        detail = inspect_saved_detail(recorded_observation("saved_detail"), provider["events"][0])
        self.assertEqual(detail["event_id"], 4)
        entry = recorded_observation("entry")
        self.assertEqual(entry["fixture_scope"], "recorded_device_evidence")
        self.assertEqual(self.checker.check("calendar_2006_entry", entry)["status"], "true")
        self.assertEqual(self.checker.check("calendar_2006_ready", entry)["status"], "true")
        self.assertEqual(inspect_editor(entry)["time_state"], "original")
        self.assertNotIn("calendar_provider", entry)

    def test_real_clock_picker_and_handoff_states_match_registered_flow_guards(self):
        for name, check in (("start_picker", "calendar_2006_start_picker"),
                            ("pm_selected", "calendar_2006_pm_selected"),
                            ("picker_target", "calendar_2006_picker_target"),
                            ("handoff", "calendar_2006_handoff")):
            with self.subTest(name=name):
                self.assertEqual(self.checker.check(check, recorded_observation(name))["status"], "true")
        self.assertEqual(self.checker.check("calendar_2006_handoff", recorded_observation("handoff_transition"))["status"], "false")
        self.assertEqual(self.checker.check("calendar_2006_entry", recorded_observation("handoff"))["status"], "false")
        tree = ET.fromstring(recorded_observation("handoff")["xml"])
        times = [node.get("content-desc") for node in tree.iter()
                 if node.get("content-desc", "").startswith(("Start time:", "End time:"))]
        self.assertEqual(times, ["Start time: 3:00 PM", "End time: 3:30 PM"])

    def test_recorded_private_initial_is_not_a_completed_reschedule_goal(self):
        provider = json.loads((RECORDED / "provider_initial.json").read_text())
        # Reusing the initial snapshot only tests pure verifier behavior; it is
        # not a claim that a second Provider read was made after this replay.
        state = {"calendar_provider": provider, "initial_calendar_provider": provider}
        self.assertEqual(self.checker.check("calendar_2006_goal", state)["status"], "false")
        handoff = recorded_observation("handoff")
        self.assertEqual(self.checker.check("calendar_2006_goal", handoff)["status"], "error")

    def test_real_fixture_archive_hashes_and_replay_scope_are_preserved(self):
        manifest = json.loads((RECORDED / "manifest.json").read_text())
        sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
        self.assertEqual(manifest["replay_result"]["takeover_status"], "VALID")
        self.assertEqual(manifest["replay_result"]["termination_reason"], "takeover_replay_only")
        self.assertEqual(manifest["replay_result"]["agent_decisions"], 0)
        self.assertEqual(manifest["replay_result"]["takeover_actions"], 5)
        for name, metadata in manifest["fixtures"].items():
            with self.subTest(name=name):
                self.assertEqual(sha(RECORDED / (name + ".xml")), metadata["xml_sha256"])
                self.assertEqual(sha(RECORDED / (name + ".json")), metadata["metadata_sha256"])
                state = json.loads((RECORDED / (name + ".json")).read_text())
                self.assertEqual(state["source_state_sha256"], metadata["state_source_sha256"])
                self.assertEqual(state["fixture_scope"], "recorded_device_evidence")
        for name, metadata in manifest["provider_evidence"].items():
            self.assertEqual(sha(RECORDED / name), metadata["sha256"])

    def test_real_agent_pair_preserves_original_ids_and_reaches_saved_goal(self):
        manifest = json.loads((RECORDED / "manifest.json").read_text())
        for mode, identity in (("normal", 8), ("takeover", 9)):
            initial = json.loads((RECORDED / (mode + "_initial_provider.json")).read_text())
            final = json.loads((RECORDED / (mode + "_final_provider.json")).read_text())
            initial_ui = recorded_observation(mode + "_initial")
            final_ui = recorded_observation(mode + "_final")
            state = {**final_ui, "calendar_provider": final, "initial_calendar_provider": initial}
            with self.subTest(mode=mode):
                self.assertEqual(initial["events"][0]["_id"], identity)
                self.assertEqual(final["events"][0]["_id"], identity)
                self.assertEqual(initial["events"][0]["calendar_id"], final["events"][0]["calendar_id"])
                self.assertEqual(self.checker.check("calendar_2006_home", {**initial_ui, "calendar_provider": initial})["status"], "true")
                self.assertEqual(self.checker.check("calendar_2006_goal", state)["status"], "true")
                self.assertEqual(self.checker.check("calendar_2006_recovery", state)["status"], "true")
                self.assertEqual(self.checker.check("calendar_2006_entry", final_ui)["status"], "false")
                trial = manifest["agent_trials"][mode]
                self.assertTrue(trial["task_success"])
                self.assertEqual(trial["termination_reason"], "agent_done")
                self.assertEqual(trial["session_cleanup"]["status"], "ok")
                self.assertEqual(trial["agent"]["model"], "qwen3.8-max")
                self.assertEqual(trial["agent"]["adapter_version"], 4)
        self.assertEqual(manifest["agent_trials"]["normal"]["counts"]["decisions"]["task"], 12)
        self.assertEqual(manifest["agent_trials"]["takeover"]["counts"]["decisions"], {"task": 0, "prefix": 2, "resume": 6})
        self.assertTrue(manifest["agent_trials"]["takeover"]["recovery_success"])

    def test_real_snapshots_from_different_trials_cannot_supply_identity_for_each_other(self):
        # Deliberately assembled cross-run evidence, not a real device outcome:
        # identical public fields cannot let event 9 impersonate original event 8.
        initial = json.loads((RECORDED / "normal_initial_provider.json").read_text())
        final = json.loads((RECORDED / "takeover_final_provider.json").read_text())
        state = {"calendar_provider": final, "initial_calendar_provider": initial,
                 "fixture_scope": "cross_run_negative_composition_of_real_snapshots"}
        result = self.checker.check("calendar_2006_goal", state)
        self.assertEqual(result["status"], "false")
        failed = [item["name"] for item in result["conditions"] if item["status"] == "false"]
        self.assertEqual(failed, ["same_initial_calendar_and_event"])

    def test_deleted_original_and_recreated_goal_row_cannot_pass_with_a_tombstone(self):
        # Counterfactual mutation of the real normal pair, not measured behavior.
        initial = json.loads((RECORDED / "normal_initial_provider.json").read_text())
        final = deepcopy(json.loads((RECORDED / "normal_final_provider.json").read_text()))
        deleted = {**initial["events"][0], "deleted": 1}
        final["events"][0]["_id"] = 999
        final["events"].append(deleted)
        final["event_count"] = 2
        state = {"calendar_provider": final, "initial_calendar_provider": initial,
                 "fixture_scope": "synthetic_replacement_with_original_tombstone"}
        result = self.checker.check("calendar_2006_goal", state)
        self.assertEqual(result["status"], "false")
        conditions = {item["name"]: item["status"] for item in result["conditions"]}
        self.assertEqual(conditions["live_owned_event_count"], "true")
        self.assertEqual(conditions["same_initial_calendar_and_event"], "false")


if __name__ == "__main__":
    unittest.main()

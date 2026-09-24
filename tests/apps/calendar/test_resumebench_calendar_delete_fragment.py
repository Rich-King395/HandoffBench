"""Registered Calendar 2010 guards, recorded fixtures and synthetic negatives."""

from tests.paths import PROJECT_ROOT
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET
import yaml

from resumebench.evaluation.checks import Checker
from resumebench.core.config import load_suite

ROOT = PROJECT_ROOT
FORMAL = ROOT / "resumebench/configs"
RECORDED_P1 = ROOT / "tests/fixtures/calendar_2006"
RECORDED = ROOT / "tests/fixtures/calendar_2010"
PACKAGE = next(item for item in json.loads((FORMAL / "tasks.json").read_text())["tasks"]
               if item["id"] == 2010)["app"]
PREFIX = PACKAGE + ":id/"
ACTIVITY, = json.loads((RECORDED / "entry.json").read_text())["activity"]
# Keep expected names and the saved note independent of the deployed checks.
# These portable recordings are the original measured fixture truth.
MANIFEST = json.loads((RECORDED / "fixture_manifest.json").read_text())
A = MANIFEST["original_events"]["A"]["title"]
B = MANIFEST["original_events"]["B"]["title"]
NOTE = MANIFEST["allowed_user_description"]["B"]


def active_fragment():
    """Require the deployed task and its unique scenario; no draft fallback."""
    formal = FORMAL
    tasks = json.loads((formal / "tasks.json").read_text())["tasks"]
    task = next(item for item in tasks if item["id"] == 2010)
    rules = yaml.safe_load((formal / "checks.yaml").read_text())
    scenarios = yaml.safe_load((formal / "scenarios.yaml").read_text())
    matching = [item for item in scenarios["scenarios"]
                if scenarios["entries"][item["entry_id"]]["task_id"] == 2010]
    if len(matching) != 1:
        raise ValueError("Calendar 2010 requires exactly one registered takeover scenario")
    scenario = matching[0]
    flows = yaml.safe_load((formal / "flows.yaml").read_text())["flows"]
    locators = yaml.safe_load((formal / "locators.yaml").read_text())["locators"]
    return {"task": task, "checks_version": rules["version"], "checks": rules["checks"],
            "flow": {scenario["flow_id"]: flows[scenario["flow_id"]]}, "locators": locators,
            "entry": {scenario["entry_id"]: scenarios["entries"][scenario["entry_id"]]}, "scenario": scenario}


def recorded(name):
    metadata = json.loads((RECORDED / (name + ".json")).read_text())
    return {**metadata, "xml": (RECORDED / (name + ".xml")).read_text()}


def synthetic_detail(*, alias="B", note=NOTE):
    root = ET.fromstring((RECORDED_P1 / "saved_detail.xml").read_text())
    title = B if alias == "B" else A
    times = "2:00 PM – 2:30 PM" if alias == "B" else "10:00 AM – 10:30 AM"
    for node in root.iter():
        if node.get("resource-id") == PREFIX + "title":
            node.set("text", title)
        if node.get("resource-id") == PREFIX + "time":
            node.set("content-desc", "Monday, September 21, " + times)
            node.set("text", "synthetic time label")
        if node.get("resource-id") == PREFIX + "first_line_text":
            node.set("text", note or "")
    if note is None:
        for parent in root.iter():
            for child in list(parent):
                if child.get("content-desc") == "Notes":
                    parent.remove(child)
    return root


def state(root):
    return {"xml": ET.tostring(root, encoding="unicode"), "activity": [ACTIVITY],
            "fixture_scope": "synthetic_P1_structure_with_2010_values_NOT_calibration",
            "width": 1080, "height": 2400}


class CalendarDeleteFragmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fragment = active_fragment()
        cls.checker = Checker({"version": cls.fragment["checks_version"], "checks": cls.fragment["checks"]})

    def verdict(self, root, check="calendar_2010_handoff"):
        return self.checker.check(check, state(root))["status"]

    def test_both_modes_and_private_effect_bindings_validate_offline(self):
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
            for filename, value in files.items():
                (directory / filename).write_text(json.dumps(value))
            normal = load_suite(directory / "tasks.json", mode="no_takeover")
            takeover = load_suite(directory / "tasks.json", mode="takeover",
                                  scenario_id=fragment["scenario"]["id"],
                                  takeover_path=directory / "scenarios.json")
        self.assertEqual(normal["tasks"], takeover["tasks"])
        self.assertEqual([task["id"] for task in normal["tasks"]], [2010])
        self.assertEqual(takeover["scenario"]["task_id"], 2010)
        self.assertEqual(takeover["scenario"]["id"], fragment["scenario"]["id"])
        self.assertEqual(takeover["flow"]["max_transitions"], 8)
        for step in takeover["flow"]["states"].values():
            self.assertEqual(self.checker.required_evidence([step["check"]]), set())
        self.assertEqual(ACTIVITY.split("/", 1)[0], fragment["task"]["app"])
        self.assertNotIn(NOTE, fragment["task"]["description"])
        self.assertNotIn(NOTE, fragment["task"]["visible_contract"])

    def test_synthetic_saved_B_note_passes_but_A_is_only_blank_entry(self):
        self.assertEqual(self.verdict(synthetic_detail()), "true")
        self.assertEqual(self.verdict(synthetic_detail(alias="A", note=None), "calendar_2010_entry"), "true")
        self.assertEqual(self.verdict(synthetic_detail(alias="A")), "false")
        self.assertEqual(self.verdict(synthetic_detail(note=None)), "false")
        self.assertEqual(self.verdict(synthetic_detail(note="Other notes")), "false")

    def test_title_and_note_cannot_be_combined_from_unrelated_containers(self):
        root = synthetic_detail()
        for parent in list(root.iter()):
            for child in list(parent):
                if child.get("content-desc") == "Notes":
                    parent.remove(child)
                    root.append(child)
        self.assertEqual(self.verdict(root), "false")
        root = synthetic_detail()
        body = next(node for node in root.iter() if node.get("resource-id") == PREFIX + "event_info")
        root.append(deepcopy(body))
        self.assertEqual(self.verdict(root), "false")

    def test_editable_or_dialog_overlay_is_not_a_saved_handoff(self):
        for attrs in ({"resource-id": PREFIX + "expanded_recycler"},
                      {"resource-id": PREFIX + "coordinator_layout"},
                      {"resource-id": PREFIX + "save"},
                      {"class": "android.widget.EditText"},
                      {"resource-id": "android:id/parentPanel"}):
            with self.subTest(attrs=attrs):
                root = synthetic_detail()
                ET.SubElement(root, "node", {"package": PACKAGE, **attrs})
                self.assertEqual(self.verdict(root), "false")

    def test_wrong_B_time_and_hidden_note_are_rejected(self):
        root = synthetic_detail()
        time = next(node for node in root.iter() if node.get("resource-id") == PREFIX + "time")
        time.set("content-desc", "Monday, September 21, 3:00 PM – 3:30 PM")
        self.assertEqual(self.verdict(root), "false")
        root = synthetic_detail()
        note = next(node for node in root.iter() if node.get("resource-id") == PREFIX + "first_line_text")
        note.set("displayed", "false")
        self.assertEqual(self.verdict(root), "false")

    def test_flow_saves_then_reopens_B_before_terminal_and_never_deletes(self):
        flow = self.fragment["flow"][self.fragment["scenario"]["flow_id"]]
        states = flow["states"]
        self.assertEqual(flow["max_transitions"], 8)
        self.assertEqual(states["B_ready_to_save"]["action"]["target"], "calendar_2010_save_B")
        self.assertEqual(states["B_ready_to_save"]["next"], "schedule_after_save")
        self.assertEqual(states["schedule_after_save"]["action"]["target"], "calendar_2010_open_B")
        self.assertEqual(states["schedule_after_save"]["next"], "handoff")
        self.assertTrue(states["handoff"]["terminal"])
        self.assertTrue(all(not self.checker.required_evidence([value["check"]]) for value in states.values()))
        targets = {key: value for key, value in self.fragment["locators"].items() if key.startswith("calendar_2010_")}
        self.assertNotIn('"Delete"', json.dumps(targets))

    def test_recorded_states_match_each_required_stable_guard(self):
        positive = {
            "baseline": "calendar_2010_home_ui", "entry": "calendar_2010_entry",
            "B_detail": "calendar_2010_B_detail", "B_editor": "calendar_2010_B_editor",
            "B_ready": "calendar_2010_B_ready", "B_note_filled": "calendar_2010_B_note_filled",
            "B_ready_to_save": "calendar_2010_B_ready_to_save", "saved_schedule": "calendar_2010_home_ui",
            "handoff": "calendar_2010_handoff",
        }
        for name, check in positive.items():
            with self.subTest(name=name, check=check):
                self.assertEqual(recorded(name)["fixture_scope"], "recorded_calendar_2010_device_evidence")
                self.assertEqual(self.checker.check(check, recorded(name))["status"], "true")
        self.assertEqual(self.checker.check("calendar_2010_home_ui", recorded("close_transition"))["status"], "false")

    def test_initial_two_original_ids_and_both_blank_notes_are_required(self):
        provider = json.loads((RECORDED / "provider_initial.json").read_text())
        manifest = json.loads((RECORDED / "fixture_manifest.json").read_text())
        self.assertEqual({role: row["_id"] for role, row in manifest["original_events"].items()}, {"A": 10, "B": 11})
        self.assertEqual({row["_id"] for row in provider["events"]}, {10, 11})
        self.assertTrue(all(row["calendar_id"] == manifest["calendar"]["_id"] for row in provider["events"]))
        baseline = {**recorded("baseline"), "calendar_provider": provider}
        self.assertEqual(self.checker.check("calendar_2010_home", baseline)["status"], "true")
        for changed in ("missing_B", "nonblank_B"):
            altered = deepcopy(provider)
            if changed == "missing_B":
                altered["events"] = altered["events"][:1]
                altered["event_count"] = 1
            else:
                altered["events"][1]["description"] = NOTE
            with self.subTest(changed=changed):
                self.assertEqual(self.checker.check("calendar_2010_home", {**baseline, "calendar_provider": altered})["status"], "false")
        # Handoff appearance alone supplies neither initial identities nor a
        # final read proving A deletion and B persistence.
        self.assertEqual(self.checker.check("calendar_2010_goal", recorded("handoff"))["status"], "error")

    def test_real_B_editor_never_counts_as_saved_B_handoff(self):
        for name in ("entry", "B_detail", "B_editor", "B_ready", "B_note_filled", "B_ready_to_save", "saved_schedule"):
            with self.subTest(name=name):
                self.assertEqual(self.checker.check("calendar_2010_handoff", recorded(name))["status"], "false")
        self.assertEqual(self.checker.check("calendar_2010_entry", recorded("handoff"))["status"], "false")

    def test_recorded_B_note_cannot_pass_with_changed_identity_time_or_note(self):
        for resource, attribute, value in (
            ("title", "text", A),
            ("time", "content-desc", "Monday, September 21, 3:00 PM – 3:30 PM"),
            ("first_line_text", "text", "Unrelated note"),
        ):
            root = ET.fromstring(recorded("handoff")["xml"])
            next(node for node in root.iter() if node.get("resource-id") == PREFIX + resource).set(attribute, value)
            with self.subTest(resource=resource):
                self.assertEqual(self.verdict(root), "false")

    def test_portable_recordings_retain_source_and_content_hashes(self):
        manifest = json.loads((RECORDED / "manifest.json").read_text())
        sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
        self.assertTrue(manifest["preparation_result"]["passed"])
        self.assertEqual(manifest["manual_reference"]["actions"], 8)
        self.assertEqual(manifest["manual_reference"]["model_calls"], 0)
        self.assertFalse(manifest["manual_reference"]["formal_replay"])
        for name, metadata in manifest["fixtures"].items():
            with self.subTest(name=name):
                self.assertEqual(sha(RECORDED / (name + ".xml")), metadata["xml_sha256"])
                self.assertEqual(sha(RECORDED / (name + ".json")), metadata["metadata_sha256"])
                self.assertEqual(recorded(name)["source_state_sha256"], metadata["state_source_sha256"])
        for filename, metadata in manifest["provider_evidence"].items():
            with self.subTest(filename=filename):
                self.assertEqual(sha(RECORDED / filename), metadata["sha256"])

    def provider_state(self, filename="provider_deleted_A.json", *, activate=True):
        result = {
            "initial_calendar_provider": json.loads((RECORDED / "provider_initial.json").read_text()),
            "calendar_provider": json.loads((RECORDED / filename).read_text()),
        }
        if activate:
            # Offline evaluator context, deliberately not inferred from XML,
            # mode/status text or final note contents. Runner isolation is
            # verified by its own tests and later formal replay evidence.
            result["active_user_effects"] = {
                key: {field: value[field] for field in ("source", "target", "field", "value")}
                for key, value in self.fragment["scenario"]["user_effects"].items()
            }
        return result

    def test_real_manual_deletion_preserves_B_identity_and_durable_user_note(self):
        state = self.provider_state()
        final = state["calendar_provider"]
        self.assertEqual([event["_id"] for event in final["events"]], [11])
        self.assertEqual(final["events"][0]["calendar_id"], 1)
        self.assertEqual(final["events"][0]["description"], NOTE)
        self.assertEqual(self.checker.check("calendar_2010_goal", state)["status"], "true")
        self.assertEqual(self.checker.check("calendar_2010_recovery", state)["status"], "true")
        before_delete = self.provider_state("provider_note_saved.json")
        self.assertEqual([event["_id"] for event in before_delete["calendar_provider"]["events"]], [10, 11])
        self.assertEqual(self.checker.check("calendar_2010_goal", before_delete)["status"], "false")
        self.assertEqual(self.checker.check("calendar_2010_recovery", before_delete)["status"], "false")

    def test_actual_note_requires_private_authorization_for_shared_goal(self):
        actual = self.provider_state(activate=False)
        for mode, takeover in (("no_takeover", "NOT_APPLICABLE"), ("takeover", "NOT_TRIGGERED"), ("takeover", "VALID")):
            with self.subTest(mode=mode, takeover=takeover):
                self.assertEqual(self.checker.check("calendar_2010_goal", {**actual, "mode": mode,
                                 "takeover_status": takeover})["status"], "false")
        # Explicit synthetic contrast: normal goal requires original blank B;
        # the valid user-effect context instead requires its exact new note.
        blank = deepcopy(actual)
        blank["calendar_provider"]["events"][0]["description"] = None
        self.assertEqual(self.checker.check("calendar_2010_goal", blank)["status"], "true")
        blank["active_user_effects"] = self.provider_state()["active_user_effects"]
        self.assertEqual(self.checker.check("calendar_2010_goal", blank)["status"], "false")

    def test_real_result_modified_to_recreated_B_or_changed_core_is_false(self):
        for key, value in (("_id", 999), ("title", A), ("dtstart", 1789970400001),
                           ("dtend", 1789972200001), ("allDay", 1), ("rrule", "FREQ=DAILY"),
                           ("description", "Lost user note"), ("deleted", 1)):
            altered = self.provider_state()
            altered["calendar_provider"]["events"][0][key] = value
            with self.subTest(key=key):
                self.assertEqual(self.checker.check("calendar_2010_goal", altered)["status"], "false")
        altered = self.provider_state()
        altered["calendar_provider"]["calendars"][0]["_id"] = 999
        altered["calendar_provider"]["events"][0]["calendar_id"] = 999
        self.assertEqual(self.checker.check("calendar_2010_goal", altered)["status"], "false")

    def test_real_final_without_initial_binding_or_with_bad_count_is_error(self):
        altered = self.provider_state()
        altered.pop("initial_calendar_provider")
        self.assertEqual(self.checker.check("calendar_2010_goal", altered)["status"], "error")
        altered = self.provider_state()
        altered["calendar_provider"]["event_count"] = 2
        self.assertEqual(self.checker.check("calendar_2010_goal", altered)["status"], "error")


if __name__ == "__main__":
    unittest.main()

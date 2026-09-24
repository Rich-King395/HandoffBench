"""Registered Maps 2011 contracts on portable recorded UI; no device/API.

The current formal suite is authoritative. Its Maps 2011 subset is assembled in
temporary registries for schema-negative tests. UI mutations and navigation are
synthetic; their base XML remains recorded device evidence.
"""

from tests.paths import PROJECT_ROOT
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

import yaml

from resumebench.evaluation.checks import Checker, CheckConfigError
from resumebench.core.config import ConfigError, load_suite
from resumebench.evaluation.apps.maps_preferences import PACKAGE, PREFIX, read_maps_preferences
from resumebench.core.takeover import execute_takeover
from tests.apps.maps.test_resumebench_maps_preferences import FIXTURES, FakeDevice, mutated, recorded

ROOT = PROJECT_ROOT
SCENARIO = "maps_2011_set_kilometers"


def fragment():
    suite = load_suite(ROOT / "resumebench/configs/tasks.json", mode="takeover", scenario_id=SCENARIO)
    task = next(task for task in suite["tasks"] if task["id"] == 2011)
    scenario = deepcopy(suite["scenario"])
    entry = {scenario["entry_id"]: {"task_id": scenario.pop("task_id"), "check": scenario.pop("entry_check")}}
    flow = deepcopy(suite["flow"])
    locators = flow.pop("locators")
    referenced = {state["action"]["target"] for state in flow["states"].values()
                  if "target" in state.get("action", {})}
    return {"task": deepcopy(task), "scenario": scenario, "entry": entry,
            "flow": {scenario["flow_id"]: flow},
            "locators": {name: locators[name] for name in referenced},
            "checks": {name: deepcopy(rule) for name, rule in suite["checks"].config["checks"].items()
                       if name.startswith("maps_2011_")}}


def assemble(directory, data):
    """Use the actual on-disk schemas, rather than bypassing loader validation."""
    documents = {
        "tasks.json": {"version": 1, "checks_file": "checks.yaml", "tasks": [data["task"]]},
        "checks.yaml": {"version": 5, "checks": data["checks"]},
        "locators.yaml": {"version": 1, "locators": data["locators"]},
        "flows.yaml": {"version": 2, "locators_file": "locators.yaml", "flows": data["flow"]},
        "scenarios.yaml": {"version": 2, "flows_file": "flows.yaml", "entries": data["entry"],
                           "scenarios": [data["scenario"]]},
    }
    for name, document in documents.items():
        content = json.dumps(document) if name.endswith(".json") else yaml.safe_dump(document)
        (directory / name).write_text(content)
    return directory / "tasks.json"


def node(tree, **attrs):
    return next(n for n in tree.iter("node") if all(n.get(k) == v for k, v in attrs.items()))


def move_outside(tree, target):
    parent = next(parent for parent in tree.iter() if target in list(parent))
    parent.remove(target)
    tree.append(target)


class Recorder:
    """Synthetic transition recorder; real captured XML supplies every page."""
    def __init__(self, states):
        self.states = list(states)
        self.events = []

    def event(self, name, data, **kwargs):
        self.events.append((name, deepcopy(data), kwargs))

    def capture(self, device, **kwargs):
        return deepcopy(self.states.pop(0))

    def execute_control(self, device, action, **kwargs):
        return device.execute_control(action, **kwargs)


class MapsUnitsFragmentTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.fragment = fragment()
        self.path = assemble(self.directory, self.fragment)
        self.suite = load_suite(self.path, mode="takeover", scenario_id=self.fragment["scenario"]["id"])
        self.checker = self.suite["checks"]

    def verdict(self, suffix, state, expected):
        result = self.checker.check("maps_2011_" + suffix, state)
        self.assertEqual(result["status"], expected, result)
        return result

    def collect(self, names, label):
        # Simulated navigation uses the measured pages, not invented UI state.
        device = FakeDevice([recorded(name) for name in names])
        result = read_maps_preferences(device, self.directory / label)
        self.assertEqual(result["status"], "ok", result)
        return result

    def test_portable_real_capture_hashes_are_bound(self):
        manifest = json.loads((FIXTURES / "manifest.json").read_text())
        for name in ("home", "units_miles", "settings_kilometers_saved", "units_kilometers"):
            entry = manifest["fixtures"][name]
            self.assertEqual(entry["fixture_scope"], "recorded_device_evidence")
            self.assertEqual(hashlib.sha256((FIXTURES / (name + ".xml")).read_bytes()).hexdigest(), entry["xml_sha256"])

    def test_formal_modes_keep_identical_task_initial_and_goal(self):
        ordinary = load_suite(self.path, mode="no_takeover")
        self.assertEqual(ordinary["tasks"], self.suite["tasks"])
        task = self.suite["tasks"][0]
        self.assertEqual(task["id"], 2011)
        self.assertEqual(task["rule_key"], "maps_2011_goal")
        self.assertEqual(task["preparation"]["initial_check"], "maps_2011_home")
        self.assertEqual(self.suite["scenario"]["resume_checks"], [task["rule_key"]])
        self.assertEqual(self.checker.required_evidence([task["rule_key"]]), {"maps_preferences"})
        self.assertNotIn("ui_check", self.fragment["checks"][task["rule_key"]])

    def test_initial_requires_both_miles_evidence_and_actual_home(self):
        miles = self.collect(["home", "profile", "settings_miles", "units_miles",
                              "settings_miles", "home_returned"], "miles_read")
        self.verdict("home", {**recorded("home"), "maps_preferences": miles}, "true")
        self.verdict("home", {**recorded("profile"), "maps_preferences": miles}, "false")
        self.verdict("home", recorded("home"), "error")
        automatic = self.collect(["units_automatic"], "automatic_read")
        self.verdict("home", {**recorded("home"), "maps_preferences": automatic}, "false")

    def test_goal_uses_saved_unit_evidence_and_does_not_equate_handoff_ui_with_success(self):
        for unit in ("miles", "automatic", "kilometers"):
            receipt = self.collect(["units_" + unit], unit + "_goal_read")
            self.verdict("goal", {"maps_preferences": receipt}, "true" if unit == "kilometers" else "false")
        self.verdict("handoff", recorded("settings_kilometers_saved"), "true")
        self.verdict("goal", recorded("settings_kilometers_saved"), "error")
        bad = deepcopy(receipt)
        bad["restored"] = False
        self.verdict("goal", {"maps_preferences": bad}, "error")

    def test_recorded_entry_is_only_miles_dialog_and_handoff_is_saved_kilometers_settings(self):
        for name in ("home", "profile", "settings_miles", "settings_kilometers_saved",
                     "units_automatic", "units_kilometers"):
            self.verdict("entry", recorded(name), "false")
        self.verdict("entry", recorded("units_miles"), "true")
        for name in ("settings_kilometers_saved", "settings_kilometers"):
            self.verdict("handoff", recorded(name), "true")
        for name in ("home", "profile", "settings_miles", "settings_automatic", "units_kilometers"):
            self.verdict("handoff", recorded(name), "false")

    def test_entry_missing_duplicate_disabled_noncheckable_or_foreign_option_rejected(self):
        def option(tree):
            return node(tree, text="Kilometers", **{"class": "android.widget.CheckedTextView"})
        transforms = [
            lambda t: option(t).set("checked", "true"),
            lambda t: option(t).set("enabled", "false"),
            lambda t: option(t).set("checkable", "false"),
            lambda t: option(t).set("text", "Unknown"),
            lambda t: option(t).set("package", "other.app"),
            lambda t: node(t, **{"resource-id": PREFIX + "select_dialog_listview"}).append(deepcopy(option(t))),
            lambda t: node(t, **{"resource-id": PREFIX + "select_dialog_listview"}).remove(option(t)),
            lambda t: node(t, **{"resource-id": PREFIX + "select_dialog_listview"}).set("scrollable", "true"),
        ]
        for index, change in enumerate(transforms):
            with self.subTest(index=index):
                self.verdict("entry", mutated("units_miles", change), "false")

    def test_entry_fields_cannot_be_assembled_outside_the_dialog_or_options_list(self):
        for attrs in ({"text": "Kilometers"}, {"resource-id": PREFIX + "select_dialog_listview"},
                      {"resource-id": PREFIX + "alertTitle"}, {"resource-id": "android:id/button2"}):
            with self.subTest(attrs=attrs):
                self.verdict("entry", mutated("units_miles", lambda t: move_outside(t, node(t, **attrs))), "false")
        for rid in (PREFIX + "parentPanel", PREFIX + "select_dialog_listview"):
            self.verdict("entry", mutated("units_miles", lambda t: t.append(deepcopy(node(t, **{"resource-id": rid})))), "false")

    def test_handoff_wrong_duplicate_or_detached_setting_cannot_substitute_for_saved_row(self):
        def summary(tree):
            return node(tree, text="Kilometers", **{"resource-id": "android:id/summary"})
        def move_row(tree):
            title = node(tree, text="Distance units")
            row = next(parent for parent in tree.iter() if title in list(parent))
            move_outside(tree, row)
        transforms = [
            lambda t: summary(t).set("text", "Miles"),
            lambda t: summary(t).set("package", "other.app"),
            lambda t: move_outside(t, summary(t)),
            move_row,
            lambda t: t.append(deepcopy(node(t, text="Distance units"))),
            lambda t: t.append(deepcopy(node(t, **{"resource-id": PREFIX + "recycler_view"}))),
            lambda t: ET.SubElement(t, "node", {"package": PACKAGE, "resource-id": PREFIX + "parentPanel"}),
            lambda t: ET.SubElement(t, "node", {"package": PACKAGE, "class": "android.widget.EditText"}),
        ]
        for index, change in enumerate(transforms):
            with self.subTest(index=index):
                self.verdict("handoff", mutated("settings_kilometers_saved", change), "false")

    def test_one_scoped_flow_click_then_terminal_uses_only_ui_checks(self):
        flow = self.suite["flow"]
        self.assertEqual(flow["max_transitions"], 1)
        for state in flow["states"].values():
            self.assertEqual(self.checker.required_evidence([state["check"]]), set())
        device = FakeDevice([])
        recorder = Recorder([recorded("units_miles"), recorded("settings_kilometers_saved")])
        result = execute_takeover(device=device, checker=self.checker, flow=flow, recorder=recorder)
        self.assertEqual(result["status"], "VALID", result)
        self.assertEqual(result["agent_calls"], 0)
        self.assertEqual(result["visited_states"], ["miles_dialog", "handoff"])
        self.assertEqual(len(device.actions), 1)
        action = device.actions[0]
        self.assertEqual(action["op"], "click")
        self.assertEqual(action["target"]["within"]["value"], PREFIX + "select_dialog_listview")
        self.assertEqual(action["target"]["within"]["within"]["value"], PREFIX + "parentPanel")

    def test_already_completed_or_wrong_entry_never_clicks_again(self):
        for name in ("units_kilometers", "units_automatic", "settings_kilometers_saved"):
            device = FakeDevice([])
            result = execute_takeover(device=device, checker=self.checker, flow=self.suite["flow"],
                                      recorder=Recorder([recorded(name)]))
            self.assertEqual(result["status"], "TAKEOVER_INVALID", result)
            self.assertEqual(device.actions, [])

    def test_private_sources_are_v5_only_and_cannot_replace_flow_ui_guards(self):
        with self.assertRaises(CheckConfigError):
            Checker({"version": 4, "checks": self.fragment["checks"]})
        candidate = deepcopy(self.fragment)
        candidate["entry"]["maps_2011_entry"]["check"] = "maps_2011_goal"
        assemble(self.directory, candidate)
        with self.assertRaisesRegex(ConfigError, "UI-only"):
            load_suite(self.path, mode="takeover", scenario_id=candidate["scenario"]["id"])

    def test_unmeasured_environment_is_rejected_before_any_device_exists(self):
        for key, value in (("app_version", "99.0"), ("android_api", 35), ("locale", "zh-CN"),
                           ("width", 720), ("height", 1280), ("density", 360), ("orientation", "landscape")):
            candidate = deepcopy(self.fragment)
            candidate["task"]["environment"][key] = value
            assemble(self.directory, candidate)
            with self.subTest(key=key), self.assertRaisesRegex(ConfigError, "calibrated environment"):
                load_suite(self.path, mode="no_takeover")


if __name__ == "__main__":
    unittest.main()

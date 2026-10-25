"""Offline contracts and recorded-device evidence; no ADB or model calls."""

from tests.paths import PROJECT_ROOT

from copy import deepcopy
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import yaml

from resumebench.evaluation.checks import Checker, CheckConfigError
from resumebench.core.config import ConfigError, _flow_action, _tasks, load_suite


ROOT = PROJECT_ROOT
CONFIG = ROOT / "resumebench/configs"
CALIBRATION = ROOT / "tests/fixtures/recorded_inputs/maps_157"


def state(name):
    directory = CALIBRATION / "captures" / name
    evidence = json.loads((directory / "state.json").read_text())
    evidence["xml"] = (directory / "ui.xml").read_text()
    return evidence


class RecordedEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.checker = load_suite(CONFIG / "tasks.json", mode="no_takeover")["checks"]

    def test_all_37_calibrated_captures(self):
        recorded = json.loads((CALIBRATION / "offline_summary.json").read_text())["table"]
        self.assertEqual(len(recorded), 37)
        route_views = {"08_driving_route", "09_wrong_mode_walking", "10_reversed_route",
                       "13_wrong_origin", "18_wrong_destination_route", "23_recovered_route"}
        homes = {"00_initial", "19_reset_state", "26_home", "27_final_home", "replay02_00_entry"}
        for row in recorded:
            evidence = state(row["capture"])
            for name in ("entry", "expanded", "gallery", "route"):
                expected = row[name]
                # These are expanded details with the Photo target shifted
                # horizontally. Legacy coordinate guards rejected them; the
                # new semantic check and element locator correctly accept them.
                if name == "expanded" and row["capture"] in {"04_photo_handoff", "07_returned_card"}:
                    expected = "true"
                if name == "route" and row["capture"] not in route_views:
                    expected = "error"
                with self.subTest(capture=row["capture"], check=name):
                    verdict = self.checker.check("maps_" + name, evidence)
                    self.assertEqual(verdict["status"], expected)
                    if expected == "error":
                        self.assertEqual(verdict["reason"], "unsupported_terminal_view")
            with self.subTest(capture=row["capture"], check="maps_home"):
                expected = "true" if row["capture"] in homes else "false"
                self.assertEqual(self.checker.check("maps_home", evidence)["status"], expected)

    def test_unusable_evidence_is_not_task_failure(self):
        original = state("08_driving_route")
        malformed = [None, {}, {**original, "xml": "<broken"},
                     {**original, "xml": "<hierarchy/>"},
                     {**original, "activity": []},
                     {**original, "activity": ["com.google.android.apps.maps"]},
                     {**original, "activity": original["activity"] + ["mResumedActivity: ActivityRecord{x u0 other.app/other.Activity t1}"]}]
        for evidence in malformed:
            with self.subTest(evidence=evidence):
                for name in self.checker.names:
                    self.assertEqual(self.checker.check(name, evidence)["status"], "error")
        self.assertEqual(self.checker.check("missing_check", original)["status"], "error")

    def test_route_on_other_app_is_unsupported_not_proved_failure(self):
        evidence = state("08_driving_route")
        evidence["activity"] = ["mResumedActivity: ActivityRecord{x u0 other.app/other.Activity t1}"]
        self.assertEqual(self.checker.check("maps_route", evidence),
                         {"status": "error", "reason": "unsupported_terminal_view"})
        self.assertEqual(self.checker.check("maps_entry", evidence)["status"], "false")

    def test_appium_canonical_activity_and_adb_record_agree(self):
        evidence = state("08_driving_route")
        original = self.checker.check("maps_route", evidence)
        evidence["activity"] = ["com.google.android.apps.maps/com.google.android.maps.MapsActivity"]
        self.assertEqual(self.checker.check("maps_route", evidence), original)
        evidence["activity"] = ["prefix com.google.android.apps.maps/com.google.android.maps.MapsActivity suffix"]
        self.assertEqual(self.checker.check("maps_route", evidence)["status"], "error")

    def test_selected_driving_outside_mode_tabs_does_not_pass(self):
        evidence = state("09_wrong_mode_walking")
        xml = ET.fromstring(evidence["xml"])
        ET.SubElement(xml, "node", {
            "package": "com.google.android.apps.maps", "class": "android.widget.LinearLayout",
            "selected": "true", "enabled": "true", "content-desc": "Driving mode: decoy",
        })
        evidence["xml"] = ET.tostring(xml, encoding="unicode")
        verdict = self.checker.check("maps_route", evidence)
        self.assertEqual(verdict["status"], "false")
        driving = next(item for item in verdict["conditions"] if item["name"] == "driving_actually_selected")
        self.assertEqual(driving["matches"], 0)

    def test_entry_does_not_depend_on_pixel_position_and_requires_unique_target(self):
        original = state("02_bridge_card")
        for bounds in ("[0,0][100,100]", "[100,600][900,1500]"):
            evidence = deepcopy(original)
            xml = ET.fromstring(evidence["xml"])
            photo = next(node for node in xml.iter("node") if node.get("content-desc") == "Photo")
            photo.set("bounds", bounds)
            evidence["xml"] = ET.tostring(xml, encoding="unicode")
            self.assertEqual(self.checker.check("maps_entry", evidence)["status"], "true")
        xml = ET.fromstring(original["xml"])
        photo = next(node for node in xml.iter("node") if node.get("content-desc") == "Photo")
        xml.append(deepcopy(photo))
        duplicate = {**original, "xml": ET.tostring(xml, encoding="unicode")}
        self.assertEqual(self.checker.check("maps_entry", duplicate)["status"], "false")
        photo.set("enabled", "false")
        xml.remove(list(xml)[-1])
        disabled = {**original, "xml": ET.tostring(xml, encoding="unicode")}
        self.assertEqual(self.checker.check("maps_entry", disabled)["status"], "false")

    def test_invalid_check_contracts_fail_at_load(self):
        base = self.checker.config
        mutations = [lambda c: c.update(version=True),
                     lambda c: c.update(checks={}),
                     lambda c: c["checks"]["maps_entry"].update(activity="not a component"),
                     lambda c: c["checks"]["maps_entry"].update(activity="org.other.app/.Main"),
                     lambda c: c["checks"]["maps_entry"].update(unknown="x"),
                     lambda c: c["checks"]["maps_entry"].update(conditions=[]),
                     lambda c: c["checks"]["maps_entry"]["conditions"][0].update(regex={"text": "["}),
                     lambda c: c["checks"]["maps_entry"]["conditions"][0].update(exactly=True),
                     lambda c: c["checks"]["maps_entry"]["conditions"][0].update(point_inside=[1, 2], exactly=0)]
        for index, mutate in enumerate(mutations):
            with self.subTest(index=index):
                config = deepcopy(base)
                mutate(config)
                with self.assertRaises(CheckConfigError):
                    Checker(config)


class RegistryContractTests(unittest.TestCase):
    def test_initial_wait_is_bounded_and_requires_ui_only_preflight(self):
        suite = load_suite(CONFIG / "tasks.json", mode="no_takeover")
        task = deepcopy(next(task for task in suite["tasks"] if task["id"] == 2054))
        for seconds in (0, 0.5, 45, 60):
            task["preparation"]["initial_wait_seconds"] = seconds
            _tasks({"tasks": [task]}, suite["checks"])
        for seconds in (-1, 61, True, "45", float("inf"), float("nan")):
            with self.subTest(seconds=seconds), self.assertRaises(ConfigError):
                task["preparation"]["initial_wait_seconds"] = seconds
                _tasks({"tasks": [task]}, suite["checks"])
        private_task = deepcopy(next(task for task in suite["tasks"] if task["id"] == 2057))
        private_task["preparation"]["initial_wait_seconds"] = 45
        with self.assertRaisesRegex(ConfigError, "pure UI initial check"):
            _tasks({"tasks": [private_task]}, suite["checks"])

    def test_hide_keyboard_is_a_parameterless_declarative_operation(self):
        _flow_action({"op": "hide_keyboard"}, {}, "test action")
        for extra in ({"target": "field"}, {"seconds": 1}, {"strategy": "pressKey"},
                      {"coords": [1, 2]}):
            with self.subTest(extra=extra), self.assertRaises(ConfigError):
                _flow_action({"op": "hide_keyboard", **extra}, {}, "test action")

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name) / "suite"
        self.directory.mkdir()
        for name in ("tasks.json", "checks.yaml", "scenarios.yaml", "flows.yaml", "locators.yaml"):
            shutil.copy(CONFIG / name, self.directory / name)
        for name in ("instances.json", "suite_bindings.json"):
            if (CONFIG / name).is_file():
                shutil.copy(CONFIG / name, self.directory / name)

    def load(self, **kwargs):
        args = {"mode": "takeover", "scenario_id": "maps_157_inspect_place"}
        args.update(kwargs)
        return load_suite(self.directory / "tasks.json", **args)

    def mutate(self, name, mutation):
        path = self.directory / name
        config = yaml.safe_load(path.read_text())
        mutation(config)
        if path.suffix == ".json":
            path.write_text(json.dumps(config))
        else:
            path.write_text(yaml.safe_dump(config, sort_keys=False))

    def test_registered_scenario_resolves_declarative_flow(self):
        suite = self.load()
        self.assertEqual(suite["scenario"]["task_id"], 157)
        self.assertEqual(suite["scenario"]["entry_check"], "maps_entry")
        self.assertEqual(suite["scenario"]["flow_id"], "maps_157_open_photos")
        flow = suite["flow"]
        self.assertEqual(flow["timeout_seconds"], 90)
        self.assertEqual(flow["initial_state"], "half_card")
        self.assertEqual(flow["states"]["gallery"]["action"],
                         {"op": "swipe", "target": "maps_gallery", "direction": "up", "percent": 0.4,
                          "duration_ms": 500})
        self.assertTrue(flow["states"]["handoff"]["terminal"])
        self.assertEqual(flow["locators"]["maps_place_title"]["within"],
                         {"by": "id", "value": "com.google.android.apps.maps:id/business_place_card"})
        self.assertEqual(flow["locators"]["maps_photos_tab"]["by"], "xpath")
        self.assertEqual(flow["locators"]["maps_photos_tab"]["within"],
                         {"by": "id", "value": "com.google.android.apps.maps:id/action_bar_root"})
        self.assertNotIn("coords", json.dumps(flow))
        self.assertNotIn("script", suite)
        expected_paths = {self.directory / name for name in (
            "tasks.json", "checks.yaml", "scenarios.yaml", "flows.yaml", "locators.yaml")}
        if (self.directory / "suite_bindings.json").is_file():
            expected_paths.update({CONFIG / "instances.json", self.directory / "instances.json",
                                   self.directory / "suite_bindings.json"})
        self.assertEqual(set(map(Path, suite["config_paths"])), expected_paths)

    def test_legacy_scenario_phase_budgets_are_positive_without_a_ceiling(self):
        path = self.directory / "scenarios.yaml"
        original = path.read_text()
        for key in ("prefix_max_decisions", "resume_max_decisions"):
            with self.subTest(key=key):
                path.write_text(original)
                self.mutate("scenarios.yaml", lambda config: config["scenarios"][0].update({key: 201}))
                self.load()
                for invalid in (0, -1, True, 1.5, "201"):
                    with self.subTest(invalid=invalid):
                        path.write_text(original)
                        self.mutate("scenarios.yaml", lambda config: config["scenarios"][0].update({key: invalid}))
                        with self.assertRaises(ConfigError):
                            self.load()

    def test_provider_checks_remain_supported_for_initial_goal_and_recovery(self):
        suite = self.load(scenario_id="calendar_2003_add_description")
        task = next(task for task in suite["tasks"] if task["id"] == 2003)
        checker = suite["checks"]
        for name in [task["preparation"]["initial_check"], task["rule_key"],
                     *suite["scenario"]["resume_checks"]]:
            with self.subTest(check=name):
                self.assertEqual(checker.required_evidence([name]), {"android_calendar"})
        self.assertFalse(checker.required_evidence([suite["scenario"]["entry_check"]]))

    def test_takeover_entry_rejects_provider_even_when_it_has_a_ui_guard(self):
        self.mutate("scenarios.yaml", lambda c: c["entries"]["calendar_2003_entry"].update(
            check="calendar_2003_home"))
        with self.assertRaisesRegex(ConfigError, "calendar_2003_entry.check: must reference a UI-only check"):
            self.load(scenario_id="calendar_2003_add_description")

    def test_flow_guards_and_every_state_reject_provider_references(self):
        path = self.directory / "flows.yaml"
        original = path.read_text()
        cases = [("before_check",), ("after_check",)] + [
            ("states", name, "check") for name in
            ("titled_editor", "ready_form", "description_filled", "handoff")]
        for keys in cases:
            with self.subTest(reference=".".join(keys)):
                path.write_text(original)

                def replace(config):
                    target = config["flows"]["calendar_2003_add_description"]
                    for key in keys[:-1]:
                        target = target[key]
                    target[keys[-1]] = "calendar_2003_goal"

                self.mutate("flows.yaml", replace)
                with self.assertRaisesRegex(ConfigError, "must reference a UI-only check"):
                    self.load(scenario_id="calendar_2003_add_description")

    def test_no_takeover_does_not_read_or_require_takeover_files(self):
        (self.directory / "scenarios.yaml").unlink()
        (self.directory / "flows.yaml").write_text("invalid: [")
        (self.directory / "locators.yaml").unlink()
        opened = []
        real_read = Path.read_text

        def read(path, *args, **kwargs):
            opened.append(path.resolve())
            return real_read(path, *args, **kwargs)

        with patch.object(Path, "read_text", read):
            suite = self.load(mode="no_takeover", scenario_id=None)
        # Instance declarations and bindings are ordinary-mode configuration;
        # no takeover registry may be read at any location.
        expected = ["tasks.json", "checks.yaml"]
        if (self.directory / "suite_bindings.json").is_file():
            expected += ["instances.json", "suite_bindings.json"]
        self.assertEqual([path.name for path in opened if path.is_relative_to(self.directory)],
                         expected)
        self.assertTrue({"scenarios.yaml", "flows.yaml", "locators.yaml"}.isdisjoint(path.name for path in opened))
        self.assertIsNone(suite["scenario"])
        self.assertIsNone(suite["flow"])

    def test_legacy_34_task_no_takeover_suite_needs_no_instance_or_takeover_files(self):
        original = json.loads((self.directory / "tasks.json").read_text())
        original["tasks"] = [task for task in original["tasks"] if task["id"] in {157, *range(2001, 2034)}]
        (self.directory / "tasks.json").write_text(json.dumps(original))
        for name in ("instances.json", "suite_bindings.json", "scenarios.yaml", "flows.yaml", "locators.yaml"):
            (self.directory / name).unlink(missing_ok=True)
        opened = []
        real_read = Path.read_text
        def read(path, *args, **kwargs):
            opened.append(path.resolve())
            return real_read(path, *args, **kwargs)
        with patch.object(Path, "read_text", read):
            suite = self.load(mode="no_takeover", scenario_id=None)
        self.assertEqual({task["id"] for task in suite["tasks"]}, {157, *range(2001, 2034)})
        self.assertEqual([path.name for path in opened if path.is_relative_to(self.directory)],
                         ["tasks.json", "checks.yaml"])
        self.assertTrue({"scenarios.yaml", "flows.yaml", "locators.yaml"}.isdisjoint(path.name for path in opened))
        self.assertEqual(suite["config_paths"], [str(self.directory / "tasks.json"), str(self.directory / "checks.yaml")])

    def test_no_takeover_rejects_takeover_arguments_without_reads(self):
        with patch.object(Path, "read_text", side_effect=AssertionError("must not read")):
            for args in ({"scenario_id": "maps_157_inspect_place"}, {"takeover_path": "missing.yaml"}):
                with self.subTest(args=args), self.assertRaises(ConfigError):
                    load_suite(self.directory / "tasks.json", mode="no_takeover", **args)

    def test_references_resolve_from_declaring_file(self):
        nested = self.directory / "takeover"
        nested.mkdir()
        for filename in ("scenarios.yaml", "flows.yaml", "locators.yaml"):
            (self.directory / filename).rename(nested / filename)
        suite = self.load(takeover_path=nested / "scenarios.yaml")
        self.assertEqual(suite["config_paths"][-1], str(nested / "locators.yaml"))
        checks = self.directory / "evidence"
        checks.mkdir()
        (self.directory / "checks.yaml").rename(checks / "checks.yaml")
        self.mutate("tasks.json", lambda c: c.update(checks_file="evidence/checks.yaml"))
        suite = self.load(mode="no_takeover", scenario_id=None)
        self.assertEqual(suite["config_paths"][1], str(checks / "checks.yaml"))

    def test_unknown_fields_duplicate_ids_and_broken_references(self):
        flow = lambda c: c["flows"]["maps_157_open_photos"]
        cases = [
            ("tasks.json", lambda c: c.update(version=2)),
            ("tasks.json", lambda c: c.update(typo="x")),
            ("tasks.json", lambda c: c["tasks"].append(deepcopy(c["tasks"][0]))),
            ("tasks.json", lambda c: c["tasks"][0].update(rule_key="missing")),
            ("tasks.json", lambda c: c["tasks"][0]["environment"]["location"].update(latitude=999)),
            ("scenarios.yaml", lambda c: c.update(version=1)),
            ("scenarios.yaml", lambda c: c.update(scripts_file="scripts.yaml")),
            ("scenarios.yaml", lambda c: c["entries"]["maps_157_entry"].update(task_id=999)),
            ("scenarios.yaml", lambda c: c["scenarios"][0].update(flow_id="missing")),
            ("scenarios.yaml", lambda c: c["scenarios"][0].update(script_id="maps_157_open_photos")),
            ("scenarios.yaml", lambda c: c["scenarios"][0].update(resume_checks=[])),
            ("scenarios.yaml", lambda c: c["scenarios"][0].update(prefix_max_decisions=True)),
            ("flows.yaml", lambda c: c.update(version=True)),
            ("flows.yaml", lambda c: flow(c).update(before_check="maps_gallery")),
            ("flows.yaml", lambda c: flow(c).update(initial_state="missing")),
            ("flows.yaml", lambda c: flow(c).update(max_transitions=0)),
            ("flows.yaml", lambda c: flow(c).update(max_transitions=2)),
            ("flows.yaml", lambda c: flow(c).update(timeout_seconds=float("nan"))),
            ("flows.yaml", lambda c: flow(c)["states"]["half_card"].update(timeout_seconds=91)),
            ("flows.yaml", lambda c: flow(c)["states"]["half_card"].update(next="missing")),
            ("flows.yaml", lambda c: flow(c)["states"]["half_card"]["action"].update(coords=[900, 2140])),
            ("flows.yaml", lambda c: flow(c)["states"]["half_card"]["action"].update(op="done")),
            ("flows.yaml", lambda c: flow(c)["states"]["half_card"]["action"].update(target="missing")),
            ("flows.yaml", lambda c: flow(c)["states"]["gallery"]["action"].update(percent=1.1)),
            ("flows.yaml", lambda c: flow(c)["states"]["gallery"]["action"].update(percent=True)),
            ("flows.yaml", lambda c: flow(c)["states"]["gallery"]["action"].update(direction="diagonal")),
            ("flows.yaml", lambda c: flow(c)["states"]["gallery"]["action"].update(duration_ms=True)),
            ("flows.yaml", lambda c: flow(c)["states"]["gallery"]["action"].update(duration_ms=0)),
            ("flows.yaml", lambda c: flow(c)["states"]["gallery"]["action"].update(duration_ms=60001)),
            ("flows.yaml", lambda c: flow(c)["states"]["handoff"].update(action={"op": "home"})),
            ("flows.yaml", lambda c: flow(c)["states"]["handoff"].update(terminal="yes")),
            ("flows.yaml", lambda c: flow(c)["states"]["handoff"].update(check="maps_home")),
            ("flows.yaml", lambda c: flow(c)["states"].update(unreachable={"check": "maps_gallery", "terminal": True})),
            ("flows.yaml", lambda c: flow(c)["states"]["expanded"].update(next="half_card")),
            ("flows.yaml", lambda c: flow(c)["change_check"].update(after_state="expanded")),
            ("flows.yaml", lambda c: flow(c)["change_check"].update(before_state="half_card", after_state="expanded")),
            ("flows.yaml", lambda c: flow(c)["change_check"].update(min_up_pixels=100)),
            ("flows.yaml", lambda c: flow(c)["change_check"].update(min_up_fraction=0)),
            ("locators.yaml", lambda c: c["locators"]["maps_place_title"].update(by="coords")),
            ("locators.yaml", lambda c: c["locators"]["maps_place_title"].update(value="")),
            ("locators.yaml", lambda c: c["locators"]["maps_place_title"].update(within={"by": "id"})),
            ("locators.yaml", lambda c: c["locators"]["maps_place_title"].update(
                by="xpath", value="//android.widget.Button", within={"by": "id", "value": "container"})),
        ]
        for index, (name, mutation) in enumerate(cases):
            with self.subTest(index=index):
                original = (self.directory / name).read_text()
                self.mutate(name, mutation)
                with self.assertRaises(ConfigError):
                    self.load()
                (self.directory / name).write_text(original)

    def test_optional_timezone_accepts_an_iana_name_without_rewriting_it(self):
        self.mutate("tasks.json", lambda c: c["tasks"][0]["environment"].update(timezone="Asia/Shanghai"))
        suite = self.load()
        self.assertEqual(suite["tasks"][0]["environment"]["timezone"], "Asia/Shanghai")

    def test_timezone_rejects_empty_invalid_and_traversal_names(self):
        for timezone in (None, "", " ", False, 8, "../Asia/Shanghai", "/etc/passwd",
                         "Asia/../Shanghai", "Asia//Shanghai", "Not/AZone",
                         "Asia/Shanghai ", "Asia/Shanghai\x00", "UTC+08:00"):
            with self.subTest(timezone=timezone):
                self.mutate("tasks.json", lambda c: c["tasks"][0]["environment"].update(timezone=timezone))
                with self.assertRaises(ConfigError):
                    self.load()

    def test_selector_scope_and_input_contract_are_validated(self):
        self.mutate("locators.yaml", lambda c: c["locators"]["maps_place_title"].update(
            within={"by": "id", "value": "com.google.android.apps.maps:id/container",
                    "within": {"by": "xpath", "value": "//android.widget.FrameLayout"}}))
        self.mutate("flows.yaml", lambda c: c["flows"]["maps_157_open_photos"]["states"]["half_card"].update(
            action={"op": "input", "target": "maps_place_title", "text": "東京", "clear": True}))
        suite = self.load()
        self.assertEqual(suite["flow"]["states"]["half_card"]["action"]["text"], "東京")
        self.assertIn("within", suite["flow"]["locators"]["maps_place_title"]["within"])
        self.mutate("flows.yaml", lambda c: c["flows"]["maps_157_open_photos"]["states"]["half_card"]["action"].update(clear="yes"))
        with self.assertRaises(ConfigError):
            self.load()

    def test_recursive_selector_alias_is_rejected(self):
        path = self.directory / "locators.yaml"
        path.write_text('version: 1\nlocators:\n  cyclic: &cyclic\n    by: id\n    value: sample\n    within: *cyclic\n')
        with self.assertRaises(ConfigError):
            self.load()

    def test_deep_selector_nesting_is_rejected(self):
        def deep_scope(config):
            selector = config["locators"]["maps_place_title"]
            for _ in range(9):
                selector["within"] = {"by": "id", "value": "container"}
                selector = selector["within"]

        self.mutate("locators.yaml", deep_scope)
        with self.assertRaisesRegex(ConfigError, "nesting exceeds"):
            self.load()

    def test_duplicate_object_keys_are_never_silently_overwritten(self):
        for name, text in [("tasks.json", '{"version":1,"version":1}'),
                           ("checks.yaml", 'version: 1\nversion: 1\n')]:
            with self.subTest(name=name):
                original = (self.directory / name).read_text()
                (self.directory / name).write_text(text)
                with self.assertRaisesRegex(ConfigError, "Duplicate configuration key"):
                    self.load(mode="no_takeover", scenario_id=None)
                (self.directory / name).write_text(original)

    def test_another_app_can_use_same_contract_without_takeover_registry(self):
        task = {
            "id": 900, "description": "Open the sample screen", "app": "org.example.app",
            "visible_contract": "Show the sample screen", "rule_key": "sample",
            "environment": {"width": 100, "height": 200},
            "preparation": {"initial_check": "sample", "instructions": "Open the app"},
        }
        (self.directory / "tasks.json").write_text(json.dumps({"version": 1, "checks_file": "checks.yaml", "tasks": [task]}))
        (self.directory / "checks.yaml").write_text(yaml.safe_dump({"version": 1, "checks": {
            "sample": {"activity": "org.example.app/org.example.app.Main", "package": "org.example.app",
                       "conditions": [{"name": "screen", "equals": {"text": "Sample"}}]},
        }}))
        suite = self.load(mode="no_takeover", scenario_id=None)
        evidence = {"xml": '<hierarchy><node package="org.example.app" text="Sample"/></hierarchy>',
                    "activity": ["mResumedActivity: ActivityRecord{x u0 org.example.app/org.example.app.Main t1}"]}
        self.assertEqual(suite["tasks"][0]["id"], 900)
        self.assertEqual(suite["checks"].check("sample", evidence)["status"], "true")

    def test_cross_app_takeover_uses_explicit_foreground_checks(self):
        def add_check(config):
            config["checks"]["other_home"] = {
                "activity": "org.example.app/org.example.app.Main", "package": "org.example.app",
                "conditions": [{"name": "screen", "equals": {"text": "Sample"}}],
            }

        def add_switch(config):
            flow = config["flows"]["maps_157_open_photos"]
            flow["states"]["handoff"] = {
                "check": "maps_gallery", "action": {"op": "activate_app", "package": "org.example.app"},
                "next": "other_app",
            }
            flow["states"]["other_app"] = {"check": "other_home", "terminal": True}
            flow["after_check"] = "other_home"
            flow["max_transitions"] += 1

        self.mutate("checks.yaml", add_check)
        self.mutate("flows.yaml", add_switch)
        suite = self.load()
        self.assertEqual(suite["flow"]["states"]["handoff"]["action"]["package"], "org.example.app")
        self.assertEqual(suite["flow"]["after_check"], "other_home")
        self.assertEqual(suite["scenario"]["entry_check"], "maps_entry")
        self.assertEqual(suite["scenario"]["resume_checks"], ["maps_route"])


if __name__ == "__main__":
    unittest.main()

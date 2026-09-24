"""Private Maps unit evidence on portable recordings and mocked navigation."""

from tests.paths import TESTS_ROOT
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from resumebench.evaluation.apps import maps_preferences as maps

FIXTURES = TESTS_ROOT / "fixtures/maps_preferences_2011"


def recorded(name):
    state = json.loads((FIXTURES / (name + ".json")).read_text())
    state["xml"] = (FIXTURES / (name + ".xml")).read_text()
    return state


def mutated(name, change):
    state = recorded(name)
    tree = ET.fromstring(state["xml"])
    change(tree)
    state["xml"] = ET.tostring(tree, encoding="unicode")
    state["fixture_scope"] = "synthetic_mutation_of_recorded_evidence"
    return state


class FakeDevice:
    def __init__(self, states):
        self.states, self.index, self.actions, self.deadlines = list(states), 0, [], []
        self.action_result = {"success": True}

    def capture(self, directory, deadline=None):
        self.deadlines.append(deadline)
        state = deepcopy(self.states[min(self.index, len(self.states) - 1)])
        self.index += 1
        directory.mkdir(parents=True)
        (directory / "state.json").write_text(json.dumps(state))
        return state

    def execute_control(self, action, deadline=None):
        self.actions.append(deepcopy(action))
        return self.action_result


class MapsPreferencesTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory, self.clock = Path(temporary.name), 100.0
        monotonic = patch.object(maps.time, "monotonic", side_effect=lambda: self.clock)
        sleep = patch.object(maps.time, "sleep", side_effect=self.advance)
        monotonic.start()
        sleep.start()
        self.addCleanup(monotonic.stop)
        self.addCleanup(sleep.stop)

    def advance(self, seconds):
        self.clock += seconds

    def collect(self, names, *, label="read", deadline=None):
        device = FakeDevice([recorded(n) if isinstance(n, str) else n for n in names])
        snapshot = maps.read_maps_preferences(device, self.directory / label, deadline=deadline)
        return snapshot, device

    def rule(self, units="kilometers"):
        return {"source": "maps_preferences", "package": maps.PACKAGE, "expected_units": units}

    def test_all_real_views_and_saved_unit_options_are_classified(self):
        manifest = json.loads((FIXTURES / "manifest.json").read_text())
        for name, entry in manifest["fixtures"].items():
            self.assertEqual(hashlib.sha256((FIXTURES / (name + ".xml")).read_bytes()).hexdigest(), entry["xml_sha256"])
            self.assertEqual(entry["fixture_scope"], "recorded_device_evidence")
            state = recorded(name)
            page = maps.classify_maps_page(state)
            if name.startswith("units_"):
                self.assertEqual(page, {"page": "units", "distance_units": name.split("_", 1)[1]})
            elif name.startswith("settings_"):
                self.assertEqual(page, {"page": "settings", "distance_units": name.split("_")[1]})
            else:
                self.assertEqual(page["page"], "profile" if name == "profile" else "home")

    def test_home_read_uses_five_navigation_actions_then_returns_home(self):
        snapshot, device = self.collect(["home", "profile", "settings_kilometers", "units_kilometers",
                                         "settings_kilometers", "home_returned"])
        self.assertEqual(snapshot["status"], "ok", snapshot)
        self.assertEqual(snapshot["distance_units"], "kilometers")
        self.assertEqual(snapshot["restored_page"], "home")
        self.assertEqual([a["op"] for a in device.actions], ["click", "click", "click", "back", "back"])
        self.assertEqual(maps.check_maps_preferences(self.rule(), {maps.SOURCE: snapshot})["status"], "true")
        self.assertEqual(maps.check_maps_preferences(self.rule("miles"), {maps.SOURCE: snapshot})["status"], "false")
        self.assertNotIn("Miles", json.dumps(device.actions))
        self.assertTrue((self.directory / "read/receipt.json").exists())

    def test_original_profile_is_reopened_after_settings_back_returns_home(self):
        snapshot, device = self.collect(["profile", "settings_miles", "units_miles", "settings_miles",
                                         "home_returned", "profile"])
        self.assertEqual(snapshot["status"], "ok", snapshot)
        self.assertEqual(snapshot["original_page"], snapshot["restored_page"])
        self.assertEqual(device.actions[-1], {"op": "click", "target": maps.HOME_PROFILE_SELECTOR})
        self.assertEqual(maps.check_maps_preferences(self.rule("miles"), {maps.SOURCE: snapshot})["status"], "true")

    def test_home_accepts_both_recorded_location_button_labels(self):
        for name in ("home", "home_compass"):
            with self.subTest(name=name):
                self.assertEqual(maps.classify_maps_page(recorded(name)), {"page": "home", "distance_units": None})

    def test_home_rejects_unknown_missing_and_duplicate_location_buttons(self):
        for change in ("unknown", "missing", "duplicate"):
            def alter(tree):
                nodes = [n for n in tree.iter("node") if n.get("resource-id") == maps.PREFIX + "mylocation_button"]
                if change == "unknown": nodes[0].set("content-desc", "Exit navigation")
                if change == "missing": nodes[0].set("resource-id", maps.PREFIX + "unrelated_button")
                if change == "duplicate": tree[0].append(deepcopy(nodes[0]))
            with self.subTest(change=change), self.assertRaises(maps.MapsPreferencesError):
                maps.classify_maps_page(mutated("home_compass", alter))

    def test_compass_home_read_preserves_units_and_returns_same_home_kind(self):
        snapshot, device = self.collect(["home_compass", "profile", "settings_miles", "units_miles",
                                         "settings_miles", "home_compass"])
        self.assertEqual(snapshot["status"], "ok", snapshot)
        self.assertEqual(snapshot["distance_units"], "miles")
        self.assertEqual(snapshot["original_page"], snapshot["restored_page"])
        self.assertEqual(device.actions[-1], {"op": "back"})
        self.assertEqual(maps.check_maps_preferences(self.rule("miles"), {maps.SOURCE: snapshot})["status"], "true")

    def test_settings_origin_reads_and_returns_without_changing_any_visible_setting(self):
        for units in ("automatic", "miles", "kilometers"):
            snapshot, device = self.collect(["settings_" + units, "units_" + units, "settings_" + units], label=units)
            self.assertEqual(snapshot["status"], "ok", snapshot)
            self.assertEqual(snapshot["evidence"]["settings_before"], snapshot["evidence"]["settings_after"])
            self.assertEqual(len(device.actions), 2)
            self.assertEqual(maps.check_maps_preferences(self.rule(units), {maps.SOURCE: snapshot})["status"], "true")

    def test_dialog_origin_reads_saved_radio_state_without_any_navigation(self):
        for units in ("automatic", "miles", "kilometers"):
            snapshot, device = self.collect(["units_" + units], label=units)
            self.assertEqual(snapshot["status"], "ok", snapshot)
            self.assertEqual(device.actions, [])
            self.assertEqual(len(snapshot["captures"]), 1)
            self.assertEqual(maps.check_maps_preferences(self.rule(units), {maps.SOURCE: snapshot})["status"], "true")

    def test_duplicate_missing_unknown_or_unchecked_unit_options_are_errors(self):
        def options(tree):
            return [n for n in tree.iter("node") if n.get("class") == "android.widget.CheckedTextView"]
        changes = [lambda tree: options(tree)[0].set("checked", "true"),
                   lambda tree: options(tree)[1].set("checked", "false"),
                   lambda tree: options(tree)[1].attrib.pop("checked"),
                   lambda tree: options(tree)[0].set("text", "Kilometers"),
                   lambda tree: options(tree)[0].set("text", "Nautical miles"),
                   lambda tree: tree[0].append(deepcopy(options(tree)[0])),
                   lambda tree: options(tree)[1].set("package", "other.app"),
                   lambda tree: options(tree)[1].set("enabled", "false")]
        for index, change in enumerate(changes):
            state = mutated("units_kilometers", change)
            snapshot, device = self.collect([state], label=str(index))
            self.assertEqual(snapshot["status"], "error")
            self.assertEqual(device.actions, [])

    def test_unknown_initial_pages_overlays_or_foreign_packages_do_not_trigger_navigation(self):
        cases = [mutated("home", lambda tree: [n.set("content-desc", "Private place") for n in tree.iter("node")
                                               if n.get("resource-id") == maps.PREFIX + "search_omnibox_text_box"]),
                 mutated("home", lambda tree: ET.SubElement(tree[0], "node", {"package": "com.android.systemui"})),
                 mutated("home", lambda tree: ET.SubElement(tree[0], "node", {"package": maps.PACKAGE, "class": "android.app.Dialog"})),
                 mutated("profile", lambda tree: [n.set("text", "Account owner") for n in tree.iter("node")
                                                   if n.get("resource-id") == maps.PREFIX + "sign_in_button"])]
        foreign = recorded("home")
        foreign["activity"] = ["other.app/.Main"]
        cases.append(foreign)
        for index, state in enumerate(cases):
            snapshot, device = self.collect([state], label=str(index))
            self.assertEqual(snapshot["status"], "error")
            self.assertEqual(device.actions, [])

    def test_unsupported_scrolled_settings_or_ambiguous_distance_row_is_error(self):
        def title(tree):
            return next(n for n in tree.iter("node") if n.get("resource-id") == "android:id/title"
                        and n.get("text") == "Distance units")
        for index, change in enumerate((lambda tree: title(tree).set("text", "Other setting"),
                                        lambda tree: tree[0].append(deepcopy(title(tree))),
                                        lambda tree: next(n for n in tree.iter("node") if n.get("text") == "Offline maps settings").set("text", "Scrolled away"))):
            state = mutated("settings_kilometers", change)
            snapshot, device = self.collect([state], label=str(index))
            self.assertEqual(snapshot["status"], "error")
            self.assertEqual(device.actions, [])

    def test_changed_summary_or_other_visible_setting_during_read_is_error(self):
        other = mutated("settings_kilometers", lambda tree: next(n for n in tree.iter("node")
                          if n.get("resource-id") == maps.PREFIX + "switchWidget").set("checked", "true"))
        for index, terminal in enumerate((recorded("settings_miles"), other)):
            snapshot, device = self.collect(["settings_kilometers", "units_kilometers", terminal], label=str(index))
            self.assertEqual(snapshot["status"], "error")
            self.assertFalse(snapshot["restored"])
            self.assertEqual(len(device.actions), 2)
            self.assertEqual(maps.check_maps_preferences(self.rule(), {maps.SOURCE: snapshot})["status"], "error")

    def test_restore_failure_and_unknown_intermediate_page_stop_without_guessing_back(self):
        # Settings Back must return the measured home; a different recognized
        # page is an error rather than permission to keep navigating.
        snapshot, device = self.collect(["home", "profile", "settings_miles", "units_miles",
                                         "settings_miles", "profile"])
        self.assertEqual(snapshot["status"], "error")
        self.assertFalse(snapshot["restored"])
        self.assertEqual(len(device.actions), 5)
        unknown = mutated("settings_miles", lambda tree: next(n for n in tree.iter("node")
                          if n.get("text") == "Distance units").set("text", "Unknown"))
        snapshot, device = self.collect(["profile", unknown], label="unknown")
        self.assertEqual(snapshot["status"], "error")
        self.assertEqual(len(device.actions), 1)

    def test_stale_source_is_waited_through_but_permanent_stale_state_times_out(self):
        snapshot, device = self.collect(["settings_miles", "settings_miles", "units_miles", "settings_miles"])
        self.assertEqual(snapshot["status"], "ok", snapshot)
        self.assertEqual(len(device.actions), 2)
        self.assertEqual(maps.check_maps_preferences(self.rule("miles"), {maps.SOURCE: snapshot})["status"], "true")
        snapshot, device = self.collect(["home"], label="stale")
        self.assertEqual(snapshot["status"], "error")
        self.assertEqual(len(device.actions), 1)
        self.assertIn("timeout", snapshot["error"]["message"])

    def test_expired_deadline_failed_action_and_unit_option_whitelist_refusal(self):
        snapshot, device = self.collect(["home"], label="expired", deadline=99)
        self.assertEqual(snapshot["status"], "error")
        self.assertEqual(device.index, 0)
        device = FakeDevice([recorded("home")])
        device.action_result = {"success": False}
        snapshot = maps.read_maps_preferences(device, self.directory / "failed")
        self.assertEqual(snapshot["status"], "error")
        self.assertEqual(len(device.actions), 1)
        reader = maps._Reader(device, self.directory, 200, {"actions": [], "captures": []})
        with self.assertRaisesRegex(maps.MapsPreferencesError, "whitelist"):
            reader.go({"op": "click", "target": {"by": "xpath", "value": '//*[@text="Miles"]'}}, "units", "settings")
        self.assertEqual(len(device.actions), 1)

    def test_missing_inconsistent_or_unrestored_receipts_are_error_not_false(self):
        good, _ = self.collect(["settings_kilometers", "units_kilometers", "settings_kilometers"])
        mutations = [lambda s: s.pop("evidence"), lambda s: s.update(restored=False),
                     lambda s: s.update(restored_page="home"), lambda s: s.update(distance_units="unknown"),
                     lambda s: s["evidence"]["units_dialog"]["checked"].update(miles=True),
                     lambda s: s["evidence"].pop("settings_after"), lambda s: s["captures"].pop(1),
                     lambda s: s["actions"].clear(), lambda s: s["captures"][0].pop("xml_sha256")]
        for change in mutations:
            state = deepcopy(good)
            change(state)
            self.assertEqual(maps.check_maps_preferences(self.rule(), {maps.SOURCE: state})["status"], "error")
        self.assertEqual(maps.check_maps_preferences(self.rule(), {})["status"], "error")

    def test_rule_schema_requires_package_enum_and_only_named_optional_ui_check(self):
        maps.validate_maps_preferences_rule({**self.rule(), "ui_check": "maps_2011_home"})
        cases = [{**self.rule(), "package": "other.app"}, {**self.rule(), "expected_units": "Miles"},
                 {**self.rule(), "ui_check": " "}, {**self.rule(), "unknown": True}, {"source": maps.SOURCE}]
        for rule in cases:
            with self.assertRaises(ValueError):
                maps.validate_maps_preferences_rule(rule)


if __name__ == "__main__":
    unittest.main()

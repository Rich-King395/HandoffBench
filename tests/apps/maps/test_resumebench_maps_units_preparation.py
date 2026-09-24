"""Maps 2011 external fixture preparation, using the real private UI reader.

The device below replays recorded page XML in a synthetic transition graph.
It cannot contact an emulator; these runs are not device success claims.
"""

from tests.paths import TESTS_ROOT
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from resumebench.evaluation.apps import maps_preferences as preferences
from scripts.maps import prepare_maps_2011 as prep

FIXTURES = TESTS_ROOT / "fixtures/maps_preferences_2011"


def recorded(name):
    state = json.loads((FIXTURES / (name + ".json")).read_text())
    state["xml"] = (FIXTURES / (name + ".xml")).read_text()
    return state


class RecordedDevice:
    """Explicit measured page transitions; no inferred action or auto-retry."""
    def __init__(self, page="home", units="miles"):
        self.page, self.units = page, units
        self.actions, self.captures = [], []
        self.fail = None
        self.capture_change = None

    def capture(self, directory, deadline=None):
        name = self.page + "_" + self.units if self.page in {"settings", "units"} else self.page
        state = recorded(name) if self.page in preferences.PAGES else {
            "activity": [preferences.ACTIVITY], "xml": '<hierarchy><node package="' + prep.PACKAGE + '" text="Unknown page"/></hierarchy>'}
        self.captures.append({"directory": Path(directory), "page": self.page, "units": self.units, "deadline": deadline})
        return self.capture_change(Path(directory), state) if self.capture_change else deepcopy(state)

    def execute_control(self, action, deadline=None):
        self.actions.append(deepcopy(action))
        if self.fail is not None and self.fail(action):return {"success": False}
        if action == {"op": "activate_app", "package": prep.PACKAGE}:pass
        elif action == {"op": "back"}:
            self.page = {"units": "settings", "settings": "home", "profile": "home"}[self.page]
        elif action == {"op": "click", "target": prep.PROFILE}:
            if self.page != "home":raise AssertionError("Profile outside known home")
            self.page = "profile"
        elif action == {"op": "click", "target": prep.SETTINGS}:
            if self.page != "profile":raise AssertionError("Settings outside known profile")
            self.page = "settings"
        elif action == {"op": "click", "target": prep.UNITS}:
            if self.page != "settings":raise AssertionError("Units outside known Settings")
            self.page = "units"
        elif action == {"op": "click", "target": prep.MILES}:
            if self.page != "units":raise AssertionError("Preference write outside known dialog")
            self.units, self.page = "miles", "settings"
        else:raise AssertionError("Unexpected fixture action: " + repr(action))
        return {"success": True}


class MapsUnitsPreparationTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory, self.clock = Path(directory.name), 100.0
        monotonic = patch.object(prep.time, "monotonic", side_effect=lambda: self.clock)
        sleep = patch.object(prep.time, "sleep", side_effect=self.advance)
        monotonic.start(); sleep.start()
        self.addCleanup(monotonic.stop); self.addCleanup(sleep.stop)
        self.count = 0

    def advance(self, seconds):self.clock += seconds

    def helper(self, page="home", units="miles"):
        self.count += 1
        directory = self.directory / str(self.count); directory.mkdir()
        device, report = RecordedDevice(page, units), {}
        return prep.MapsUnitsPreparer(device, directory, report), device, report

    def preference_writes(self, device):
        return [a for a in device.actions if a == {"op": "click", "target": prep.MILES}]

    def test_helper_navigation_reuses_calibrated_clickable_row_selectors(self):
        self.assertEqual(prep.PROFILE, preferences.HOME_PROFILE_SELECTOR)
        self.assertEqual(prep.SETTINGS, preferences.PROFILE_SETTINGS_SELECTOR)
        self.assertEqual(prep.UNITS, preferences.SETTINGS_UNITS_SELECTOR)

    def test_existing_miles_on_each_supported_page_reaches_baseline_without_preference_write(self):
        for page in sorted(preferences.PAGES):
            with self.subTest(page=page):
                helper, device, report = self.helper(page)
                helper.run("baseline")
                self.assertEqual(report["original_units"], "miles")
                self.assertEqual(report["initial_preferences"]["original_page"], page)
                self.assertTrue(report["initial_preferences"]["restored"])
                self.assertEqual((device.page, device.units), ("home", "miles"))
                self.assertEqual(report["final_check"], "maps_2011_home")
                self.assertEqual(self.preference_writes(device), [])

    def test_entry_is_an_independently_verified_miles_dialog_from_each_page(self):
        for page in sorted(preferences.PAGES):
            with self.subTest(page=page):
                helper, device, report = self.helper(page)
                helper.run("entry")
                self.assertEqual((device.page, device.units), ("units", "miles"))
                self.assertEqual(report["final_preferences"]["original_page"], "units")
                self.assertTrue(report["final_preferences"]["restored"])
                self.assertEqual(report["final_preferences"]["actions"], [])
                self.assertEqual(report["final_check"], "maps_2011_entry")
                self.assertEqual(self.preference_writes(device), [])

    def test_automatic_or_kilometers_requires_authorization_on_each_page(self):
        for page in sorted(preferences.PAGES):
            for units in ("automatic", "kilometers"):
                with self.subTest(page=page, units=units):
                    helper, device, report = self.helper(page, units)
                    with self.assertRaisesRegex(prep.PreparationError, "--reset-distance-units"):
                        helper.run("baseline")
                    self.assertEqual((device.page, device.units), (page, units))
                    self.assertEqual(self.preference_writes(device), [])
                    self.assertNotIn("final_state", report)

    def test_explicit_reset_selects_miles_once_then_separately_verifies_entry_or_home(self):
        for desired in ("baseline", "entry"):
            for units in ("automatic", "kilometers"):
                for page in sorted(preferences.PAGES):
                    with self.subTest(desired=desired, page=page, units=units):
                        helper, device, report = self.helper(page, units)
                        helper.run(desired, reset_distance_units=True)
                        self.assertEqual(report["original_units"], units)
                        self.assertEqual(len(self.preference_writes(device)), 1)
                        self.assertEqual(device.page, "units" if desired == "entry" else "home")
                        self.assertEqual(report["final_preferences"]["distance_units"], "miles")
                        self.assertEqual(report["final_units"], "miles")

    def test_clean_requires_explicit_authorization_even_when_already_miles(self):
        helper, device, report = self.helper()
        with self.assertRaisesRegex(prep.PreparationError, "--reset-distance-units"):
            helper.run("clean")
        self.assertEqual(self.preference_writes(device), [])
        self.assertNotIn("final_state", report)
        helper, device, report = self.helper("units", "kilometers")
        helper.run("clean", reset_distance_units=True)
        self.assertEqual(report["final_state"], "clean")
        self.assertEqual((device.page, device.units), ("home", "miles"))
        self.assertEqual(len(self.preference_writes(device)), 1)

    def test_unknown_initial_page_never_gets_back_or_setting_actions(self):
        helper, device, report = self.helper("unknown")
        with self.assertRaisesRegex(prep.PreparationError, "expected recorded page"):
            helper.run("entry", reset_distance_units=True)
        self.assertEqual(device.actions, [{"op": "activate_app", "package": prep.PACKAGE}])
        self.assertNotIn("initial_preferences", report)

    def test_initial_private_read_that_cannot_restore_stops_before_reset(self):
        helper, device, report = self.helper("units", "kilometers")
        for status, restored in (("error", False), ("ok", False), ("error", True)):
            with self.subTest(status=status, restored=restored):
                with patch.object(preferences, "read_maps_preferences", return_value={"status": status, "restored": restored, "distance_units": "kilometers"}):
                    with self.assertRaisesRegex(prep.PreparationError, "evidence/restoration failed"):
                        helper.run("baseline", reset_distance_units=True)
                self.assertEqual(self.preference_writes(device), [])
                self.assertNotIn("final_state", report)

    def test_failed_reset_click_is_sent_once_without_retry_or_final_claim(self):
        helper, device, report = self.helper("units", "automatic")
        device.fail = lambda action: action.get("target") == prep.MILES
        with self.assertRaisesRegex(prep.PreparationError, "no retry"):
            helper.run("baseline", reset_distance_units=True)
        self.assertEqual(len(self.preference_writes(device)), 1)
        self.assertEqual(report["actions"][-1]["status"], "attempted")
        self.assertNotIn("final_preferences", report)
        self.assertEqual(device.units, "automatic")

    def test_unsaved_reset_summary_is_failure_and_not_retried(self):
        helper, device, report = self.helper("units", "kilometers")
        original = device.execute_control
        def unsaved(action, deadline=None):
            result = original(action, deadline)
            if action.get("target") == prep.MILES:device.units = "kilometers"
            return result
        device.execute_control = unsaved
        with self.assertRaisesRegex(prep.PreparationError, "Miles was not saved"):
            helper.run("entry", reset_distance_units=True)
        self.assertEqual(len(self.preference_writes(device)), 1)
        self.assertNotIn("final_preferences", report)

    def test_final_private_reader_unrestored_or_wrong_unit_cannot_pass(self):
        real_read = preferences.read_maps_preferences
        for patch_kind in ("unrestored", "wrong_unit"):
            helper, device, report = self.helper("units")
            def modified(device, directory, *, deadline=None):
                result = real_read(device, directory, deadline=deadline)
                if Path(directory).name == "final_preferences":
                    if patch_kind == "unrestored":result["restored"] = False
                    else:result["distance_units"] = "kilometers"
                return result
            with self.subTest(patch_kind=patch_kind), patch.object(preferences, "read_maps_preferences", side_effect=modified):
                with self.assertRaises(prep.PreparationError):helper.run("entry")
            self.assertNotIn("final_state", report)
            self.assertEqual(self.preference_writes(device), [])

    def test_final_capture_must_independently_match_required_page_and_miles(self):
        for desired, replacement in (("entry", "units_kilometers"), ("entry", "settings_miles"), ("baseline", "profile")):
            helper, device, report = self.helper("units")
            device.capture_change = lambda path, state, replacement=replacement: (
                recorded(replacement) if path.name.endswith("_final") else state)
            with self.subTest(desired=desired, replacement=replacement), self.assertRaisesRegex(prep.PreparationError, "Final independent"):
                helper.run(desired)
            self.assertEqual(report["final_preferences"]["distance_units"], "miles")
            self.assertNotIn("final_state", report)

    def test_unknown_transition_is_waited_without_additional_mutation_or_blind_back(self):
        helper, device, _ = self.helper("home")
        # Direct helper navigation tests use no private-reader navigation.
        unknown = {"activity": [preferences.ACTIVITY], "xml": '<hierarchy><node package="' + prep.PACKAGE + '" text="Unknown"/></hierarchy>'}
        device.capture_change = lambda path, state: unknown
        with self.assertRaisesRegex(prep.PreparationError, "expected recorded page"):
            helper.units(recorded("home"))
        self.assertEqual(device.actions, [{"op": "click", "target": prep.PROFILE}])

    def test_expired_deadline_prevents_actions_and_late_result_stays_attempted(self):
        helper, device, report = self.helper()
        self.clock = helper.deadline
        with self.assertRaisesRegex(prep.PreparationError, "deadline"):
            helper.action({"op": "activate_app", "package": prep.PACKAGE})
        self.assertEqual(device.actions, [])
        self.assertEqual(report["actions"], [])
        helper, device, report = self.helper()
        original = device.execute_control
        def late(action, deadline=None):
            result = original(action, deadline); self.clock = helper.deadline; return result
        device.execute_control = late
        with self.assertRaisesRegex(prep.PreparationError, "deadline"):
            helper.action({"op": "activate_app", "package": prep.PACKAGE})
        self.assertEqual(len(device.actions), 1)
        self.assertEqual(report["actions"][0]["status"], "attempted")

    def test_expired_capture_or_late_evidence_never_reaches_preference_write(self):
        helper, device, report = self.helper("units", "kilometers")
        def slow_read(*args, **kwargs):
            self.clock = helper.deadline
            return {"status": "ok", "restored": True, "distance_units": "kilometers"}
        with patch.object(preferences, "read_maps_preferences", side_effect=slow_read):
            with self.assertRaisesRegex(prep.PreparationError, "deadline"):
                helper.run("baseline", reset_distance_units=True)
        self.assertEqual(self.preference_writes(device), [])
        self.assertNotIn("final_state", report)
        with self.assertRaisesRegex(prep.PreparationError, "deadline"):helper.capture("expired")

    def test_invalid_requested_state_never_activates_device(self):
        helper, device, _ = self.helper()
        with self.assertRaisesRegex(prep.PreparationError, "Unknown preparation"):
            helper.run("discard-all")
        self.assertEqual(device.actions, [])


if __name__ == "__main__":
    unittest.main()

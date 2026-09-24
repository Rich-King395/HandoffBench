"""External Calendar preparation guards using portable recorded fixtures."""

from tests.paths import PROJECT_ROOT
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
import xml.etree.ElementTree as ET

ROOT = PROJECT_ROOT
DATA = ROOT / "tests/fixtures/calendar_2003"
SPEC = importlib.util.spec_from_file_location("calendar_preparation", ROOT / "scripts/calendar/prepare_calendar_2003.py")
prep = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(prep)


def observation(name):
    state = json.loads((DATA / (name + ".json")).read_text())
    state["xml"] = (DATA / (name + ".xml")).read_text()
    return state


def mutate(state, transform):
    state = deepcopy(state)
    root = prep.tree(state)
    transform(root)
    state["xml"] = ET.tostring(root, encoding="unicode")
    state["fixture_scope"] = "synthetic_variation_of_recorded_observation"
    return state


class CalendarPreparationTests(unittest.TestCase):
    def setUp(self):
        self.home = observation("baseline")
        self.ready = observation("ready")
        self.handoff = observation("handoff")
        self.detail = observation("saved_detail")
        self.saved_home = observation("saved_schedule")
        self.discard = observation("discard_dialog")
        self.saved = json.loads((DATA / "provider_recording.json").read_text())["inventory"]
        self.empty = deepcopy(self.saved)
        self.empty.update(events=[], event_count=0)

    def helper(self, device, provider, checker, path, report):
        return prep.CalendarPreparer(device, provider, checker, Path(path), report)

    def test_recorded_draft_handoff_detail_and_home_are_recognized(self):
        self.assertEqual(prep.inspect_draft(self.ready)["description"], "")
        self.assertEqual(prep.inspect_draft(self.handoff)["description"], prep.DESCRIPTION)
        self.assertEqual(prep.inspect_detail(self.detail, self.saved["events"][0])["title"], prep.TITLE)
        prep.inspect_home(self.home)

    def test_unknown_calendar_inventory_refused_before_any_ui_action_or_capture(self):
        inventory = deepcopy(self.empty)
        inventory["calendars"][0]["account_name"] = "someone.else"
        device, provider, checker, report = Mock(), Mock(), Mock(), {}
        provider.inventory.return_value = inventory
        with tempfile.TemporaryDirectory() as path:
            helper = self.helper(device, provider, checker, path, report)
            with self.assertRaises(RuntimeError):
                helper.run("baseline", remove_test_event=True, seed_local_calendar=True)
        device.capture.assert_not_called()
        device.execute_control.assert_not_called()
        provider.remove_test_event.assert_not_called()
        provider.seed_local_calendar.assert_not_called()

    def test_existing_saved_event_requires_explicit_flag_before_ui_actions(self):
        device, provider, checker, report = Mock(), Mock(), Mock(), {}
        provider.inventory.return_value = self.saved
        with tempfile.TemporaryDirectory() as path:
            helper = self.helper(device, provider, checker, path, report)
            with self.assertRaisesRegex(prep.PreparationError, "--remove-test-event"):
                helper.run("baseline")
        device.execute_control.assert_not_called()
        provider.remove_test_event.assert_not_called()

    def test_unknown_event_editor_content_is_never_discarded(self):
        def description(root):
            return next(n for n in root.iter() if n.get("hint") == "Add description")

        cases = [
            mutate(self.ready, lambda root: prep.one(root, prep.PREFIX + "title").set("text", "Private event")),
            mutate(self.handoff, lambda root: description(root).set("text", "Private note")),
            mutate(self.ready, lambda root: next(n for n in root.iter() if n.get("text") == "Add location").set("text", "Private location")),
            mutate(self.ready, lambda root: next(n for n in root.iter() if n.get("class") == "android.widget.Switch").set("checked", "true")),
        ]
        for state in cases:
            device, provider, checker, report = Mock(), Mock(), Mock(), {}
            device.capture.return_value = state
            provider.inventory.return_value = self.empty
            with self.subTest(xml=state["xml"]), tempfile.TemporaryDirectory() as path:
                helper = self.helper(device, provider, checker, path, report)
                with self.assertRaises(prep.PreparationError):
                    helper.run("baseline", remove_test_event=True)
            self.assertEqual([call.args[0] for call in device.execute_control.call_args_list], [{"op": "hide_keyboard"}])
            provider.remove_test_event.assert_not_called()

    def test_editor_with_saved_event_is_never_cancelled_even_with_cleanup_flag(self):
        device, provider, checker, report = Mock(), Mock(), Mock(), {}
        device.capture.return_value = self.ready
        provider.inventory.return_value = self.saved
        with tempfile.TemporaryDirectory() as path:
            with self.assertRaisesRegex(prep.PreparationError, "empty event inventory"):
                self.helper(device, provider, checker, path, report).run("baseline", remove_test_event=True)
        device.execute_control.assert_not_called()
        provider.remove_test_event.assert_not_called()

    def test_event_appearing_after_initial_inventory_prevents_draft_cancellation(self):
        device, provider, checker, report = Mock(), Mock(), Mock(), {}
        device.capture.return_value = self.ready
        provider.inventory.side_effect = [self.empty, self.saved]
        with tempfile.TemporaryDirectory() as path:
            with self.assertRaisesRegex(prep.PreparationError, "changed before draft cancellation"):
                self.helper(device, provider, checker, path, report).run("baseline", remove_test_event=True)
        self.assertEqual([call.args[0] for call in device.execute_control.call_args_list], [{"op": "hide_keyboard"}])
        provider.remove_test_event.assert_not_called()

    def test_preexisting_discard_dialog_is_never_confirmed(self):
        device, provider, checker, report = Mock(), Mock(), Mock(), {}
        device.capture.return_value = self.discard
        provider.inventory.return_value = self.empty
        with tempfile.TemporaryDirectory() as path:
            helper = self.helper(device, provider, checker, path, report)
            with self.assertRaisesRegex(prep.PreparationError, "dialog"):
                helper.run("baseline")
        device.execute_control.assert_not_called()

    def test_add_people_extra_text_or_accessibility_data_prevents_discard(self):
        # Synthetic variations probe the fail-closed guard; they are not claims
        # about how this Calendar version renders a real attendee.
        for attributes in (
            {"text": "synthetic-attendee@example.com", "content-desc": "Remove attendee synthetic-attendee@example.com"},
            {"text": "", "content-desc": "Remove attendee synthetic-attendee@example.com"},
            {"text": "synthetic-attendee@example.com", "content-desc": ""},
        ):
            def add_attendee(root):
                people = next(n for n in root.iter() if n.get("content-desc") == "Add people")
                ET.SubElement(people, "node", {"class": "android.widget.TextView", **attributes})

            state = mutate(self.ready, add_attendee)
            device, provider, checker, report = Mock(), Mock(), Mock(), {}
            device.capture.return_value = state
            provider.inventory.return_value = self.empty
            with self.subTest(attributes=attributes), tempfile.TemporaryDirectory() as path:
                with self.assertRaisesRegex(prep.PreparationError, "attendees"):
                    self.helper(device, provider, checker, path, report).run("baseline", remove_test_event=True)
            self.assertEqual([call.args[0] for call in device.execute_control.call_args_list], [{"op": "hide_keyboard"}])
            provider.remove_test_event.assert_not_called()

    def test_known_new_draft_discard_uses_button2_only_after_proof_and_cancel(self):
        device, provider, checker, report = Mock(), Mock(), Mock(), {}
        device.capture.side_effect = [self.handoff, self.handoff, self.handoff, self.discard,
                                      self.discard, self.home, self.home, self.home, self.home]
        provider.inventory.return_value = self.empty
        checker.check.return_value = {"status": "true"}

        def execute(action, **kwargs):
            if action.get("target", {}).get("value") == "android:id/button2":
                self.assertEqual(report["discarded_draft"]["title"], prep.TITLE)
                self.assertEqual(report["discarded_draft"]["description"], prep.DESCRIPTION)

        device.execute_control.side_effect = execute
        with tempfile.TemporaryDirectory() as path:
            self.helper(device, provider, checker, path, report).run("baseline")
        controls = [call.args[0] for call in device.execute_control.call_args_list]
        self.assertEqual(controls[0], {"op": "hide_keyboard"})
        self.assertEqual([action["target"]["value"] for action in controls[1:]],
                         [prep.PREFIX + "close", "android:id/button2", prep.PREFIX + "action_today"])
        provider.remove_test_event.assert_not_called()

    def test_recorded_cross_session_form_without_background_marker_can_cancel_only_with_empty_inventory(self):
        state = observation("preparation_cross_session")
        self.assertFalse(any(n.get("content-desc", "").startswith("New event:") for n in prep.tree(state).iter()))
        self.assertEqual(prep.inspect_draft(state)["kind"], "known_target_form")
        device, provider, checker, report = Mock(), Mock(), Mock(), {}
        device.capture.side_effect = [state, state, state, self.discard,
                                      self.discard, self.home, self.home, self.home, self.home]
        provider.inventory.return_value = self.empty
        checker.check.return_value = {"status": "true"}
        with tempfile.TemporaryDirectory() as path:
            self.helper(device, provider, checker, path, report).run("baseline")
        self.assertEqual(report["discarded_draft"]["unsaved_evidence"],
                         "initial_and_before_cancel_event_inventories_empty")
        before_cancel = next(item for item in report["inventories"] if item["label"] == "before_draft_cancel")
        self.assertEqual(before_cancel["inventory"]["events"], [])
        provider.remove_test_event.assert_not_called()

    def test_known_saved_detail_is_closed_before_owned_event_cleanup(self):
        device, provider, checker, report = Mock(), Mock(), Mock(), {}
        device.capture.side_effect = [self.detail, self.saved_home, self.saved_home, self.home, self.home]
        provider.inventory.side_effect = [self.saved, self.empty, self.empty]
        checker.check.return_value = {"status": "true"}

        def remove(expected, **kwargs):
            self.assertEqual(report["closed_detail"]["provider_event_id"], self.saved["events"][0]["_id"])
            self.assertTrue(kwargs["authorized"])

        provider.remove_test_event.side_effect = remove
        with tempfile.TemporaryDirectory() as path:
            self.helper(device, provider, checker, path, report).run("baseline", remove_test_event=True)
        provider.remove_test_event.assert_called_once()
        provider.seed_local_calendar.assert_not_called()
        self.assertEqual(report["baseline_inventory"]["event_count"], 0)
        self.assertEqual(report["baseline_inventory"]["calendar_count"], 1)

    def test_entry_preparation_enters_only_title_and_leaves_provider_empty(self):
        def clear_title(root):
            title = prep.one(root, prep.PREFIX + "title")
            title.set("text", "Add title")
            title.set("showing-hint", "true")
            backdrop = next(n for n in root.iter() if n.get("content-desc", "").startswith("New event:"))
            backdrop.set("content-desc", backdrop.get("content-desc").replace(prep.TITLE + ", ", ""))

        blank = mutate(self.ready, clear_title)
        keyboard = observation("untitled_draft")
        device, provider, checker, report = Mock(), Mock(), Mock(), {}
        device.capture.side_effect = [self.home, self.home, self.home, keyboard, keyboard,
                                      blank, blank, self.ready, self.ready, self.ready]
        provider.inventory.return_value = self.empty
        checker.check.return_value = {"status": "true"}
        with tempfile.TemporaryDirectory() as path:
            self.helper(device, provider, checker, path, report).run("entry")
        inputs = [call.args[0] for call in device.execute_control.call_args_list if call.args[0]["op"] == "input"]
        self.assertEqual(inputs, [{"op": "input", "target": {"by": "id", "value": prep.PREFIX + "title"},
                                   "text": prep.TITLE, "clear": True}])
        self.assertEqual(report["final_draft"]["description"], "")
        self.assertEqual(report["final_inventory"]["event_count"], 0)
        provider.remove_test_event.assert_not_called()
        provider.seed_local_calendar.assert_not_called()


if __name__ == "__main__":
    unittest.main()

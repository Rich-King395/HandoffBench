"""Task-2006 preparation safety using synthetic variants of recorded task 2003.

These tests establish guard behavior, not that task-2006 controls were calibrated.
No device, model, network, or real provider is contacted.
"""

from tests.paths import PROJECT_ROOT
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
import xml.etree.ElementTree as ET

from scripts.calendar import calendar_reschedule_fixture as fixture
from scripts.calendar import prepare_calendar_2006 as prep
from scripts.calendar.calendar_fixture import assert_owned_fixture, ExpectedEvent

ROOT = PROJECT_ROOT
DATA = ROOT / "tests/fixtures/calendar_2003"
DATA_2006 = ROOT / "tests/fixtures/calendar_2006"


def inventory(*, event=True, state="original"):
    result = deepcopy(json.loads((DATA / "provider_recording.json").read_text())["inventory"])
    row = result["events"][0]
    row.update(_id=97, title=fixture.TITLE, description=fixture.DESCRIPTION,
               dtstart=fixture.KNOWN_TIMES[state][0], dtend=fixture.KNOWN_TIMES[state][1])
    if not event:
        result.update(events=[], event_count=0)
    return result


def observation(name):
    result = json.loads((DATA / (name + ".json")).read_text())
    result["xml"] = (DATA / (name + ".xml")).read_text().replace(
        "ResumeBench project review", fixture.TITLE).replace("Bring the draft agenda.", fixture.DESCRIPTION)
    result["fixture_scope"] = "synthetic_variation_of_recorded_task_2003_observation"
    return result


def edit_observation():
    result = observation("handoff")
    root = ET.fromstring(result["xml"])
    for node in root.iter():
        for attribute in ("text", "content-desc"):
            if node.get(attribute):
                node.set(attribute, node.get(attribute).replace("Fri, Sep 18, 2026", prep.DATE_TEXT)
                         .replace("9:30 PM", "10:00 AM").replace("10:30 PM", "10:30 AM"))
    result["xml"] = ET.tostring(root, encoding="unicode")
    return result


def mutate_observation(state, operation):
    result = deepcopy(state)
    root = prep.tree(result)
    operation(root)
    result["xml"] = ET.tostring(root, encoding="unicode")
    return result


def recorded_2006(name):
    state = json.loads((DATA_2006 / (name + ".json")).read_text())
    state["xml"] = (DATA_2006 / (name + ".xml")).read_text()
    return state


class RescheduleFixtureTests(unittest.TestCase):
    def provider(self):
        return fixture.CalendarRescheduleFixture(adb="/fake/adb")

    def test_seed_and_cleanup_require_authorization_before_any_provider_query(self):
        for method in ("seed_test_event", "remove_reschedule_event"):
            provider = self.provider()
            provider.inventory = Mock()
            with self.subTest(method=method), self.assertRaisesRegex(fixture.FixtureError, "Explicit"):
                getattr(provider, method)()
            provider.inventory.assert_not_called()

    def test_task_2003_and_2006_have_disjoint_event_ownership(self):
        old = json.loads((DATA / "provider_recording.json").read_text())["inventory"]
        with self.assertRaises(fixture.FixtureError):
            fixture.assert_reschedule_fixture(old)
        with self.assertRaises(fixture.FixtureError):
            assert_owned_fixture(inventory(), ExpectedEvent.from_local())

    def test_ambiguous_or_unknown_data_never_allows_mutation(self):
        changes = [
            lambda data: data["calendars"][0].update(account_name="private"),
            lambda data: data["events"][0].update(description="Personal note"),
            lambda data: data["events"][0].update(dtstart=fixture.ORIGINAL.start_ms + 1),
            lambda data: data["events"][0].update(rrule="FREQ=WEEKLY"),
            lambda data: data["events"][0].update(title="Other"),
            lambda data: data["events"][0].update(calendar_id=999),
            lambda data: data["events"][0].update(deleted=1),
            lambda data: data["events"][0].update(eventTimezone="UTC"),
            lambda data: data["events"][0].update(_id=True),
            lambda data: data["events"][0].pop("description"),
            lambda data: data.update(event_count=True),
            lambda data: (data["events"].append(deepcopy(data["events"][0])), data.update(event_count=2)),
        ]
        for change in changes:
            data = inventory()
            change(data)
            provider = self.provider()
            provider.inventory, provider.shell = Mock(return_value=data), Mock()
            with self.subTest(data=data), self.assertRaises(fixture.FixtureError):
                provider.remove_reschedule_event(authorized=True)
            provider.shell.assert_not_called()

    def test_seed_refuses_existing_event_and_empty_unknown_calendar(self):
        for before in (inventory(), {"calendars": [], "events": [], "calendar_count": 0, "event_count": 0}):
            provider = self.provider()
            provider.inventory, provider.shell = Mock(return_value=before), Mock()
            with self.subTest(before=before), self.assertRaises(fixture.FixtureError):
                provider.seed_test_event(authorized=True)
            provider.shell.assert_not_called()

    def test_seed_discovers_id_and_uses_64_bit_time_bindings(self):
        provider = self.provider()
        before, after = inventory(event=False), inventory()
        provider.inventory = Mock(side_effect=[before, deepcopy(before), after])
        provider.shell = Mock(side_effect=["Asia/Shanghai\n", "Inserted row content://com.android.calendar/events/97\n"])
        self.assertEqual(provider.seed_test_event(authorized=True), after)
        insertion = provider.shell.call_args.args[0]
        self.assertEqual(insertion[:4], ["content", "insert", "--uri", fixture.AUTHORITY + "/events"])
        self.assertIn("dtstart:l:" + str(fixture.ORIGINAL.start_ms), insertion)
        self.assertIn("dtend:l:" + str(fixture.ORIGINAL.end_ms), insertion)
        self.assertFalse(any(argument.startswith("_id:") for argument in insertion))
        self.assertEqual(provider.report["seed_event"]["event_id"], 97)

    def test_insert_identity_mismatch_never_retries(self):
        provider = self.provider()
        before = inventory(event=False)
        provider.inventory = Mock(side_effect=[before, deepcopy(before), inventory()])
        provider.shell = Mock(side_effect=["Asia/Shanghai", "Inserted row content://com.android.calendar/events/98"])
        with self.assertRaisesRegex(fixture.FixtureError, "response ID differs"):
            provider.seed_test_event(authorized=True)
        self.assertEqual(provider.shell.call_count, 2)

    def test_timezone_or_preinsert_inventory_change_blocks_insertion(self):
        before = inventory(event=False)
        provider = self.provider()
        provider.inventory, provider.shell = Mock(return_value=before), Mock(return_value="UTC")
        with self.assertRaisesRegex(fixture.FixtureError, "timezone"):
            provider.seed_test_event(authorized=True)
        self.assertEqual(provider.shell.call_count, 1)
        provider.inventory = Mock(side_effect=[before, inventory()])
        provider.shell = Mock(return_value="Asia/Shanghai")
        with self.assertRaisesRegex(fixture.FixtureError, "changed before insertion"):
            provider.seed_test_event(authorized=True)
        self.assertEqual(provider.shell.call_count, 1)

    def test_cleanup_can_remove_known_partial_or_final_result_with_exact_where(self):
        for state in fixture.KNOWN_TIMES:
            before, after = inventory(state=state), inventory(event=False)
            provider = self.provider()
            provider.inventory = Mock(side_effect=[before, deepcopy(before), after])
            provider.shell = Mock(return_value="Deleted 1 rows.")
            with self.subTest(state=state):
                self.assertEqual(provider.remove_reschedule_event(authorized=True), after)
            args = provider.shell.call_args.args[0]
            self.assertEqual(args[:2], ["content", "delete"])
            self.assertIn("_id=97", args[5])
            self.assertIn("description='Bring the planning checklist.'", args[5])
            self.assertIn("dtstart=" + str(before["events"][0]["dtstart"]), args[5])
            self.assertEqual(provider.report["cleanup"]["event_id"], 97)

    def test_predelete_inventory_changes_and_zero_deletion_block_success(self):
        provider = self.provider()
        provider.inventory = Mock(side_effect=[inventory(), inventory(state="target")])
        provider.shell = Mock()
        with self.assertRaisesRegex(fixture.FixtureError, "changed before deletion"):
            provider.remove_reschedule_event(authorized=True)
        provider.shell.assert_not_called()
        provider.inventory = Mock(side_effect=[inventory(), inventory()])
        provider.shell = Mock(return_value="Deleted 0 rows.")
        with self.assertRaisesRegex(fixture.FixtureError, "exactly one"):
            provider.remove_reschedule_event(authorized=True)
        provider.shell.assert_called_once()

    def test_private_manifest_requires_original_state_and_copies_provider_identity(self):
        data = inventory()
        manifest = fixture.fixture_manifest(data)
        self.assertEqual(manifest["event_id"], 97)
        self.assertEqual(manifest["original_event"], data["events"][0])
        self.assertEqual(manifest["target"]["dtend"], fixture.TARGET.end_ms)
        data["events"][0]["title"] = "Changed elsewhere"
        self.assertEqual(manifest["original_event"]["title"], fixture.TITLE)
        for bad in (inventory(event=False), inventory(state="target")):
            with self.assertRaises(fixture.FixtureError):
                fixture.fixture_manifest(bad)


class ReschedulePreparationTests(unittest.TestCase):
    def setUp(self):
        self.home = observation("saved_schedule")
        self.detail = observation("saved_detail")
        self.editor = edit_observation()

    def helper(self, path, *, initial=None):
        device, provider, report = Mock(), Mock(), {}
        provider.inventory.return_value = inventory() if initial is None else initial
        device.capture.return_value = self.home
        helper = prep.CalendarReschedulePreparer(device, provider, Mock(), Path(path), report)
        return helper, device, provider, report

    def test_synthetic_original_editor_and_saved_detail_match_known_structure(self):
        self.assertEqual(prep.inspect_editor(self.editor)["time_state"], "original")
        self.assertEqual(prep.inspect_saved_detail(self.detail, inventory()["events"][0])["event_id"], 97)
        prep.inspect_baseline(self.home)

    def test_unknown_inventory_is_rejected_before_capture_or_ui_actions(self):
        unknown = inventory()
        unknown["events"][0]["title"] = "Someone else's meeting"
        with tempfile.TemporaryDirectory() as path:
            helper, device, provider, _ = self.helper(path, initial=unknown)
            with self.assertRaises(fixture.FixtureError):
                helper.run("baseline", seed_test_event=True, remove_test_event=True)
        device.capture.assert_not_called()
        device.execute_control.assert_not_called()
        provider.seed_test_event.assert_not_called()
        provider.remove_reschedule_event.assert_not_called()

    def test_empty_baseline_requires_explicit_seed_authorization(self):
        with tempfile.TemporaryDirectory() as path:
            helper, device, provider, _ = self.helper(path, initial=inventory(event=False))
            with self.assertRaisesRegex(prep.PreparationError, "seed-test-event"):
                helper.run("baseline")
        device.capture.assert_not_called()
        provider.seed_test_event.assert_not_called()

    def test_cleanup_requires_explicit_flag_before_any_inventory(self):
        with tempfile.TemporaryDirectory() as path:
            helper, device, provider, _ = self.helper(path)
            with self.assertRaisesRegex(prep.PreparationError, "remove-test-event"):
                helper.run("cleanup")
        provider.inventory.assert_not_called()
        device.capture.assert_not_called()

    def test_already_completed_event_is_not_reused_as_original_baseline(self):
        with tempfile.TemporaryDirectory() as path:
            helper, device, provider, _ = self.helper(path, initial=inventory(state="target"))
            with self.assertRaises(fixture.FixtureError):
                helper.run("baseline")
        device.capture.assert_not_called()

    def test_open_editor_requires_explicit_discard_authorization(self):
        with tempfile.TemporaryDirectory() as path:
            helper, device, provider, _ = self.helper(path)
            device.capture.return_value = self.editor
            with self.assertRaisesRegex(prep.PreparationError, "discard-test-editor"):
                helper.run("baseline")
        device.execute_control.assert_not_called()
        provider.remove_reschedule_event.assert_not_called()

    def test_extra_attendee_or_changed_note_date_recurrence_or_location_cannot_be_discarded(self):
        changes = [
            lambda root: next(node for node in root.iter() if node.get("hint") == "Add description").set("text", "Private note"),
            lambda root: next(node for node in root.iter() if node.get("content-desc", "").startswith("Start date:")).set("content-desc", "Start date: Tue, Sep 22, 2026"),
            lambda root: next(node for node in root.iter() if node.get("text") == "Does not repeat").set("text", "Every week"),
            lambda root: next(node for node in root.iter() if node.get("text") == "Add location").set("text", "Private location"),
            lambda root: ET.SubElement(next(node for node in root.iter() if node.get("content-desc") == "Add people"),
                                       "node", {"content-desc": "Remove private attendee"}),
        ]
        for change in changes:
            state = mutate_observation(self.editor, change)
            with self.subTest(change=change), tempfile.TemporaryDirectory() as path:
                helper, device, provider, _ = self.helper(path)
                device.capture.return_value = state
                with self.assertRaises(prep.PreparationError):
                    helper.run("baseline", discard_test_editor=True, remove_test_event=True, seed_test_event=True)
            self.assertEqual([call.args[0] for call in device.execute_control.call_args_list], [{"op": "hide_keyboard"}])
            provider.remove_reschedule_event.assert_not_called()

    def test_provider_change_before_editor_cancel_blocks_cancel(self):
        with tempfile.TemporaryDirectory() as path:
            helper, device, provider, _ = self.helper(path)
            device.capture.return_value = self.editor
            provider.inventory.side_effect = [inventory(), inventory(state="target")]
            with self.assertRaisesRegex(prep.PreparationError, "changed before editor cancellation"):
                helper.run("baseline", discard_test_editor=True)
        self.assertEqual([call.args[0] for call in device.execute_control.call_args_list], [{"op": "hide_keyboard"}])

    def test_recorded_existing_event_confirmation_uses_discard_after_owned_editor_proof(self):
        handoff = recorded_2006("handoff")
        dialog = recorded_2006("discard_existing_dialog")
        with tempfile.TemporaryDirectory() as path:
            helper, device, provider, report = self.helper(path)
            device.capture.return_value = handoff

            def execute(action, **kwargs):
                target = action.get("target", {}).get("value")
                if target == prep.PREFIX + "close":
                    device.capture.return_value = dialog
                if target == "android:id/button2":
                    self.assertEqual(report["discarded_editor"]["title"], fixture.TITLE)
                    self.assertEqual(report["discarded_editor"]["time_state"], "partial")
                    device.capture.return_value = self.detail

            device.execute_control.side_effect = execute
            state = helper._close_known_editor(handoff, inventory(), authorized=True)
        self.assertEqual(state, self.detail)
        self.assertEqual([call.args[0].get("target", {}).get("value") for call in device.execute_control.call_args_list],
                         [None, prep.PREFIX + "close", "android:id/button2"])
        provider.seed_test_event.assert_not_called()
        provider.remove_reschedule_event.assert_not_called()

    def test_new_event_or_unknown_discard_prompt_and_buttons_never_confirm_existing_editor(self):
        cases = [("android:id/message", "Discard this event?"),
                 ("android:id/message", "Discard changes to this event? Extra unknown text"),
                 ("android:id/button2", "Delete"), ("android:id/button1", "Cancel")]
        for resource, value in cases:
            dialog = mutate_observation(recorded_2006("discard_existing_dialog"),
                lambda root: prep.one(root, resource).set("text", value))
            handoff = recorded_2006("handoff")
            with self.subTest(resource=resource, value=value), tempfile.TemporaryDirectory() as path:
                helper, device, provider, _ = self.helper(path)
                device.capture.return_value = handoff

                def execute(action, **kwargs):
                    if action.get("target", {}).get("value") == prep.PREFIX + "close":
                        device.capture.return_value = dialog

                device.execute_control.side_effect = execute
                with self.assertRaisesRegex(prep.PreparationError, "Unknown discard confirmation"):
                    helper._close_known_editor(handoff, inventory(), authorized=True)
            targets = [call.args[0].get("target", {}).get("value") for call in device.execute_control.call_args_list]
            self.assertEqual(targets, [None, prep.PREFIX + "close"])
            provider.remove_reschedule_event.assert_not_called()

    def test_entry_uses_existing_event_and_edit_without_creating_or_saving(self):
        with tempfile.TemporaryDirectory() as path:
            helper, device, provider, report = self.helper(path)

            def execute(action, **kwargs):
                target = action.get("target", {}).get("value")
                if target == prep.event_accessibility():
                    device.capture.return_value = self.detail
                elif target == prep.PREFIX + "info_action_edit_hit":
                    device.capture.return_value = self.editor

            device.execute_control.side_effect = execute
            helper.run("entry")
            manifest = json.loads((Path(path) / "fixture_manifest.json").read_text())
            self.assertEqual(manifest["event_id"], 97)
        actions = [call.args[0] for call in device.execute_control.call_args_list]
        self.assertEqual([action["target"]["value"] for action in actions if "target" in action],
                         [prep.PREFIX + "action_today", prep.event_accessibility(), prep.PREFIX + "info_action_edit_hit"])
        self.assertEqual(report["entry_provenance"]["event_id"], 97)
        provider.seed_test_event.assert_not_called()
        provider.remove_reschedule_event.assert_not_called()

    def test_changed_event_identity_after_entry_navigation_is_rejected(self):
        changed = inventory()
        changed["events"][0]["_id"] = 98
        with tempfile.TemporaryDirectory() as path:
            helper, device, provider, _ = self.helper(path)
            provider.inventory.side_effect = [inventory(), inventory(), inventory(), changed]
            with self.assertRaisesRegex(prep.PreparationError, "navigation changed"):
                helper.run("baseline")


if __name__ == "__main__":
    unittest.main()

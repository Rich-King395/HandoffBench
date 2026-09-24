"""Undo checkpoint safety and exact visible states, without a device/model."""

from tests.paths import TESTS_ROOT
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from resumebench.evaluation.checks import Checker
from scripts.markor import prepare_markor_2013_rollback as rollback
from tests.apps.markor.test_resumebench_markor_preparation import page as directory_page, snapshot


def editor_page(text=rollback.BASE_TEXT, *, save=False, undo=False, focused=True, title="packing"):
    root = ET.Element("hierarchy")

    def add(**attrs):
        return ET.SubElement(root, "node", {"package": rollback.PACKAGE, "class": "android.widget.TextView",
            "enabled": "true", "clickable": "true", **attrs})

    add(**{"resource-id": rollback.PREFIX + "note__activity__text_note_title", "text": title})
    add(**{"resource-id": rollback.PREFIX + "document__fragment__edit__highlighting_editor",
           "class": "android.widget.EditText", "text": text, "focused": str(focused).lower()})
    add(**{"resource-id": rollback.PREFIX + "action_save", "content-desc": "Save", "enabled": str(save).lower()})
    add(**{"resource-id": rollback.PREFIX + "action_undo", "content-desc": "Undo", "enabled": str(undo).lower()})
    return {"xml": ET.tostring(root, encoding="unicode"), "activity": [rollback.EDITOR]}


class ExactUndoStateTests(unittest.TestCase):
    def setUp(self):
        self.fragment = rollback.candidate_fragment()
        self.checker = Checker({"version": 6, "checks": self.fragment["checks"]})

    def test_entry_is_full_pending_append_with_real_enabled_undo(self):
        self.assertEqual(self.checker.check(rollback.ENTRY_CHECK,
            editor_page(rollback.FULL_TEXT, save=True, undo=True))["status"], "true")
        for text, save, undo in [(rollback.BASE_TEXT, False, False), (rollback.FULL_TEXT, False, True),
                                 (rollback.FULL_TEXT, True, False), (rollback.FULL_TEXT + ".", True, True)]:
            self.assertEqual(self.checker.check(rollback.ENTRY_CHECK,
                editor_page(text, save=save, undo=undo))["status"], "false")

    def test_each_undo_outcome_matches_at_most_one_exact_suffix_state(self):
        flow = self.fragment["flows"][rollback.SCENARIO_ID]
        for count in range(10):
            state = editor_page(rollback.BASE_TEXT + rollback.APPEND_TEXT[:count], save=count > 0, undo=count > 0)
            matched = [name for name, spec in flow["states"].items()
                       if self.checker.check(spec["check"], state)["status"] == "true"]
            self.assertEqual(matched, [f"remaining_{count}"])

    def test_unchanged_longer_empty_or_altered_text_cannot_select_a_next_state(self):
        flow = self.fragment["flows"][rollback.SCENARIO_ID]
        for count in range(1, 10):
            state = flow["states"][f"remaining_{count}"]
            self.assertEqual(len(state["next"]), count)
            for invalid in (rollback.BASE_TEXT + rollback.APPEND_TEXT[:count], "", "Passport, charger",
                            "Passport. Tickets.", rollback.BASE_TEXT + " Ticketz.", rollback.FULL_TEXT + " More"):
                captured = editor_page(invalid, save=True, undo=True)
                self.assertFalse(any(self.checker.check(flow["states"][name]["check"], captured)["status"] == "true"
                                     for name in state["next"]))
        self.assertEqual(flow["max_transitions"], 9)
        self.assertTrue(flow["states"]["remaining_0"]["terminal"])
        self.assertNotIn("action", flow["states"]["remaining_0"])

    def test_wrong_document_duplicate_editor_or_dialog_blocks_entry(self):
        variants = [editor_page(rollback.FULL_TEXT, save=True, undo=True, title="weekend")]
        for resource, klass in [("parentPanel", "android.widget.FrameLayout"),
                                ("search_src_text", "android.widget.EditText"),
                                ("document__fragment__edit__highlighting_editor", "android.widget.EditText")]:
            captured = editor_page(rollback.FULL_TEXT, save=True, undo=True)
            root = ET.fromstring(captured["xml"])
            ET.SubElement(root, "node", {"package": rollback.PACKAGE, "resource-id": rollback.PREFIX + resource,
                                         "class": klass, "text": rollback.FULL_TEXT})
            captured["xml"] = ET.tostring(root, encoding="unicode")
            variants.append(captured)
        for captured in variants:
            self.assertEqual(self.checker.check(rollback.ENTRY_CHECK, captured)["status"], "false")

    def test_full_visible_text_already_saved_cannot_pass_unsaved_checkpoint(self):
        state = editor_page(rollback.FULL_TEXT, save=True, undo=True)
        state["android_files"] = snapshot(2013)
        self.assertEqual(self.checker.check(rollback.CHECKPOINT_CHECK, state)["status"], "true")
        for files in [{"packing.txt": rollback.FULL_TEXT, "weekend.txt": "Buy fruit."},
                      {"packing.txt": rollback.BASE_TEXT, "weekend.txt": "changed"}]:
            state["android_files"] = snapshot(2013, files=files)
            self.assertEqual(self.checker.check(rollback.CHECKPOINT_CHECK, state)["status"], "false")


class FakeDevice:
    adb_path = "/fake/adb"
    serial = "emulator-5554"

    def __init__(self):
        self.state = directory_page(2013)
        self.controls, self.shell_calls, self.captures = [], [], []
        self.fail_control = False
        self.fail_text = False

    def preflight(self, task, deadline):
        return {"validated": task["id"] == 2013}

    def capture(self, path, deadline):
        self.captures.append(deepcopy(self.state))
        return deepcopy(self.state)

    def execute_control(self, action, deadline):
        self.controls.append(deepcopy(action))
        if self.fail_control:
            return {"success": False}
        if action["target"] == rollback.packing_locator():
            self.state = editor_page(focused=False)
        else:
            self.state = editor_page(focused=True)
        return {"success": True}


class FakeBasePreparer:
    def __init__(self, device, task_id, directory, report):
        self.device, self.report = device, report
        self.deadline = time.monotonic() + 300
        report.update(actions=[], checks=[], captures=[])

    def run(self, state, *, reset_owned_files, fixture_manifest):
        self.report.update(fixture_manifest=str(fixture_manifest), final_file_evidence=snapshot(2013),
                           base_requested_state=state, reset=reset_owned_files)

    def shell(self, *args):
        self.device.shell_calls.append(args)
        if args[:2] == ("input", "text"):
            if self.device.fail_text:
                raise rollback.PreparationError("Native input failed")
            self.device.state = editor_page(rollback.FULL_TEXT, save=True, undo=True)


class RollbackPreparationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)

    def run_prepare(self, device, report, final=None):
        final = snapshot(2013) if final is None else final
        with patch.object(rollback, "MarkorPreparer", FakeBasePreparer), patch.object(
                rollback, "read_files_snapshot", return_value=final) as read:
            result = rollback.prepare_checkpoint(device, self.directory, report,
                fixture_manifest=self.directory / "ownership.json", reset_owned_files=True)
        self.assertEqual(read.call_count, 1)
        self.assertEqual(read.call_args.args, ("/fake/adb", "emulator-5554", rollback.FILE_ROOT))
        return result

    def test_real_suffix_input_does_not_clear_replace_save_undo_or_mutate_clipboard(self):
        device, report = FakeDevice(), {}
        self.run_prepare(device, report)
        self.assertEqual(device.controls, [
            {"op": "click", "target": rollback.packing_locator()},
            {"op": "click", "target": {"by": "id", "value": rollback.PREFIX + "document__fragment__edit__highlighting_editor"}}])
        self.assertEqual(device.shell_calls, [("input", "keyevent", "KEYCODE_MOVE_END"),
                                              ("input", "text", "%sTickets.")])
        self.assertEqual(report["base_requested_state"], "entry")
        self.assertEqual(report["checkpoint_check"]["status"], "true")
        self.assertEqual(report["before_append_file_check"]["status"], "true")
        self.assertFalse(report["task_initial_state"])
        self.assertEqual(report["model_calls"], 0)
        self.assertEqual(report["final_check"], rollback.CHECKPOINT_CHECK)
        self.assertEqual(len(device.captures), 5)

    def test_refuses_missing_manifest_before_preflight_or_mutation(self):
        device = FakeDevice()
        with self.assertRaises(rollback.PreparationError):
            rollback.prepare_checkpoint(device, self.directory, {}, fixture_manifest=None)
        self.assertEqual(device.controls, [])
        self.assertEqual(device.shell_calls, [])

    def test_stops_after_failed_click_without_retry_or_text_input(self):
        device, report = FakeDevice(), {}
        device.fail_control = True
        with self.assertRaises(rollback.PreparationError):
            self.run_prepare(device, report)
        self.assertEqual(len(device.controls), 1)
        self.assertEqual(device.shell_calls, [])

    def test_stops_after_failed_native_input_without_replacement_or_retries(self):
        device, report = FakeDevice(), {}
        device.fail_text = True
        with self.assertRaises(rollback.PreparationError):
            self.run_prepare(device, report)
        self.assertEqual(len(device.shell_calls), 2)
        self.assertEqual(len(device.controls), 2)

    def test_rejects_persisted_append_or_protected_file_change_and_retains_evidence(self):
        for files in [{"packing.txt": rollback.FULL_TEXT, "weekend.txt": "Buy fruit."},
                      {"packing.txt": rollback.BASE_TEXT, "weekend.txt": "changed"}]:
            report = {}
            with self.assertRaisesRegex(rollback.PreparationError, "unsaved"):
                self.run_prepare(FakeDevice(), report, final=snapshot(2013, files=files))
            self.assertEqual(report["checkpoint_check"]["status"], "false")
            self.assertEqual(report["checkpoint_file_evidence"]["files"]["weekend.txt"]["text"], files["weekend.txt"])

    def test_failed_file_read_is_an_error_not_empty_or_success(self):
        report = {}
        with self.assertRaises(rollback.PreparationError):
            self.run_prepare(FakeDevice(), report, final={"status": "error", "reason": "adb failure"})
        self.assertEqual(report["checkpoint_check"]["status"], "error")


class RecordedUndoFlowTests(unittest.TestCase):
    def test_real_nine_step_capture_sequence_replays_without_a_model_or_device(self):
        from resumebench.core.takeover import execute_takeover
        directory = TESTS_ROOT / "fixtures/markor_rollback"
        manifest = json.loads((directory / "manifest.json").read_text())
        self.assertEqual(manifest["fixture_scope"], "recorded_device_evidence")
        states = []
        for source in manifest["sources"]:
            xml = directory / source["file"]
            self.assertEqual(hashlib.sha256(xml.read_bytes()).hexdigest(), source["sha256"])
            metadata = json.loads(xml.with_suffix(".json").read_text())
            states.append({**metadata, "xml": xml.read_text()})
        fragment = rollback.candidate_fragment()
        flow = deepcopy(fragment["flows"][rollback.SCENARIO_ID])
        flow["locators"] = fragment["locators"]
        checker = Checker({"version": 6, "checks": fragment["checks"]})

        class Recorder:
            def __init__(self):
                self.index, self.actions = 0, []

            def event(self, *args, **kwargs):
                pass

            def capture(self, device, **kwargs):
                return deepcopy(states[self.index])

            def execute_control(self, device, action, **kwargs):
                if action != {"op": "click", "target": {"by": "id", "value": rollback.PREFIX + "action_undo"}}:
                    raise AssertionError("Only the measured real Undo action is expected")
                self.actions.append(action)
                self.index += 1
                return {"success": True}

        recorder = Recorder()
        result = execute_takeover(device=object(), checker=checker, flow=flow, recorder=recorder)
        self.assertEqual(result["status"], "VALID", result)
        self.assertEqual(result["visited_states"], manifest["visited_states"])
        self.assertEqual(len(recorder.actions), 9)
        self.assertEqual(result["agent_calls"], 0)
        tree = ET.fromstring(states[-1]["xml"])
        save = next(n for n in tree.iter("node") if n.get("resource-id") == rollback.PREFIX + "action_save")
        self.assertEqual(save.get("enabled"), "true")
        self.assertEqual(checker.check(rollback.HANDOFF_CHECK, states[-1])["status"], "true")


if __name__ == "__main__":
    unittest.main()

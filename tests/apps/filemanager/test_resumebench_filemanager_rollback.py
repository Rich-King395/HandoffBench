"""Rollback guards and external checkpoint preparation; no device or API calls."""

from tests.paths import PROJECT_ROOT
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

import yaml

from resumebench.evaluation.checks import Checker
from resumebench.core.config import load_suite
from resumebench.evaluation.apps.file_evidence import CONSISTENCY, SCOPE
from scripts.filemanager import prepare_filemanager_2014_rollback as rb
from scripts.filemanager.fixtures import FIXTURES
from scripts.filemanager.prepare import MAIN, PACKAGE, PREFIX, fixture_task

ROOT = PROJECT_ROOT
ARTIFACT = ROOT / "tests/fixtures/recorded_inputs/rollback"
OLD = ROOT / "tests/fixtures/recorded_inputs/markor_files"


def fragment():
    return json.loads((ARTIFACT / "filemanager-fragment.json").read_text())


def archive_state():
    return json.loads((OLD / "calibration/files-19-handoff-archive/final/state.json").read_text())


def mutate(state, callback):
    state = deepcopy(state)
    root = ET.fromstring(state["xml"])
    callback(root)
    state["xml"] = ET.tostring(root, encoding="unicode")
    return state


def files_snapshot(*, checkpoint=True):
    files = deepcopy(FIXTURES[2014]["files"])
    if checkpoint:
        files["Archive/flight.txt"] = files.pop("Inbox/flight.txt")
    return {"status": "ok", "source": "android_files", "scope": SCOPE,
            "root": "/sdcard/ResumeBench/2014", "consistency": CONSISTENCY,
            "model_calls": 0, "directories": FIXTURES[2014]["directories"],
            "files": {name: {"text": text, "bytes": len(text.encode()),
                     "sha256": hashlib.sha256(text.encode()).hexdigest()}
                      for name, text in files.items()}}


class RollbackGuardTests(unittest.TestCase):
    def setUp(self):
        self.fragment = fragment()
        self.checker = Checker({"version": 6, "checks": self.fragment["checks"]})

    def test_real_archive_checkpoint_matches_entry(self):
        self.assertEqual(self.checker.check(rb.ENTRY_CHECK, archive_state())["status"], "true")

    def test_wrong_task_directory_or_root_alias_does_not_trigger(self):
        for old, new in [("2014", "2015"), ("Archive", "Inbox"), ("Internal", "Root")]:
            def change(tree):
                for node in tree.iter("node"):
                    if node.get("resource-id") == PREFIX + "breadcrumb_text" and node.get("text") == old:
                        node.set("text", new)
            self.assertEqual(self.checker.check(rb.ENTRY_CHECK, mutate(archive_state(), change))["status"], "false")

    def test_already_completed_archive_is_not_partial_move_entry(self):
        def add_hotel(tree):
            listing = next(n for n in tree.iter("node") if n.get("resource-id") == PREFIX + "items_list")
            row = deepcopy(next(n for n in listing.iter("node") if n.get("resource-id") == PREFIX + "item_frame"))
            for node in row.iter("node"):
                if node.get("resource-id") == PREFIX + "item_name":
                    node.set("text", "hotel.txt")
            listing.append(row)
        self.assertEqual(self.checker.check(rb.ENTRY_CHECK, mutate(archive_state(), add_hotel))["status"], "false")

    def test_checkpoint_requires_moved_flight_and_protected_original_bytes(self):
        state = {**archive_state(), "android_files": files_snapshot()}
        self.assertEqual(self.checker.check(rb.CHECKPOINT_CHECK, state)["status"], "true")
        for key in ("Inbox/hotel.txt", "Inbox/keep.txt", "Archive/archive-note.txt", "Archive/flight.txt"):
            damaged = deepcopy(state)
            damaged["android_files"]["files"][key]["text"] = "changed"
            self.assertNotEqual(self.checker.check(rb.CHECKPOINT_CHECK, damaged)["status"], "true")
        copied = deepcopy(state)
        copied["android_files"]["files"]["Inbox/flight.txt"] = copied["android_files"]["files"]["Archive/flight.txt"]
        self.assertEqual(self.checker.check(rb.CHECKPOINT_CHECK, copied)["status"], "false")
        state["android_files"] = files_snapshot(checkpoint=False)
        self.assertEqual(self.checker.check(rb.CHECKPOINT_CHECK, state)["status"], "false")

    def test_reverse_picker_requires_inbox_without_existing_flight(self):
        state = json.loads((OLD / "calibration/files-17-canonical-destination/final/state.json").read_text())
        def to_inbox(tree):
            for node in tree.iter("node"):
                if node.get("resource-id") == PREFIX + "breadcrumb_text" and node.get("text") == "Archive":
                    node.set("text", "Inbox")
            listing = next(n for n in tree.iter("node") if n.get("resource-id") == PREFIX + "filepicker_list")
            template = deepcopy(next(n for n in listing.iter("node") if n.get("resource-id") == PREFIX + "list_item_holder"))
            listing.clear()
            listing.set("resource-id", PREFIX + "filepicker_list")
            listing.set("package", PACKAGE)
            listing.set("scrollable", "false")
            for name in ["hotel.txt", "keep.txt"]:
                row = deepcopy(template)
                for node in row.iter("node"):
                    if node.get("resource-id") == PREFIX + "list_item_name": node.set("text", name)
                listing.append(row)
        good = mutate(state, to_inbox)
        key = "filemanager_2014_rollback_picker_inbox"
        self.assertEqual(self.checker.check(key, good)["status"], "true")
        self.assertEqual(self.checker.check(key, state)["status"], "false")
        def wrong_file(tree):
            for node in tree.iter("node"):
                if node.get("resource-id") == PREFIX + "list_item_name" and node.get("text") == "hotel.txt":
                    node.set("text", "flight.txt")
        self.assertEqual(self.checker.check(key, mutate(good, wrong_file))["status"], "false")

    def test_merge_keeps_old_scenario_and_original_initial_goal(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            for name in ("tasks.json", "checks.yaml", "flows.yaml", "locators.yaml", "scenarios.yaml"):
                data = yaml.safe_load((ROOT / "resumebench/configs" / name).read_text())
                for section in ("checks", "flows", "locators", "entries"):
                    if section in data and isinstance(data[section], dict):
                        data[section].update(deepcopy(self.fragment.get(section, {})))
                if name == "scenarios.yaml":
                    ids = {s["id"] for s in self.fragment["scenarios"]}
                    data["scenarios"] = [s for s in data["scenarios"] if s["id"] not in ids] + self.fragment["scenarios"]
                (path / name).write_text(json.dumps(data))
            for name in ("instances.json", "suite_bindings.json"):
                source = ROOT / "resumebench/configs" / name
                if source.is_file():
                    (path / name).write_bytes(source.read_bytes())
            old = load_suite(path / "tasks.json", mode="takeover", scenario_id=rb.FORWARD_SCENARIO)
            new = load_suite(path / "tasks.json", mode="takeover", scenario_id=rb.SCENARIO_ID)
            self.assertEqual(old["scenario"]["id"], rb.FORWARD_SCENARIO)
            self.assertEqual(new["scenario"]["task_id"], 2014)
            task = next(t for t in new["tasks"] if t["id"] == 2014)
            self.assertEqual(task["preparation"]["initial_check"], "filemanager_2014_home")
            self.assertEqual(task["rule_key"], "filemanager_2014_goal")
            self.assertEqual(new["flow"]["max_transitions"], 11)
            self.assertEqual(new["scenario"]["resume_checks"], ["filemanager_2014_goal"])
            for state in new["flow"]["states"].values():
                self.assertNotIn("source", new["checks"].config["checks"][state["check"]])


class RollbackPreparationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)
        self.device = Mock(adb_path="/fake/adb", serial="emulator-5554")
        self.device.capture.return_value = archive_state()
        self.device.execute_control.return_value = {"success": True}
        self.device.preflight.return_value = {"validated": True}
        self.suite = {"scenario": {"id": rb.FORWARD_SCENARIO}, "tasks": [fixture_task(2014)],
                      "checks": Mock(), "flow": {"timeout_seconds": 180}}

    def run_mock(self, *, evidence=None, flow_status="VALID"):
        report = {}
        with patch.object(rb, "FileManagerPreparer") as worker_class, \
             patch.object(rb, "execute_takeover", return_value={"status": flow_status}) as flow, \
             patch.object(rb, "read_files_snapshot", return_value=evidence or files_snapshot()) as read:
            worker = worker_class.return_value
            import time
            worker.deadline = time.monotonic() + 300
            rb.prepare_checkpoint(self.device, self.path, report, self.suite,
                                  fixture_manifest=self.path / "original.json", reset_owned_files=True)
        return report, worker, flow, read

    def test_manifest_baseline_then_visible_forward_move_then_private_verification(self):
        report, worker, flow, read = self.run_mock()
        worker.run.assert_called_once_with("baseline", reset_owned_files=True,
                                          fixture_manifest=self.path / "original.json")
        worker.wait_page.assert_called_once_with("entry")
        self.assertEqual(self.device.execute_control.call_args.args[0],
                         {"op": "click", "target": rb.inbox_locator()})
        self.assertEqual(flow.call_args.kwargs["device"], self.device)
        read.assert_called_once()
        self.assertEqual(read.call_args.args, ("/fake/adb", "emulator-5554", "/sdcard/ResumeBench/2014"))
        self.assertEqual(report["checkpoint_check"]["status"], "true")
        self.assertFalse(report["task_initial_state"])
        self.device._shell.assert_not_called()

    def test_missing_manifest_or_wrong_forward_scenario_blocks_before_controls(self):
        with self.assertRaises(rb.PreparationError):
            rb.prepare_checkpoint(self.device, self.path, {}, self.suite, fixture_manifest=None)
        wrong = deepcopy(self.suite)
        wrong["scenario"]["id"] = rb.SCENARIO_ID
        with self.assertRaises(rb.PreparationError):
            rb.prepare_checkpoint(self.device, self.path, {}, wrong, fixture_manifest=self.path / "manifest")
        self.device.preflight.assert_not_called()
        self.device.execute_control.assert_not_called()

    def test_failed_flow_is_not_fixed_with_shell_file_operations(self):
        with self.assertRaisesRegex(rb.PreparationError, "GUI forward move"):
            self.run_mock(flow_status="TAKEOVER_INVALID")
        self.device._shell.assert_not_called()

    def test_ui_only_forward_success_does_not_prove_checkpoint(self):
        with self.assertRaisesRegex(rb.PreparationError, "checkpoint files"):
            self.run_mock(evidence=files_snapshot(checkpoint=False))


if __name__ == "__main__":
    unittest.main()

"""A private checkpoint authorizes model-free replay only, never Agent starts."""

from tests.paths import PROJECT_ROOT
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

from resumebench.core.config import ConfigError, load_suite
from resumebench.evaluation.apps.file_evidence import CONSISTENCY, SCOPE
from resumebench.core.runner import run_task
from scripts.filemanager.fixtures import FIXTURES
from scripts.filemanager.prepare import PREFIX

ROOT = PROJECT_ROOT
OLD = ROOT / "tests/fixtures/recorded_inputs/markor_files"
NEW = ROOT / "tests/fixtures/recorded_inputs/rollback"
SCENARIO = "filemanager_2014_return_flight_to_inbox"
CHECKPOINT = "filemanager_2014_rollback_checkpoint"


def suite_documents():
    old = json.loads((OLD / "filemanager-fragment.json").read_text())
    new = json.loads((NEW / "filemanager-fragment.json").read_text())
    for key in ("checks", "flows", "locators", "entries"):
        old[key].update(new[key])
    old["scenarios"] += new["scenarios"]
    return {"tasks.json": {"version": 1, "checks_file": "checks.json", "tasks": old["tasks"]},
            "checks.json": {"version": 6, "checks": old["checks"]},
            "flows.json": {"version": 2, "locators_file": "locators.json", "flows": old["flows"]},
            "locators.json": {"version": 1, "locators": old["locators"]},
            "scenarios.yaml": {"version": 2, "flows_file": "flows.json", "entries": old["entries"],
                               "scenarios": old["scenarios"]}}


def snapshot(files=None):
    if files is None:
        files = deepcopy(FIXTURES[2014]["files"])
        files["Archive/flight.txt"] = files.pop("Inbox/flight.txt")
    return {"status": "ok", "source": "android_files", "scope": SCOPE,
            "root": "/sdcard/ResumeBench/2014", "consistency": CONSISTENCY,
            "model_calls": 0, "directories": FIXTURES[2014]["directories"],
            "files": {name: {"text": text, "bytes": len(text.encode()),
                "sha256": hashlib.sha256(text.encode()).hexdigest()} for name, text in files.items()}}


def page():
    return json.loads((OLD / "calibration/files-19-handoff-archive/final/state.json").read_text())


class CheckpointFixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.run_number = 0

    def load(self, mutate=None):
        documents = suite_documents()
        if mutate:
            mutate(documents)
        for name, data in documents.items():
            (self.directory / name).write_text(json.dumps(data))
        return load_suite(self.directory / "tasks.json", mode="takeover", scenario_id=SCENARIO)


class ReplayCheckpointConfigTests(CheckpointFixture):
    def test_valid_explicit_checkpoint_remains_scenario_only(self):
        suite = self.load()
        self.assertEqual(suite["scenario"]["replay_initial_check"], CHECKPOINT)
        task = next(t for t in suite["tasks"] if t["id"] == 2014)
        self.assertEqual(task["preparation"]["initial_check"], "filemanager_2014_home")

    def test_foreign_root_package_and_non_file_check_are_rejected(self):
        mutations = [("root", "/sdcard/ResumeBench/2015"), ("package", "net.gsantner.markor")]
        for key, value in mutations:
            def change(documents):
                documents["checks.json"]["checks"][CHECKPOINT][key] = value
            with self.subTest(key=key), self.assertRaises(ConfigError):
                self.load(change)
        def ui_only(documents):
            checks = documents["checks.json"]["checks"]
            checks[CHECKPOINT] = deepcopy(checks["filemanager_2014_rollback_entry"])
        with self.assertRaises(ConfigError):
            self.load(ui_only)

    def test_missing_wrong_or_unregistered_entry_ui_check_is_rejected(self):
        for value in (None, "filemanager_2014_entry", "unknown_ui"):
            def change(documents):
                check = documents["checks.json"]["checks"][CHECKPOINT]
                if value is None:
                    check.pop("ui_check")
                else:
                    check["ui_check"] = value
            with self.subTest(value=value), self.assertRaises(ConfigError):
                self.load(change)

    def test_checkpoint_cannot_require_previous_evidence(self):
        def change(documents):
            documents["checks.json"]["checks"][CHECKPOINT]["preserve_paths"] = ["Inbox/keep.txt"]
        with self.assertRaisesRegex(ConfigError, "earlier file snapshot"):
            self.load(change)

    def test_unknown_checkpoint_reference_is_rejected(self):
        def change(documents):
            next(s for s in documents["scenarios.yaml"]["scenarios"] if s["id"] == SCENARIO)["replay_initial_check"] = "missing"
        with self.assertRaises(ConfigError):
            self.load(change)


class ReplayCheckpointRunnerTests(CheckpointFixture):
    def run_case(self, *, evidence=None, state=None, replay=True, mode="takeover", preflight=True):
        suite = self.load()
        task = next(t for t in suite["tasks"] if t["id"] == 2014)
        device = Mock(adb_path="/fake/adb", serial="emulator-5554")
        device.event_callback = None
        device.preflight.return_value = {"serial": "emulator-5554"}
        device.capture.return_value = state or page()
        agent = Mock(spec=["decide"])
        agent.decide.side_effect = AssertionError("Checkpoint tests must not call a model")
        self.run_number += 1
        kwargs = {"task": task, "mode": mode, "device": device, "agent": agent,
                  "checker": suite["checks"], "run_dir": self.directory / f"run-{self.run_number}",
                  "preflight": preflight, "settle_seconds": 0, "takeover_only": replay}
        if mode == "takeover":
            kwargs.update(scenario=suite["scenario"], flow=suite["flow"])
        with patch("resumebench.evaluation.apps.file_evidence.read_files_snapshot", return_value=evidence or snapshot()) as read, \
             patch("resumebench.core.runner.execute_takeover", return_value={"status": "VALID", "actions": []}) as takeover:
            result = run_task(**kwargs)
        agent.decide.assert_not_called()
        return result, read, takeover, device

    def test_replay_accepts_exact_checkpoint_without_creating_task_score(self):
        result, read, takeover, _ = self.run_case()
        self.assertEqual(result["termination_reason"], "takeover_replay_only")
        self.assertEqual(result["takeover_status"], "VALID")
        self.assertEqual(result["preflight"]["initial_check_name"], CHECKPOINT)
        self.assertEqual(result["preflight"]["scope"], "takeover_replay_checkpoint")
        self.assertTrue(result["preflight"]["passed"])
        self.assertIsNone(result["preflight"]["initial_entry_check"])
        self.assertIsNone(result["task_success"])
        self.assertIsNone(result["recovery_success"])
        self.assertEqual(sum(result["counts"]["decisions"].values()), 0)
        self.assertEqual(read.call_count, 1)
        takeover.assert_called_once()

    def test_normal_agent_modes_cannot_use_checkpoint_to_bypass_baseline_files(self):
        for mode in ("no_takeover", "takeover"):
            with self.subTest(mode=mode):
                result, _, takeover, _ = self.run_case(replay=False, mode=mode)
                self.assertEqual(result["termination_reason"], "preflight_error")
                self.assertFalse(result["preflight"]["passed"])
                self.assertEqual(result["preflight"]["initial_check_name"], "filemanager_2014_home")
                self.assertEqual(result["preflight"]["scope"], "task_initial_state")
                self.assertEqual(result["preflight"]["initial_check"]["provider_status"], "false")
                takeover.assert_not_called()

    def test_matching_entry_ui_cannot_bypass_wrong_protected_file_or_copy(self):
        checkpoint = {path: item["text"] for path, item in snapshot()["files"].items()}
        for mutation in ({**checkpoint, "Inbox/keep.txt": "changed"},
                         {**checkpoint, "Archive/archive-note.txt": "changed"},
                         {**checkpoint, "Inbox/flight.txt": checkpoint["Archive/flight.txt"]},
                         FIXTURES[2014]["files"]):
            result, _, takeover, _ = self.run_case(evidence=snapshot(mutation))
            self.assertEqual(result["termination_reason"], "preflight_error")
            self.assertEqual(result["preflight"]["initial_check"]["provider_status"], "false")
            self.assertIsNone(result["preflight"]["initial_entry_check"])
            takeover.assert_not_called()

    def test_provider_error_cannot_fall_back_to_entry_ui(self):
        result, _, takeover, _ = self.run_case(evidence={"status": "error", "reason": "unavailable"})
        self.assertEqual(result["termination_reason"], "preflight_error")
        self.assertEqual(result["evaluation_status"], "error")
        self.assertIsNone(result["preflight"]["initial_entry_check"])
        takeover.assert_not_called()

    def test_exact_checkpoint_files_cannot_bypass_wrong_visible_directory(self):
        state = page()
        tree = ET.fromstring(state["xml"])
        for node in tree.iter("node"):
            if node.get("resource-id") == PREFIX + "breadcrumb_text" and node.get("text") == "Archive":
                node.set("text", "Inbox")
        state["xml"] = ET.tostring(tree, encoding="unicode")
        result, _, takeover, _ = self.run_case(state=state)
        self.assertEqual(result["termination_reason"], "preflight_error")
        self.assertEqual(result["preflight"]["initial_check"]["provider_status"], "true")
        self.assertIsNone(result["preflight"]["initial_entry_check"])
        takeover.assert_not_called()

    def test_declared_checkpoint_replay_cannot_disable_preflight(self):
        with self.assertRaisesRegex(ValueError, "requires preflight"):
            self.run_case(preflight=False)

    def test_direct_run_task_rejects_ui_only_checkpoint_before_device_or_model(self):
        self.assert_direct_declaration_rejected(
            lambda scenario, checker: scenario.update(replay_initial_check=scenario["entry_check"]))

    def test_direct_run_task_rejects_foreign_root_package_and_missing_ui(self):
        for key, value in (("root", "/sdcard/ResumeBench/2015"),
                           ("package", "net.gsantner.markor"), ("ui_check", None)):
            def mutation(scenario, checker):
                rule = checker.config["checks"][CHECKPOINT]
                if value is None:
                    rule.pop(key)
                else:
                    rule[key] = value
            with self.subTest(key=key):
                self.assert_direct_declaration_rejected(mutation)

    def test_direct_run_task_rejects_missing_checker_configuration(self):
        self.assert_direct_declaration_rejected(
            lambda scenario, checker: setattr(checker, "config", None))

    def test_direct_run_task_rejects_private_read_disabled(self):
        self.assert_direct_declaration_rejected(
            lambda scenario, checker: setattr(checker, "required_evidence", lambda names: []))

    def test_direct_run_task_rejects_empty_declaration_even_without_preflight(self):
        for value in (None, "", False, []):
            with self.subTest(value=value):
                self.assert_direct_declaration_rejected(
                    lambda scenario, checker: scenario.update(replay_initial_check=value),
                    preflight=False)

    def assert_direct_declaration_rejected(self, mutate, *, preflight=True):
        suite = self.load()
        task = next(t for t in suite["tasks"] if t["id"] == 2014)
        scenario, checker = suite["scenario"], suite["checks"]
        mutate(scenario, checker)
        device, agent = Mock(), Mock()
        directory = self.directory / "untrusted-direct-call"
        with patch("resumebench.evaluation.apps.file_evidence.read_files_snapshot") as read, \
             patch("resumebench.core.runner.execute_takeover") as takeover, \
             self.assertRaises(ValueError):
            run_task(task=task, mode="takeover", device=device, agent=agent, checker=checker,
                     run_dir=directory, scenario=scenario, flow=suite["flow"],
                     preflight=preflight, takeover_only=True)
        self.assertEqual(device.mock_calls, [])
        self.assertEqual(agent.mock_calls, [])
        self.assertFalse(directory.exists())
        read.assert_not_called()
        takeover.assert_not_called()


if __name__ == "__main__":
    unittest.main()

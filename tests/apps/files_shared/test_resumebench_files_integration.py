"""File contracts, private evidence scheduling, and takeover isolation."""

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from resumebench.evaluation.checks import Checker, CheckConfigError
from resumebench.core.config import ConfigError, _scenarios, _tasks, _ui_check_reference
from resumebench.evaluation.apps.file_evidence import CONSISTENCY, SCOPE
from resumebench.core.runner import RunRecorder, run_task
from tests.core.test_resumebench_runner import FakeAgent, FakeDevice


PACKAGE = "net.gsantner.markor"
TASK_ROOT = "/sdcard/ResumeBench/2012"
INITIAL_FILES = {"keep.txt": "PRIVATE_UNRELATED_CONTENT"}
FINAL_FILES = {**INITIAL_FILES, "note.txt": "PRIVATE_FINAL_CONTENT"}


def snapshot(files, *, root=TASK_ROOT):
    return {"status": "ok", "source": "android_files", "scope": SCOPE,
            "root": root, "consistency": CONSISTENCY, "model_calls": 0,
            "directories": ["."],
            "files": {path: {"text": value, "bytes": len(value.encode()),
                             "sha256": hashlib.sha256(value.encode()).hexdigest()}
                      for path, value in files.items()}}


def files_rule(files, **options):
    return {"source": "android_files", "package": PACKAGE, "root": TASK_ROOT,
            "expectation": "file_set", "directories": ["."],
            "files": {path: {"text": value} for path, value in files.items()}, **options}


def checks_config():
    rules = {name: {"package": PACKAGE, "activity": PACKAGE + "/.Main",
                    "conditions": [{"name": "page", "equals": {"text": marker}}]}
             for name, marker in (("home_ui", "start"), ("entry", "entry"), ("handoff", "handoff"))}
    rules["home"] = files_rule(INITIAL_FILES, ui_check="home_ui")
    rules["goal"] = files_rule(FINAL_FILES, preserve_paths=["keep.txt"])
    rules["recovery"] = files_rule(FINAL_FILES, preserve_paths=["keep.txt"])
    return {"version": 6, "checks": rules}


def task_config():
    return {"id": 2012, "app": PACKAGE, "description": "Create the requested note.",
            "visible_contract": "Preserve unrelated files.", "rule_key": "goal",
            "environment": {"width": 1080, "height": 2400},
            "preparation": {"initial_check": "home", "instructions": "Open the notebook."}}


class FilesDevice(FakeDevice):
    adb_path = "fake-adb"
    serial = "fake-files-device"

    def capture(self, directory, deadline=None):
        state = super().capture(directory, deadline)
        state["activity"] = [PACKAGE + "/.Main"]
        state["xml"] = state["xml"].replace("<node ", '<node package="' + PACKAGE + '" ')
        return state


class SpyChecker(Checker):
    def __init__(self):
        super().__init__(checks_config())
        self.states = []

    def check(self, name, state):
        self.states.append((name, deepcopy(state)))
        return super().check(name, state)


class FileContractIntegrationTests(unittest.TestCase):
    def test_version_six_gate_and_legacy_ui_versions(self):
        for version in range(1, 6):
            config = checks_config()
            config["version"] = version
            with self.subTest(version=version), self.assertRaises(CheckConfigError):
                Checker(config)
            Checker({"version": version, "checks": {"ui": config["checks"]["home_ui"]}})
        checker = Checker(checks_config())
        self.assertEqual(checker.required_evidence(["home", "goal", "recovery"]), {"android_files"})
        self.assertEqual(checker.required_evidence(["entry", "handoff"]), set())
        with self.assertRaises(ConfigError):
            _ui_check_reference("home", checker, "entry")

    def test_file_rule_ui_reference_must_be_ui_and_same_package(self):
        for reference in ("goal", "missing"):
            config = checks_config()
            config["checks"]["home"]["ui_check"] = reference
            with self.subTest(reference=reference), self.assertRaises(CheckConfigError):
                Checker(config)
        config = checks_config()
        config["checks"]["home_ui"].update(package="other.app", activity="other.app/.Main")
        with self.assertRaises(CheckConfigError):
            Checker(config)

    def test_initial_and_goal_bind_to_task_root(self):
        task = task_config()
        self.assertIn(2012, _tasks({"tasks": [task]}, Checker(checks_config())))
        for change in ("goal_root", "initial_root", "both_roots", "initial_ui", "goal_ui", "initial_preserve"):
            config = checks_config()
            rules = config["checks"]
            if change in {"goal_root", "both_roots"}:
                rules["goal"]["root"] = "/sdcard/ResumeBench/2013"
            if change in {"initial_root", "both_roots"}:
                rules["home"]["root"] = "/sdcard/ResumeBench/2013"
            if change == "initial_ui":
                rules["home"] = deepcopy(rules["home_ui"])
            if change == "goal_ui":
                rules["goal"] = deepcopy(rules["home_ui"])
            if change == "initial_preserve":
                rules["home"]["preserve_paths"] = ["keep.txt"]
            with self.subTest(change=change), self.assertRaises(ConfigError):
                _tasks({"tasks": [task]}, Checker(config))

    def test_preservation_must_be_bound_to_initial_files(self):
        config = checks_config()
        config["checks"]["goal"]["preserve_paths"] = ["note.txt"]
        with self.assertRaises(ConfigError):
            _tasks({"tasks": [task_config()]}, Checker(config))

    def test_resume_file_checks_cannot_read_other_root_or_package(self):
        scenario_config = {"entries": {"note": {"task_id": 2012, "check": "entry"}},
                           "scenarios": [{"id": "s", "entry_id": "note", "flow_id": "f",
                                          "prefix_max_decisions": 20, "resume_max_decisions": 20,
                                          "resume_checks": ["recovery"]}]}
        for change in (None, "root", "package", "preserve_paths"):
            config = checks_config()
            if change:
                value = {"root": "/sdcard/ResumeBench/2013", "package": "other.app",
                         "preserve_paths": ["note.txt"]}[change]
                config["checks"]["recovery"][change] = value
            checker = Checker(config)
            tasks = _tasks({"tasks": [task_config()]}, checker)
            args = (scenario_config, tasks, checker, {"f": {
                "before_check": "entry", "after_check": "handoff",
                "states": {"entry": {"check": "entry"}, "end": {"check": "handoff"}},
            }})
            if change:
                with self.subTest(change=change), self.assertRaises(ConfigError):
                    _scenarios(*args)
            else:
                self.assertIn("s", _scenarios(*args))


class FileEvidenceRunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.sequence = 0
        self.scenario = {"id": "private_scenario", "task_id": 2012, "entry_check": "entry",
                         "flow_id": "private_flow", "prefix_max_decisions": 3,
                         "resume_max_decisions": 3, "resume_checks": ["recovery"]}
        self.flow = {"timeout_seconds": 30, "before_check": "entry", "after_check": "handoff",
                     "initial_state": "entry", "max_transitions": 1,
                     "locators": {"note": {"by": "id", "value": "editor"}},
                     "states": {"entry": {"check": "entry", "action": {"op": "replace_text",
                                          "target": "note", "text": "PRIVATE_TAKEOVER_CONTENT"}, "next": "end"},
                                "end": {"check": "handoff", "terminal": True}}}

    def run_case(self, device, agent, **options):
        self.sequence += 1
        kwargs = {"task": task_config(), "device": device, "agent": agent,
                  "mode": "no_takeover", "checker": Checker(checks_config()),
                  "run_dir": Path(self.temp.name) / str(self.sequence),
                  "preflight": True, "settle_seconds": 0}
        kwargs.update(options)
        return run_task(**kwargs)

    def test_only_preflight_and_terminal_read_and_no_agent_or_takeover_leak(self):
        device = FilesDevice(transitions=["entry", "handoff"])
        agent = FakeAgent([{"action": "tap", "coords": [1, 2]}, {"action": "done"}])
        checker = SpyChecker()
        read_states = []

        def read(adb, serial, root, *, deadline):
            self.assertEqual((adb, serial, root), (device.adb_path, device.serial, TASK_ROOT))
            self.assertIsInstance(deadline, float)
            read_states.append(device.state)
            return snapshot(INITIAL_FILES if device.state == "start" else FINAL_FILES)

        with patch("resumebench.evaluation.apps.file_evidence.read_files_snapshot", side_effect=read) as reader:
            result = self.run_case(device, agent, checker=checker, mode="takeover",
                                   scenario=self.scenario, flow=self.flow)
        self.assertEqual(reader.call_count, 2)
        self.assertEqual(read_states, ["start", "handoff"])
        self.assertTrue(result["recovery_success"], result)
        self.assertEqual(result["counts"]["takeover_actions"], 1)
        for request in agent.requests:
            for forbidden in ("android_files", "initial_android_files", "PRIVATE_", "sha256", TASK_ROOT):
                self.assertNotIn(forbidden, json.dumps(request))
            self.assertIn("/observations/", request["observation"]["screenshot"])
        for name, state in checker.states:
            if name in {"entry", "handoff"}:
                self.assertNotIn("android_files", state)
                self.assertNotIn("initial_android_files", state)
            if name in {"goal", "recovery"}:
                self.assertEqual(state["android_files"], snapshot(FINAL_FILES))
                self.assertEqual(state["initial_android_files"], snapshot(INITIAL_FILES))
        directory = Path(result["run_dir"])
        self.assertEqual(len(list(directory.glob("private/*/android_files.json"))), 2)
        self.assertFalse(list(directory.glob("observations/*/android_files.json")))
        events = [json.loads(line) for line in (directory / "events.jsonl").read_text().splitlines()]
        reads = [event for event in events if event["event"] == "verification_evidence"]
        self.assertEqual([(e["actor"], e["phase"]) for e in reads],
                         [("evaluator", "preflight"), ("evaluator", "resume")])
        self.assertNotIn("PRIVATE_", (directory / "agent_trace.jsonl").read_text())

    def test_entry_can_replace_ui_guard_only(self):
        for evidence, expected in ((snapshot(INITIAL_FILES), True), (snapshot(FINAL_FILES), False),
                                   ({"status": "error"}, False)):
            with self.subTest(evidence=evidence), patch(
                    "resumebench.evaluation.apps.file_evidence.read_files_snapshot", return_value=evidence):
                result = self.run_case(FilesDevice(state="entry"), None, mode="takeover",
                                       scenario=self.scenario, flow=self.flow, preflight_only=True)
            self.assertEqual(result["preflight"]["passed"], expected)
            self.assertEqual(result["termination_reason"], "preflight_only" if expected else "preflight_error")

    def test_failed_initial_read_prevents_agent_calls(self):
        agent = FakeAgent([])
        with patch("resumebench.evaluation.apps.file_evidence.read_files_snapshot", side_effect=RuntimeError("PRIVATE diagnostic")):
            result = self.run_case(FilesDevice(), agent)
        self.assertEqual(result["termination_reason"], "preflight_error")
        self.assertEqual(agent.requests, [])
        self.assertEqual(result["preflight"]["initial_check"]["provider_status"], "error")

    def test_terminal_read_failure_remains_unknown_and_is_saved_privately(self):
        with patch("resumebench.evaluation.apps.file_evidence.read_files_snapshot",
                   side_effect=[snapshot(INITIAL_FILES), RuntimeError("PRIVATE diagnostic")]):
            result = self.run_case(FilesDevice(), FakeAgent([{"action": "done"}]))
        self.assertEqual(result["evaluation_status"], "error")
        self.assertIsNone(result["task_success"])
        saved = sorted(Path(result["run_dir"]).glob("private/*/android_files.json"))
        self.assertEqual(json.loads(saved[-1].read_text())["status"], "error")
        self.assertNotIn("PRIVATE diagnostic", saved[-1].read_text())

    def test_missing_initial_evidence_cannot_claim_preservation(self):
        with patch("resumebench.evaluation.apps.file_evidence.read_files_snapshot", return_value=snapshot(FINAL_FILES)):
            result = self.run_case(FilesDevice(), FakeAgent([{"action": "done"}]), preflight=False)
        self.assertEqual(result["evaluation_status"], "error")
        self.assertIsNone(result["task_success"])

    def test_multiple_terminal_roots_are_rejected_before_reading(self):
        config = checks_config()
        config["checks"]["recovery"]["root"] = "/sdcard/ResumeBench/2013"
        recorder = RunRecorder(Path(self.temp.name) / "inconsistent")
        with patch("resumebench.evaluation.apps.file_evidence.read_files_snapshot") as reader:
            state = recorder.verification_evidence(FilesDevice(), Checker(config), ["goal", "recovery"],
                                                   {}, phase="resume")
        reader.assert_not_called()
        self.assertEqual(state["android_files"]["status"], "error")


if __name__ == "__main__":
    unittest.main()

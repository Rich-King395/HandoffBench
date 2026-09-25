"""Private Tasks/Gallery orchestration with mock source adapters, no I/O.

The App modules separately test their real SQL/image contracts. These adapters
deliberately use a tiny synthetic rule to isolate routing, task binding,
preflight/terminal scheduling and the Agent information boundary.
"""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
from types import ModuleType
import unittest
from unittest.mock import Mock, patch

from resumebench.evaluation.checks import Checker, CheckConfigError
from resumebench.core.config import ConfigError, _scenarios, _tasks, _ui_check_reference
from resumebench.core.runner import RunRecorder, run_task
from tests.core.test_resumebench_runner import FakeAgent, FakeDevice


SOURCES = {
    "android_tasks": {"module": "resumebench.evaluation.apps.tasks_evidence", "key": "tasks_snapshot",
        "reader": "read_tasks_snapshot", "validator": "validate_tasks_rule", "evaluator": "check_tasks",
        "task_id": 2016, "package": "org.tasks", "field": "task_id", "scope": 2016, "wrong_scope": 2017},
    "fossify_gallery": {"module": "resumebench.evaluation.apps.gallery_evidence", "key": "gallery",
        "reader": "read_gallery_snapshot", "validator": "validate_gallery_rule", "evaluator": "evaluate_gallery",
        "task_id": 2018, "package": "org.fossify.gallery", "field": "root",
        "scope": "/sdcard/ResumeBench/2018", "wrong_scope": "/sdcard/ResumeBench/2019"},
}


def adapter(source):
    spec = SOURCES[source]
    module = ModuleType(spec["module"])

    def validate(rule, *args):
        required = {"source", "package", spec["field"], "expected"}
        if required - rule.keys() or rule.keys() - required - {"ui_check", "media", "preserve_media", "kind"}:
            raise ValueError("Synthetic adapter rule has unknown or missing fields")
        if rule["source"] != source or rule["expected"] not in {"initial", "goal"}:
            raise ValueError("Synthetic adapter rule is invalid")

    def evaluate(rule, state):
        current = state.get(spec["key"])
        if not isinstance(current, dict) or current.get("status") != "ok":
            raise ValueError("missing_or_invalid_PRIVATE_snapshot")
        if rule["expected"] == "goal":
            initial = state.get("initial_" + spec["key"])
            if not isinstance(initial, dict) or initial.get("value") != "initial":
                raise ValueError("missing_or_invalid_PRIVATE_initial_binding")
        return {"source": source, "status": "true" if current["value"] == rule["expected"] else "false"}

    setattr(module, spec["validator"], Mock(side_effect=validate))
    setattr(module, spec["evaluator"], Mock(side_effect=evaluate))
    setattr(module, spec["reader"], Mock(return_value=snapshot("initial")))
    return module


def snapshot(value):
    return {"status": "ok", "value": value, "private_note": "PRIVATE_DATABASE_OR_PIXEL_METADATA", "model_calls": 0}


def configuration(source):
    spec = SOURCES[source]
    rules = {name: {"package": spec["package"], "activity": spec["package"] + "/.Main",
        "conditions": [{"name": "page", "equals": {"text": marker}}]}
        for name, marker in (("home_ui", "start"), ("entry", "entry"), ("handoff", "handoff"))}
    for name, expected in (("home", "initial"), ("goal", "goal"), ("recovery", "goal")):
        rules[name] = {"source": source, "package": spec["package"], spec["field"]: spec["scope"], "expected": expected}
        if source == "android_tasks":
            rules[name]["kind"] = expected
    rules["home"]["ui_check"] = "home_ui"
    return {"version": 7, "checks": rules}


def task(source):
    spec = SOURCES[source]
    return {"id": spec["task_id"], "app": spec["package"], "description": "Perform the requested task.",
        "visible_contract": "Preserve other fixture objects.", "rule_key": "goal",
        "environment": {"width": 1080, "height": 2400},
        "preparation": {"initial_check": "home", "instructions": "Prepare the fixture."}}


def scenario(source):
    return {"id": "PRIVATE_SCENARIO", "task_id": SOURCES[source]["task_id"], "entry_check": "entry",
        "flow_id": "PRIVATE_FLOW", "prefix_max_decisions": 20, "resume_max_decisions": 20,
        "resume_checks": ["recovery"]}


def flow():
    return {"timeout_seconds": 10, "before_check": "entry", "after_check": "handoff",
        "initial_state": "start", "max_transitions": 1, "locators": {"button": {"by": "id", "value": "control"}},
        "states": {"start": {"check": "entry", "action": {"op": "click", "target": "button"}, "next": "end"},
                   "end": {"check": "handoff", "terminal": True}}}


class AppDevice(FakeDevice):
    adb_path = "fake-adb"
    serial = "fake-device"

    def __init__(self, source, **kwargs):
        super().__init__(**kwargs)
        self.package = SOURCES[source]["package"]

    def capture(self, directory, deadline=None):
        state = super().capture(directory, deadline)
        state["activity"] = [self.package + "/.Main"]
        state["xml"] = state["xml"].replace("<node ", f'<node package="{self.package}" ')
        return state


class PrivateAppIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.sequence = 0
        self.modules = {spec["module"]: adapter(source) for source, spec in SOURCES.items()}
        self.patcher = patch.dict(sys.modules, self.modules)
        self.patcher.start()
        self.addCleanup(self.patcher.stop)

    def run_case(self, source, device, agent=None, **changes):
        self.sequence += 1
        options = {"task": task(source), "mode": "no_takeover", "device": device, "agent": agent,
            "checker": Checker(configuration(source)), "preflight": True, "settle_seconds": 0,
            "run_dir": Path(self.temp.name) / str(self.sequence)}
        options.update(changes)
        return run_task(**options)

    def reader(self, source):
        spec = SOURCES[source]
        return getattr(self.modules[spec["module"]], spec["reader"])

    def test_fixture_audit_without_active_task_metadata_can_bind_initial_tasks(self):
        device = AppDevice("android_tasks")
        recorder = RunRecorder(Path(self.temp.name) / "standalone_audit")
        state = recorder.capture(device, actor="evaluator", phase="preflight")
        evidence = recorder.verification_evidence(device, Checker(configuration("android_tasks")),
                                                   ["home"], state, phase="preflight")
        self.assertEqual(evidence["tasks_snapshot"]["value"], "initial")
        self.assertEqual(recorder.initial_evidence["tasks_snapshot"], evidence["tasks_snapshot"])

    def test_version_gate_and_same_package_ui_reference(self):
        for source, spec in SOURCES.items():
            for version in range(1, 7):
                config = configuration(source)
                config["version"] = version
                with self.subTest(source=source, version=version), self.assertRaises(CheckConfigError):
                    Checker(config)
            checker = Checker(configuration(source))
            self.assertEqual(checker.required_evidence(["home", "goal", "recovery"]), {source})
            self.assertEqual(checker.required_evidence(["entry", "handoff"]), set())
            with self.assertRaises(ConfigError):
                _ui_check_reference("home", checker, "entry")
            for bad_reference in ("missing", "goal"):
                config = configuration(source)
                config["checks"]["home"]["ui_check"] = bad_reference
                with self.assertRaises(CheckConfigError):
                    Checker(config)
            config = configuration(source)
            config["checks"]["home_ui"].update(package="other.app", activity="other.app/.Main")
            with self.assertRaises(CheckConfigError):
                Checker(config)

    def test_initial_goal_and_recovery_cannot_escape_task_scope(self):
        for source, spec in SOURCES.items():
            self.assertIn(spec["task_id"], _tasks({"tasks": [task(source)]}, Checker(configuration(source))))
            for names in (("home",), ("goal",), ("home", "goal")):
                config = configuration(source)
                for name in names:
                    config["checks"][name][spec["field"]] = spec["wrong_scope"]
                with self.subTest(source=source, names=names), self.assertRaises(ConfigError):
                    _tasks({"tasks": [task(source)]}, Checker(config))
            for replaced in ("home", "goal"):
                config = configuration(source)
                config["checks"][replaced] = config["checks"]["home_ui"]
                with self.assertRaises(ConfigError):
                    _tasks({"tasks": [task(source)]}, Checker(config))
            for field, value in ((spec["field"], spec["wrong_scope"]), ("package", "other.app")):
                config = configuration(source)
                config["checks"]["recovery"][field] = value
                checker = Checker(config)
                tasks = _tasks({"tasks": [task(source)]}, checker)
                declared = scenario(source)
                declared.pop("task_id")
                declared.pop("entry_check")
                declared["entry_id"] = "entry"
                scenarios = {"entries": {"entry": {"task_id": spec["task_id"], "check": "entry"}},
                             "scenarios": [declared]}
                with self.assertRaises(ConfigError):
                    _scenarios(scenarios, tasks, checker, {"PRIVATE_FLOW": flow()})

    def test_unusable_evidence_is_error_and_readable_mismatch_is_false(self):
        for source, spec in SOURCES.items():
            checker = Checker(configuration(source))
            for bad in (None, {"status": "error"}):
                verdict = checker.check("goal", {spec["key"]: bad})
                self.assertEqual(verdict["status"], "error")
                self.assertEqual(verdict["provider_status"], "error")
            state = {spec["key"]: snapshot("initial"), "initial_" + spec["key"]: snapshot("initial")}
            self.assertEqual(checker.check("goal", state)["status"], "false")

    def test_gallery_protection_requires_both_initial_and_current_media(self):
        source = "fossify_gallery"
        config = configuration(source)
        config["checks"]["home"]["media"] = {"keep.png": {}}
        config["checks"]["goal"].update(media={"keep.png": {}}, preserve_media=["keep.png"])
        self.assertIn(2018, _tasks({"tasks": [task(source)]}, Checker(config)))
        for change in ("missing_initial", "missing_current", "initial_preserve"):
            modified = deepcopy(config)
            if change == "missing_initial":
                modified["checks"]["home"]["media"] = {}
            elif change == "missing_current":
                modified["checks"]["goal"]["media"] = {}
            else:
                modified["checks"]["home"]["preserve_media"] = ["keep.png"]
            with self.subTest(change=change), self.assertRaises(ConfigError):
                _tasks({"tasks": [task(source)]}, Checker(modified))

    def test_tasks_cannot_use_an_initial_predicate_as_goal_or_recovery(self):
        source = "android_tasks"
        for check, kind in (("home", "goal"), ("goal", "initial")):
            config = configuration(source)
            config["checks"][check]["kind"] = kind
            with self.subTest(check=check), self.assertRaises(ConfigError):
                _tasks({"tasks": [task(source)]}, Checker(config))
        config = configuration(source)
        config["checks"]["recovery"]["kind"] = "initial"
        checker = Checker(config)
        tasks = _tasks({"tasks": [task(source)]}, checker)
        declared = scenario(source)
        declared.pop("task_id")
        declared.pop("entry_check")
        declared["entry_id"] = "entry"
        scenarios = {"entries": {"entry": {"task_id": 2016, "check": "entry"}}, "scenarios": [declared]}
        with self.assertRaises(ConfigError):
            _scenarios(scenarios, tasks, checker, {"PRIVATE_FLOW": flow()})

    def test_only_initial_and_terminal_reads_with_no_agent_or_flow_leak(self):
        for source, spec in SOURCES.items():
            device = AppDevice(source, transitions=["entry", "handoff"])
            agent = FakeAgent([{"action": "tap", "coords": [10, 20]}, {"action": "done"}])
            states = []
            shared_snapshot = snapshot("initial")

            def read(*args, deadline):
                self.assertEqual(args, (device.adb_path, device.serial, spec["scope"]) if source == "fossify_gallery"
                                 else (device.adb_path, device.serial))
                self.assertIsInstance(deadline, float)
                states.append(device.state)
                shared_snapshot["value"] = "initial" if device.state == "start" else "goal"
                return shared_snapshot

            reader = self.reader(source)
            reader.side_effect = read
            checker = Checker(configuration(source))
            original = checker.check
            seen = []

            def checked(name, state):
                seen.append((name, deepcopy(state)))
                return original(name, state)

            checker.check = checked
            result = self.run_case(source, device, agent, checker=checker, mode="takeover",
                                   scenario=scenario(source), flow=flow())
            self.assertTrue(result["task_success"], result)
            self.assertTrue(result["recovery_success"], result)
            self.assertEqual(reader.call_count, 2)
            self.assertEqual(states, ["start", "handoff"])
            self.assertEqual(len(agent.requests[1]["history"]), 1)
            self.assertEqual(agent.requests[1]["history"][0]["action"], "tap")
            for request in agent.requests:
                for hidden in ("PRIVATE_", "tasks_snapshot", "initial_tasks_snapshot", '"gallery"', '"initial_gallery"'):
                    self.assertNotIn(hidden, json.dumps(request))
                self.assertIn("/observations/", request["observation"]["screenshot"])
            for name, state in seen:
                if name in {"entry", "handoff"}:
                    self.assertNotIn(spec["key"], state)
                if name in {"goal", "recovery"}:
                    self.assertEqual(state["initial_" + spec["key"]]["value"], "initial")
            run = Path(result["run_dir"])
            self.assertEqual(len(list(run.glob(f"private/*/{spec['key']}.json"))), 2)
            self.assertFalse(list(run.glob(f"observations/*/{spec['key']}.json")))
            self.assertNotIn("PRIVATE_", (run / "agent_trace.jsonl").read_text())

    def test_entry_ui_fallback_never_bypasses_private_initial_state(self):
        for source in SOURCES:
            for evidence, passed in ((snapshot("initial"), True), (snapshot("goal"), False),
                                     ({"status": "error"}, False)):
                reader = self.reader(source)
                reader.side_effect = None
                reader.return_value = evidence
                result = self.run_case(source, AppDevice(source, state="entry"), mode="takeover",
                    scenario=scenario(source), flow=flow(), preflight_only=True)
                self.assertEqual(result["preflight"]["passed"], passed)

    def test_reader_failure_stops_before_agent_and_terminal_failure_is_unknown(self):
        for source in SOURCES:
            reader = self.reader(source)
            reader.side_effect = RuntimeError("PRIVATE_READ_FAILURE")
            agent = FakeAgent([])
            result = self.run_case(source, AppDevice(source), agent)
            self.assertEqual(result["termination_reason"], "preflight_error")
            self.assertFalse(agent.requests)
            reader.side_effect = [snapshot("initial"), RuntimeError("PRIVATE_READ_FAILURE")]
            result = self.run_case(source, AppDevice(source), FakeAgent([{"action": "done"}]))
            self.assertEqual(result["evaluation_status"], "error")
            self.assertIsNone(result["task_success"])

    def test_recorder_refuses_multiple_task_scopes_before_reader_call(self):
        for source, spec in SOURCES.items():
            config = configuration(source)
            config["checks"]["recovery"][spec["field"]] = spec["wrong_scope"]
            recorder = RunRecorder(Path(self.temp.name) / source)
            device = AppDevice(source)
            state = recorder.capture(device, actor="evaluator", phase="task")
            reader = self.reader(source)
            reader.reset_mock()
            state = recorder.verification_evidence(device, Checker(config), ["goal", "recovery"], state, phase="task")
            reader.assert_not_called()
            self.assertEqual(state[spec["key"]]["status"], "error")


if __name__ == "__main__":
    unittest.main()

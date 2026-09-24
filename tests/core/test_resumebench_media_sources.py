"""VLC/Wikipedia routing and replay boundaries, without App SQL or device I/O.

Synthetic adapters intentionally leave task/package binding to the framework.
Real App modules separately validate their calibrated schemas and predicates.
"""
from contextlib import ExitStack, redirect_stdout
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
from types import ModuleType
import unittest
from unittest.mock import Mock, patch

from resumebench import cli
from resumebench.core.config import ConfigError, _scenarios, _tasks, _ui_check_reference
from resumebench.core.replay_checkpoint import validate_replay_checkpoint
from resumebench.core.runner import RunRecorder, run_task
from resumebench.evaluation.checks import CheckConfigError, Checker
from scripts import run_resumebench_reference as reference_cli
from tests.core.test_resumebench_runner import FakeAgent, FakeDevice


APPS = {
    "vlc": {"source": "android_vlc", "package": "org.videolan.vlc", "tasks": (2024, 2025)},
    "wikipedia": {"source": "android_wikipedia", "package": "org.wikipedia", "tasks": (2026, 2027)},
}


def snapshot(value):
    return {"status": "ok", "value": value, "private_note": "PRIVATE_MEDIA_INVENTORY"}


def adapter(app):
    module = ModuleType(f"resumebench.evaluation.apps.{app}_evidence")

    def validate(rule):
        required = {"source", "package", "task_id", "kind"}
        if (not required <= rule.keys() or rule.keys() - required - {"ui_check"}
                or rule["source"] != APPS[app]["source"]
                or type(rule["task_id"]) is not int or rule["task_id"] <= 0
                or rule["kind"] not in {"initial", "goal", "checkpoint"}):
            raise ValueError("invalid synthetic media rule")

    def evaluate(rule, state):
        key = app + "_snapshot"
        current = state.get(key)
        if not isinstance(current, dict) or current.get("status") != "ok":
            raise ValueError("missing_or_invalid_media_evidence")
        if rule["kind"] == "goal":
            initial = state.get("initial_" + key)
            if not isinstance(initial, dict) or initial.get("value") != "initial":
                raise ValueError("missing_or_invalid_initial_media_binding")
        return {"source": APPS[app]["source"],
                "status": "true" if current["value"] == rule["kind"] else "false"}

    setattr(module, f"validate_{app}_rule", validate)
    setattr(module, f"evaluate_{app}", evaluate)
    setattr(module, f"read_{app}_snapshot", Mock(return_value=snapshot("initial")))
    return module


def documents(app, task_id=None, *, checkpoint=False):
    spec = APPS[app]
    task_id = spec["tasks"][0] if task_id is None else task_id
    rules = {name: {"package": spec["package"], "activity": spec["package"] + "/.Main",
                   "conditions": [{"name": "page", "equals": {"text": text}}]}
             for name, text in (("home_ui", "start"), ("entry", "entry"), ("handoff", "handoff"))}
    for name, kind in (("home", "initial"), ("goal", "goal"), ("recovery", "goal")):
        rules[name] = {"source": spec["source"], "package": spec["package"], "task_id": task_id, "kind": kind}
    rules["home"]["ui_check"] = "home_ui"
    task = {"id": task_id, "app": spec["package"], "description": "Complete the original request.",
            "visible_contract": "Preserve other objects.", "rule_key": "goal",
            "environment": {"width": 1080, "height": 2400},
            "preparation": {"initial_check": "home", "instructions": "Prepare the owned fixture."}}
    scenario = {"id": "PRIVATE_SCENARIO", "task_id": task_id, "entry_check": "entry", "flow_id": "flow",
                "prefix_max_decisions": 20, "resume_max_decisions": 20, "resume_checks": ["recovery"]}
    if checkpoint:
        rules["checkpoint"] = {**rules["home"], "kind": "checkpoint", "ui_check": "entry"}
        scenario["replay_initial_check"] = "checkpoint"
    return {"version": 8, "checks": rules}, task, scenario


def flow():
    return {"timeout_seconds": 10, "before_check": "entry", "after_check": "handoff",
            "initial_state": "start", "max_transitions": 1,
            "locators": {"button": {"by": "id", "value": "control"}},
            "states": {"start": {"check": "entry", "action": {"op": "click", "target": "button"}, "next": "end"},
                       "end": {"check": "handoff", "terminal": True}}}


class MediaDevice(FakeDevice):
    adb_path, serial = "synthetic-adb", "synthetic-emulator"

    def __init__(self, app, **kwargs):
        super().__init__(**kwargs)
        self.package = APPS[app]["package"]

    def capture(self, directory, deadline=None):
        state = super().capture(directory, deadline)
        state["activity"] = [self.package + "/.Main"]
        state["xml"] = state["xml"].replace("<node ", f'<node package="{self.package}" ')
        return state


class MediaSourceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.sequence = 0
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.modules = {app: adapter(app) for app in APPS}
        stack.enter_context(patch.dict(sys.modules, {m.__name__: m for m in self.modules.values()}))
        stack.enter_context(patch("subprocess.run", side_effect=AssertionError("No device or model processes")))
        stack.enter_context(patch("socket.socket", side_effect=AssertionError("No network")))

    def reader(self, app):
        return getattr(self.modules[app], f"read_{app}_snapshot")

    def run_case(self, app, *, task_id=None, device=None, agent=None, checkpoint=False, mode="no_takeover", **options):
        config, task, scenario = documents(app, task_id, checkpoint=checkpoint)
        self.sequence += 1
        arguments = {"task": task, "mode": mode, "device": device or MediaDevice(app), "agent": agent,
                     "checker": Checker(config), "preflight": True, "settle_seconds": 0,
                     "run_dir": self.directory / str(self.sequence)}
        if mode == "takeover":
            arguments.update(scenario=scenario, flow=flow())
        arguments.update(options)
        return run_task(**arguments)

    def test_version_gate_and_private_ui_isolation(self):
        for app, spec in APPS.items():
            config, _, _ = documents(app)
            for version in range(1, 8):
                with self.subTest(app=app, version=version), self.assertRaises(CheckConfigError):
                    Checker({**config, "version": version})
            checker = Checker(config)
            self.assertEqual(checker.required_evidence(["home", "goal", "recovery"]), {spec["source"]})
            self.assertEqual(checker.required_evidence(["entry", "handoff"]), set())
            with self.assertRaises(ConfigError):
                _ui_check_reference("goal", checker, "flow.before_check")
            for reference in ("missing", "goal"):
                altered = deepcopy(config)
                altered["checks"]["home"]["ui_check"] = reference
                with self.assertRaises(CheckConfigError):
                    Checker(altered)

    def test_task_and_recovery_binding_rejects_wrong_identity_source_and_kind(self):
        for app, spec in APPS.items():
            for task_id in spec["tasks"]:
                config, task, scenario = documents(app, task_id)
                self.assertIn(task_id, _tasks({"tasks": [task]}, Checker(config)))
                for name in ("home", "goal", "recovery"):
                    for field, value in (("task_id", 9999), ("package", "other.app"),
                                         ("kind", "goal" if name == "home" else "initial")):
                        altered = deepcopy(config)
                        altered["checks"][name][field] = value
                        if field == "package":
                            altered["checks"][name].pop("ui_check", None)
                        checker = Checker(altered)
                        with self.subTest(app=app, task_id=task_id, check=name, field=field), self.assertRaises(ConfigError):
                            tasks = _tasks({"tasks": [task]}, checker)
                            declaration = {k: v for k, v in scenario.items() if k not in {"task_id", "entry_check"}}
                            declaration["entry_id"] = "entry"
                            _scenarios({"entries": {"entry": {"task_id": task_id, "check": "entry"}},
                                        "scenarios": [declaration]}, tasks, checker, {"flow": flow()})
                for name in ("home", "goal"):
                    altered = deepcopy(config)
                    altered["checks"][name] = deepcopy(altered["checks"]["home_ui"])
                    with self.assertRaises(ConfigError):
                        _tasks({"tasks": [task]}, Checker(altered))
            config, task, _ = documents(app, 9999)
            with self.assertRaises(ConfigError):
                _tasks({"tasks": [task]}, Checker(config))

    def test_unusable_evidence_is_error_and_readable_mismatch_is_false(self):
        for app in APPS:
            key = app + "_snapshot"
            checker = Checker(documents(app)[0])
            for evidence in (None, {"status": "error"}):
                verdict = checker.check("goal", {key: evidence})
                self.assertEqual((verdict["status"], verdict["provider_status"]), ("error", "error"))
            state = {key: snapshot("initial"), "initial_" + key: snapshot("initial")}
            self.assertEqual(checker.check("goal", state)["status"], "false")

    def test_only_initial_and_shared_terminal_reads_with_no_agent_or_flow_leak(self):
        for app, spec in APPS.items():
            for task_id in spec["tasks"]:
                key = app + "_snapshot"
                device = MediaDevice(app, transitions=["entry", "handoff"])
                agent = FakeAgent([{"action": "tap", "coords": [10, 20]}, {"action": "done"}])
                shared = snapshot("initial")
                reads, checked_states = [], []

                def read(adb, serial, actual_task_id, *, deadline):
                    self.assertEqual((adb, serial, actual_task_id), (device.adb_path, device.serial, task_id))
                    self.assertIsInstance(deadline, float)
                    reads.append(device.state)
                    shared["value"] = "initial" if device.state == "start" else "goal"
                    return shared

                self.reader(app).side_effect = read
                checker = Checker(documents(app, task_id)[0])
                original_check = checker.check

                def check(name, state):
                    checked_states.append((name, deepcopy(state), id(state.get(key))))
                    return original_check(name, state)

                checker.check = check
                result = self.run_case(app, task_id=task_id, device=device, agent=agent, mode="takeover", checker=checker)
                self.assertTrue(result["task_success"], result)
                self.assertTrue(result["recovery_success"], result)
                self.assertEqual(reads, ["start", "handoff"])
                self.assertEqual(result["counts"]["decisions"], {"task": 0, "prefix": 1, "resume": 1})
                terminal_ids = []
                for name, state, identity in checked_states:
                    if name in {"entry", "handoff"}:
                        self.assertNotIn(key, state)
                    if name in {"goal", "recovery"}:
                        terminal_ids.append(identity)
                        self.assertEqual(state["initial_" + key]["value"], "initial")
                self.assertEqual(len(terminal_ids), 2)
                self.assertEqual(len(set(terminal_ids)), 1)
                for request in agent.requests:
                    self.assertNotIn("PRIVATE_", json.dumps(request))
                    self.assertNotIn(key, json.dumps(request))
                    self.assertIn("/observations/", request["observation"]["screenshot"])
                self.assertEqual(len(agent.requests[1]["history"]), 1)
                run = Path(result["run_dir"])
                self.assertEqual(len(list(run.glob(f"private/*/{key}.json"))), 2)
                self.assertFalse(list(run.glob(f"observations/*/{key}.json")))
                self.assertNotIn("PRIVATE_", (run / "agent_trace.jsonl").read_text())

    def test_entry_ui_never_bypasses_private_baseline(self):
        for app in APPS:
            for evidence, passed in ((snapshot("initial"), True), (snapshot("goal"), False),
                                     ({"status": "error"}, False)):
                self.reader(app).return_value = evidence
                result = self.run_case(app, device=MediaDevice(app, state="entry"), mode="takeover", preflight_only=True)
                self.assertEqual(result["preflight"]["passed"], passed)

    def test_reader_exceptions_are_private_error_evidence(self):
        for app in APPS:
            reader = self.reader(app)
            reader.side_effect = RuntimeError("PRIVATE_EXCEPTION_DETAILS")
            agent = FakeAgent([])
            result = self.run_case(app, agent=agent)
            self.assertEqual(result["termination_reason"], "preflight_error")
            self.assertFalse(agent.requests)
            reader.side_effect = [snapshot("initial"), RuntimeError("PRIVATE_EXCEPTION_DETAILS")]
            result = self.run_case(app, agent=FakeAgent([{"action": "done"}]))
            self.assertEqual(result["evaluation_status"], "error")
            self.assertIsNone(result["task_success"])
            evidence = list(Path(result["run_dir"]).glob(f"private/*/{app}_snapshot.json"))
            self.assertEqual(len(evidence), 2)
            saved = [json.loads(p.read_text()) for p in evidence]
            errors = [s for s in saved if s["status"] == "error"]
            self.assertEqual(errors, [{"status": "error", "reason": app + "_snapshot_exception",
                                       "error_type": "RuntimeError", "operations": []}])

    def test_recorder_refuses_mixed_task_identities_before_reading(self):
        for app, spec in APPS.items():
            config, _, _ = documents(app)
            config["checks"]["recovery"]["task_id"] = spec["tasks"][1]
            recorder = RunRecorder(self.directory / app)
            state = recorder.verification_evidence(MediaDevice(app), Checker(config), ["goal", "recovery"], {}, phase="task")
            self.reader(app).assert_not_called()
            self.assertEqual(state[app + "_snapshot"]["status"], "error")

    def test_only_exact_vlc_2024_checkpoint_can_authorize_replay(self):
        config, task, scenario = documents("vlc", checkpoint=True)
        self.assertEqual(validate_replay_checkpoint(scenario, task, Checker(config)), "checkpoint")
        for app, spec in APPS.items():
            for task_id in spec["tasks"]:
                if task_id == 2024:
                    continue
                config, task, scenario = documents(app, task_id, checkpoint=True)
                with self.assertRaises(ValueError):
                    validate_replay_checkpoint(scenario, task, Checker(config))
        changes = [(name, field, value) for name in ("home", "checkpoint", "goal")
                   for field, value in (("task_id", 2025), ("package", "other.app"),
                                        ("kind", "goal" if name != "goal" else "initial"))]
        changes += [("checkpoint", "ui_check", value) for value in (None, "home_ui", "goal", "missing")]
        for name, field, value in changes:
            config, task, scenario = documents("vlc", checkpoint=True)
            if value is None:
                config["checks"][name].pop(field)
            else:
                config["checks"][name][field] = value
            with self.subTest(check=name, field=field, value=value), self.assertRaises(ValueError):
                validate_replay_checkpoint(scenario, task, Checker(config))
        config, task, scenario = documents("vlc", checkpoint=True)
        scenario["resume_checks"] = ["checkpoint"]
        with self.assertRaises(ValueError):
            validate_replay_checkpoint(scenario, task, Checker(config))

    def test_checkpoint_replay_is_preflighted_model_free_and_not_a_score(self):
        reader = self.reader("vlc")
        reader.return_value = snapshot("checkpoint")
        agent = FakeAgent([])
        result = self.run_case("vlc", device=MediaDevice("vlc", state="entry", transitions=["handoff"]),
                               agent=agent, checkpoint=True, mode="takeover", takeover_only=True)
        self.assertEqual(result["termination_reason"], "takeover_replay_only")
        self.assertEqual(result["preflight"]["scope"], "takeover_replay_checkpoint")
        self.assertEqual(result["preflight"]["initial_check_name"], "checkpoint")
        self.assertEqual(result["takeover_status"], "VALID")
        self.assertIsNone(result["task_success"])
        self.assertIsNone(result["recovery_success"])
        reader.assert_called_once()
        self.assertFalse(agent.requests)
        self.assertEqual(sum(result["counts"]["decisions"].values()), 0)
        with self.assertRaisesRegex(ValueError, "requires preflight"):
            self.run_case("vlc", checkpoint=True, mode="takeover", takeover_only=True, preflight=False)

    def test_checkpoint_does_not_bypass_wrong_ui_inventory_or_normal_initial_state(self):
        for evidence, page in ((snapshot("initial"), "entry"), (snapshot("checkpoint"), "start"),
                               ({"status": "error"}, "entry")):
            self.reader("vlc").return_value = evidence
            device = MediaDevice("vlc", state=page)
            result = self.run_case("vlc", device=device, checkpoint=True, mode="takeover", takeover_only=True)
            self.assertEqual(result["termination_reason"], "preflight_error")
            self.assertIsNone(result["preflight"]["initial_entry_check"])
            self.assertFalse(device.actions)
        self.reader("vlc").return_value = snapshot("checkpoint")
        result = self.run_case("vlc", device=MediaDevice("vlc", state="entry"), checkpoint=True, mode="takeover")
        self.assertEqual(result["termination_reason"], "preflight_error")
        self.assertEqual(result["preflight"]["initial_check_name"], "home")
        self.reader("vlc").side_effect = [snapshot("initial"), snapshot("goal")]
        result = self.run_case("vlc", device=MediaDevice("vlc", transitions=["entry", "handoff"]),
                               agent=FakeAgent([{"action": "tap", "coords": [10, 20]}, {"action": "done"}]),
                               checkpoint=True, mode="takeover")
        self.assertEqual(result["preflight"]["scope"], "task_initial_state")
        self.assertTrue(result["recovery_success"])

    def test_cli_and_reference_provenance_include_all_json_schemas(self):
        schema_root = self.directory / "schemas"
        nested = schema_root / "media"
        nested.mkdir(parents=True)
        paths = [schema_root / "vlc_schema.json", nested / "wikipedia_schema.json"]
        for index, path in enumerate(paths):
            path.write_text(json.dumps({"schema": index}))
        (schema_root / "unrelated.txt").write_text("not a schema")
        expected = {str(path.resolve()): hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}
        with patch.object(cli, "SCHEMA_DIR", schema_root):
            actual = {item["path"]: item["sha256"] for item in cli.provenance([])}
        self.assertEqual({path: actual[path] for path in expected}, expected)
        self.assertNotIn(str(schema_root / "unrelated.txt"), actual)

        config, task, _ = documents("vlc")
        plan = {"version": 1, "task_id": 2024, "mode": "no_takeover",
                "steps": [{"name": "finish", "action": {"action": "done"}}]}
        plan_path = self.directory / "plan.json"
        plan_path.write_text(json.dumps(plan))
        appium_module = ModuleType("resumebench.devices.appium")
        appium_module.AppiumDevice = Mock(return_value=Mock())
        metadata = []

        def run(**kwargs):
            kwargs["run_dir"].mkdir(parents=True)
            kwargs["agent"].index = 1
            metadata.append(kwargs["metadata"])
            return {"run_dir": str(kwargs["run_dir"]), "task_success": True}

        suite = {"tasks": [task], "scenario": None, "flow": None, "config_paths": [], "checks": Checker(config)}
        with patch.object(reference_cli, "SCHEMA_DIR", schema_root), \
                patch.object(reference_cli, "load_suite", return_value=suite), \
                patch.dict(sys.modules, {appium_module.__name__: appium_module}), \
                patch("resumebench.core.runner.run_task", side_effect=run), redirect_stdout(io.StringIO()):
            code = reference_cli.main(["--plan", str(plan_path), "--output-dir", str(self.directory / "reference")])
        self.assertEqual(code, 0)
        actual = {item["path"]: item["sha256"] for item in metadata[0]["sources"]}
        self.assertEqual({path: actual[path] for path in expected}, expected)


if __name__ == "__main__":
    unittest.main()

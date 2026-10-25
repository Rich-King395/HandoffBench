"""New evaluator evidence stays private across takeover and the shared budget."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from resumebench.core.runner import run_task
from resumebench.core.runner import RunRecorder
from resumebench.core.takeover import execute_takeover
from resumebench.core.config import _scenarios, _flows, _private_app_evidence_binding, _ui_check_reference, ConfigError
from resumebench.core.instances import source_task_id
from resumebench.core.replay_checkpoint import validate_replay_checkpoint
from resumebench.evaluation.checks import Checker
from scripts import controlled_content
from tests.core.test_resumebench_runner import FakeAgent, FakeChecker, FakeDevice
from tests.apps.antennapod.test_resumebench_antennapod_evidence import seeded, queued


class NewAppObservationBoundaryTests(unittest.TestCase):
    def run_with_takeover(self, task_id, *, exhaust=False):
        chrome = source_task_id(task_id) in (2082, 2083, 2090, 2091)
        app = "com.android.chrome" if chrome else "de.danoeh.antennapod"
        reader = ("resumebench.evaluation.apps.chrome.read_chrome_snapshot" if chrome else
                  "resumebench.evaluation.apps.antennapod.read_antennapod_snapshot")
        task = {"id": task_id, "app": app, "description": "Public goal only", "rule_key": "goal",
                "environment": {"width": 1080, "height": 2400},
                "preparation": {"initial_check": "initial"}}
        scenario = {"id": "hidden_scenario", "task_id": task_id, "entry_check": "entry",
                    "flow_id": "hidden_flow", "resume_checks": ["resume"],
                    "prefix_max_decisions": 20, "resume_max_decisions": 20}
        flow = {"timeout_seconds": 20, "before_check": "entry", "after_check": "handoff",
                "initial_state": "entry", "max_transitions": 1,
                "locators": {"private_button": {"by": "id", "value": "secret_takeover_control"}},
                "states": {"entry": {"check": "entry", "action": {"op": "click", "target": "private_button"},
                                     "next": "handoff"},
                           "handoff": {"check": "handoff", "terminal": True}}}
        device = FakeDevice("start", ["entry", "handoff"])
        device.adb_path, device.serial = "fake-adb", "emulator-5998"
        prefix = {"action": "back", "reason": "public_prefix_action"}
        actions = [prefix] + ([{"action": "back"}] * 19 + [{"action": "done"}] if exhaust else [{"action": "done"}])
        agent = FakeAgent(actions)
        checker = FakeChecker({("entry", "entry"): "true", ("handoff", "handoff"): "true",
                               ("goal", "handoff"): "true", ("resume", "handoff"): "true"})
        secret = {"status": "ok", "secret_inventory": "PRIVATE_BOOKMARKS_AND_PODCAST_ROWS"}
        with tempfile.TemporaryDirectory() as folder, patch(reader, return_value=deepcopy(secret)) as read:
            directory = Path(folder) / "run"
            result = run_task(task=task, mode="takeover", device=device, agent=agent, checker=checker,
                              scenario=scenario, flow=flow, run_dir=directory, settle_seconds=0,
                              max_decisions=20)
            self.assertGreater(read.call_count, 0)
            self.assertTrue(all(call.args[2] == task_id for call in read.call_args_list))
            private_name = "chrome_snapshot.json" if chrome else "antennapod_snapshot.json"
            self.assertTrue(list((directory / "private").glob("*/" + private_name)))
            self.assertFalse(list((directory / "observations").glob("*/" + private_name)))
            trace = (directory / "agent_trace.jsonl").read_text()
            for hidden in ("PRIVATE_BOOKMARKS_AND_PODCAST_ROWS", "hidden_scenario", "hidden_flow",
                           "secret_takeover_control", "private_button"):
                self.assertNotIn(hidden, repr(agent.requests))
                self.assertNotIn(hidden, trace)
        self.assertEqual(result["takeover_status"], "VALID")
        self.assertIn("public_prefix_action", repr(agent.requests[1]["history"]))
        self.assertEqual(set(agent.requests[1]["observation"]), {"xml", "screenshot", "width", "height"})
        return result, agent

    def test_all_new_capture_hooks_keep_private_rows_out_of_resumed_observations_and_history(self):
        for task_id in (2082, 2083, 2084, 2085, 2086, 2089, 2090, 2091, 2092, 2093):
            with self.subTest(task_id=task_id):
                result, agent = self.run_with_takeover(task_id)
                self.assertTrue(result["task_success"])
                self.assertEqual(len(agent.requests), 2)

    def test_new_apps_cannot_request_decision_21_after_takeover(self):
        for task_id in (2082, 2083, 2084, 2085, 2086, 2089, 2090, 2091, 2092, 2093):
            with self.subTest(task_id=task_id):
                result, agent = self.run_with_takeover(task_id, exhaust=True)
                self.assertEqual(result["termination_reason"], "budget_exhausted")
                self.assertEqual(result["counts"]["decisions"], {"task": 0, "prefix": 1, "resume": 19})
                self.assertEqual(len(agent.requests), 20)
                self.assertFalse(result["task_success"])


class ControlledContentServiceTests(unittest.TestCase):
    def test_repeated_prepare_reuses_matching_server_but_recreates_each_device_mapping(self):
        expected = {"service": "resumebench_browser_podcast_v1", "assets": {"travel.html": "a" * 64}}
        with tempfile.TemporaryDirectory() as folder, patch.object(controlled_content, "ROOT", Path(folder)), \
                patch.object(controlled_content, "identity", return_value=expected), \
                patch.object(controlled_content, "read_health", return_value=deepcopy(expected)), \
                patch.object(controlled_content.subprocess, "Popen") as spawn, \
                patch.object(controlled_content.subprocess, "run") as adb:
            first = controlled_content.ensure_content_service("adb", "emulator-5996")
            second = controlled_content.ensure_content_service("adb", "emulator-5998")
        self.assertEqual(first["assets"], second["assets"])
        spawn.assert_not_called()
        self.assertEqual(adb.call_count, 2)
        self.assertEqual(adb.call_args_list[0].args[0], ["adb", "-s", "emulator-5996", "reverse", "tcp:8765", "tcp:8765"])
        self.assertEqual(adb.call_args_list[1].args[0][2], "emulator-5998")

    def test_wrong_service_on_reserved_port_is_not_killed_or_rebound(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(controlled_content, "ROOT", Path(folder)), \
                patch.object(controlled_content, "identity", return_value={"service": "expected"}), \
                patch.object(controlled_content, "read_health", return_value={"service": "someone_else"}), \
                patch.object(controlled_content.subprocess, "Popen") as spawn, \
                patch.object(controlled_content.subprocess, "run") as adb:
            with self.assertRaisesRegex(RuntimeError, "different fixture service"):
                controlled_content.ensure_content_service("adb", "emulator-5998")
        spawn.assert_not_called()
        adb.assert_not_called()

    def test_closed_or_non_service_port_start_failure_never_installs_device_mapping(self):
        process = Mock(pid=1234)
        process.poll.return_value = 1
        with tempfile.TemporaryDirectory() as folder, patch.object(controlled_content, "ROOT", Path(folder)), \
                patch.object(controlled_content, "identity", return_value={"service": "expected"}), \
                patch.object(controlled_content, "read_health", return_value=None), \
                patch.object(controlled_content.subprocess, "Popen", return_value=process), \
                patch.object(controlled_content.subprocess, "run") as adb:
            with self.assertRaisesRegex(RuntimeError, "could not start"):
                controlled_content.ensure_content_service("adb", "emulator-5998")
        adb.assert_not_called()
        process.kill.assert_not_called()


class PrivateTakeoverBoundaryTests(unittest.TestCase):
    package = "de.danoeh.antennapod"
    task_id = 2085

    def checker(self):
        def ui(marker):
            return {"package": self.package, "activity": self.package + "/.MainActivity",
                    "conditions": [{"name": "visible_marker", "equals": {"text": marker}, "exactly": 1}]}
        def private(kind, ui_name=None):
            rule = {"source": "android_antennapod", "package": self.package, "task_id": self.task_id, "kind": kind}
            return {**rule, "ui_check": ui_name} if ui_name else rule
        return Checker({"version": 11, "checks": {
            "initial_ui": ui("start"), "entry_ui": ui("entry"), "handoff_ui": ui("handoff"),
            "initial": private("initial", "initial_ui"),
            "checkpoint": private("checkpoint", "entry_ui"),
            "handoff": private("handoff", "handoff_ui"), "goal": private("goal"),
        }})

    def flow(self):
        return {"timeout_seconds": 2, "before_check": "checkpoint", "after_check": "handoff",
                "initial_state": "entry", "max_transitions": 1,
                "locators": {"remove": {"by": "id", "value": "remove"}},
                "states": {"entry": {"check": "checkpoint", "action": {"op": "click", "target": "remove"},
                                     "next": "handoff"},
                           "handoff": {"check": "handoff", "terminal": True, "timeout_seconds": .25}}}

    def device(self):
        package = self.package
        class Device(FakeDevice):
            adb_path, serial = "fake-adb", "emulator-5998"
            def capture(self, directory, deadline=None):
                state = super().capture(directory, deadline)
                state["xml"] = f'<hierarchy><node package="{package}" text="{self.state}" /></hierarchy>'
                state["activity"] = [package + "/.MainActivity"]
                return state
        return Device("entry", ["handoff"])

    def run_flow(self, *, before_valid=True, after_kind="removed"):
        _, _, initial = seeded(self.task_id)
        added = queued(initial)
        device = self.device()
        def read(*args, **kwargs):
            if device.state == "entry":
                return deepcopy(added if before_valid else initial)
            if after_kind == "read_error":
                raise RuntimeError("Private provider unavailable")
            return deepcopy(added if after_kind == "not_removed" else initial)
        with tempfile.TemporaryDirectory() as folder, \
                patch("resumebench.evaluation.apps.antennapod.read_antennapod_snapshot", side_effect=read):
            recorder = RunRecorder(Path(folder) / "run", task_app=self.package, task_id=self.task_id)
            recorder.initial_evidence["antennapod_snapshot"] = deepcopy(initial)
            result = execute_takeover(device=device, checker=self.checker(), flow=self.flow(), recorder=recorder)
        return result, device

    def test_visible_queue_without_stored_prefix_progress_cannot_begin_takeover(self):
        result, device = self.run_flow(before_valid=False)
        self.assertEqual(result["status"], "TAKEOVER_INVALID")
        self.assertFalse(device.actions)

    def test_visible_removal_without_stored_rollback_is_not_valid(self):
        result, device = self.run_flow(after_kind="not_removed")
        self.assertEqual(result["status"], "TAKEOVER_INVALID")
        self.assertEqual(len(device.actions), 1)

    def test_handoff_provider_read_error_is_not_success_and_mutation_is_not_retried(self):
        result, device = self.run_flow(after_kind="read_error")
        self.assertEqual(result["status"], "TAKEOVER_INVALID")
        self.assertEqual(len(device.actions), 1)
        self.assertTrue(any(check["status"] == "error" for check in result["checks"]))

    def test_proven_queue_rollback_with_protection_is_valid(self):
        result, device = self.run_flow()
        self.assertEqual(result["status"], "VALID")
        self.assertEqual(len(device.actions), 1)

    def test_replay_checkpoint_has_exact_task_binding_and_needs_no_earlier_snapshot(self):
        checker = self.checker()
        scenario = {"task_id": self.task_id, "entry_check": "checkpoint", "replay_initial_check": "checkpoint",
                    "resume_checks": ["goal"]}
        task = {"id": self.task_id, "app": self.package, "rule_key": "goal", "preparation": {"initial_check": "initial"}}
        self.assertEqual(validate_replay_checkpoint(scenario, task, checker), "checkpoint")
        _, _, initial = seeded(self.task_id)
        state = {"activity": [self.package + "/.MainActivity"],
                 "xml": f'<hierarchy><node package="{self.package}" text="entry"/></hierarchy>',
                 "antennapod_snapshot": queued(initial)}
        self.assertEqual(checker.check("checkpoint", state)["status"], "true")
        self.assertEqual(checker.check("initial", state)["status"], "false")
        with self.assertRaises(ValueError):
            validate_replay_checkpoint(scenario, {**task, "id": 2084}, checker)

    def test_queue_parameter_checkpoint_keeps_real_identity_and_is_not_a_normal_start(self):
        self.task_id = 2089
        self.test_replay_checkpoint_has_exact_task_binding_and_needs_no_earlier_snapshot()
        result, device = self.run_flow()
        self.assertEqual(result["status"], "VALID")
        self.assertEqual(len(device.actions), 1)
        result, device = self.run_flow(after_kind="not_removed")
        self.assertEqual(result["status"], "TAKEOVER_INVALID")
        self.assertEqual(len(device.actions), 1)

    def test_instance_private_guards_cannot_borrow_seed_or_another_app_identity(self):
        self.task_id = 2089
        checker = self.checker()
        task = {"id": 2089, "app": self.package, "rule_key": "goal",
                "preparation": {"initial_check": "initial"},
                "environment": {"android_api": 31, "width": 1080, "height": 2400,
                    "density": 420, "locale": "en-US", "orientation": "portrait", "app_version": "3.12.2"}}
        _private_app_evidence_binding(task, checker, ["checkpoint", "handoff"])
        _, _, seed_initial = seeded(2085)
        self.assertEqual(checker.check("checkpoint", {"antennapod_snapshot": queued(seed_initial)})["status"], "error")
        for foreign in (2085, 2096):
            rules = deepcopy(checker.config)
            rules["checks"]["foreign"] = {**rules["checks"]["handoff"], "task_id": foreign}
            foreign_checker = Checker(rules)
            with self.subTest(foreign=foreign), self.assertRaises(ConfigError):
                _private_app_evidence_binding(task, foreign_checker, ["foreign"])
        rules = deepcopy(checker.config)
        rules["checks"]["foreign"] = {"source": "android_chrome", "package": "com.android.chrome",
                                       "task_id": 2086, "kind": "goal"}
        with self.assertRaises(ConfigError):
            _private_app_evidence_binding(task, Checker(rules), ["foreign"])
        altered = deepcopy(checker.config)
        altered["checks"]["initial"] = {**altered["checks"]["initial"], "kind": "checkpoint"}
        with self.assertRaises(ConfigError):
            _private_app_evidence_binding(task, Checker(altered), ["initial", "goal"])

    def test_numeric_neighbors_and_wrong_source_do_not_gain_private_boundary_permissions(self):
        for task_id, source in ((2098, "android_chrome"), (2096, "android_chrome"),
                                (2086, "android_antennapod")):
            checker = Mock()
            checker.names = {"guard", "ui"}
            checker.config = {"checks": {"guard": {"task_id": task_id, "source": source,
                                                     "kind": "initial", "ui_check": "ui"}}}
            checker.required_evidence.side_effect = lambda names: {source} if names == ["guard"] else set()
            with self.subTest(task_id=task_id, source=source), self.assertRaises(ConfigError):
                _ui_check_reference("guard", checker, "foreign boundary")

    def test_cross_task_and_cross_app_private_flow_guards_are_rejected_before_device_io(self):
        from scripts.antennapod.configuration import fragment
        for foreign in ("other_task", "other_source"):
            with self.subTest(foreign=foreign):
                data = fragment()
                tasks = {task["id"]: task for task in data["tasks"]}
                scenario = next(row for row in data["scenarios"] if row["entry_id"] == "antennapod_2085_entry")
                flow = data["flows"][scenario["flow_id"]]
                name = "foreign_guard"
                if foreign == "other_task":
                    rule = deepcopy(data["checks"]["antennapod_2084_handoff"])
                else:
                    data["checks"]["foreign_ui"] = {"package": "com.android.chrome", "activity": "com.android.chrome/.Main",
                        "conditions": [{"name": "page", "equals": {"text": "page"}}]}
                    rule = {"source": "android_chrome", "package": "com.android.chrome", "task_id": 2082,
                            "kind": "preserved", "ui_check": "foreign_ui"}
                data["checks"][name] = rule
                flow["after_check"] = name
                for state in flow["states"].values():
                    if state.get("terminal"):
                        state["check"] = name
                checker = Checker({"version": 11, "checks": data["checks"]})
                flows = _flows({"version": 2, "locators_file": "locators.yaml", "flows": data["flows"]}, checker, data["locators"])
                with self.assertRaises(ConfigError):
                    _scenarios({"entries": data["entries"], "scenarios": data["scenarios"]}, tasks, checker, flows)


if __name__ == "__main__":
    unittest.main()

"""Date ownership crosses process boundaries without leaking preparation data."""
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from resumebench.batch.calendar_date_binding import bind_run_stage, load_prepared_date
from resumebench.core.runner import run_task
from resumebench.evaluation.apps.calendar_instance_date import DECLARATION
from tests.apps.calendar.test_resumebench_calendar_ui_time import captured
from tests.core.test_resumebench_runner import FakeAgent, FakeDevice

PACKAGE = "com.google.android.calendar"


class CalendarPreparationDateBindingTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.task = {"id": 2128, "app": PACKAGE, "rule_key": "goal", "description": "Create tomorrow's event.",
                     "environment": {"width": 1080, "height": 2400},
                     "preparation": {"initial_check": "home", "instructions": "Prepare owned data."}}
        self.checker = Mock()
        self.checker.config = {"checks": {"goal": {"package": PACKAGE,
            "calendar_device_date": {**DECLARATION, "offset_days": 1}}}}
        self.checker.required_evidence.return_value = set()
        self.checker.check.return_value = {"status": "true"}
        epoch = int(datetime(2026, 9, 20, 15, 59, 55, tzinfo=timezone.utc).timestamp())
        self.helper = {"scope": "fixture_preparation_not_agent_evaluation", "passed": True, "task_id": 2128,
                       "session_cleanup": {"status": "ok"}, "fixture_date": "2026-09-20",
                       "fixture_clock": {"source": "android_device_clock", "device": "emulator-fixture",
                           "timezone": "Asia/Shanghai", "before_epoch_seconds": epoch,
                           "after_epoch_seconds": epoch + 2, "local_date": "2026-09-20"}}
        self.helper_path = self.root / "helper-result.json"
        self.owner_path = self.root / "owner.json"
        self.write_receipt()

    def write_receipt(self):
        self.helper_path.write_text(json.dumps(self.helper))
        self.owner = {"schema_version": 1, "scope": "batch_legacy_fixture_ownership_v1", "task_id": 2128,
                      "device": "emulator-fixture", "helper_report": deepcopy(self.helper),
                      "helper_result": str(self.helper_path),
                      "helper_sha256": hashlib.sha256(self.helper_path.read_bytes()).hexdigest()}
        self.owner_path.write_text(json.dumps(self.owner))
        self.digest = hashlib.sha256(self.owner_path.read_bytes()).hexdigest()

    def load(self, **kwargs):
        return load_prepared_date(self.owner_path, self.digest,
                                 **{"task_id": 2128, "device": "emulator-fixture", **kwargs})

    def test_verified_owner_binds_date_task_device_and_helper_hash(self):
        self.assertEqual(self.load()["date"], "2026-09-20")
        for kwargs in ({"task_id": 2129}, {"device": "other"}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.load(**kwargs)
        self.helper_path.write_text(self.helper_path.read_text() + " ")
        with self.assertRaisesRegex(ValueError, "helper evidence"):
            self.load()
        self.write_receipt()
        self.owner_path.write_text(self.owner_path.read_text() + " ")
        with self.assertRaisesRegex(ValueError, "manifest changed"):
            self.load()

    def test_receipt_rejects_failed_preparation_and_inconsistent_date_clock(self):
        for transform in (lambda v: v.update(passed=False),
                          lambda v: v.update(fixture_date="2026-09-21"),
                          lambda v: v["fixture_clock"].update(device="other"),
                          lambda v: v["fixture_clock"].update(before_epoch_seconds=True),
                          lambda v: v["fixture_clock"].update(after_epoch_seconds=v["fixture_clock"]["before_epoch_seconds"]+10)):
            original = deepcopy(self.helper)
            transform(self.helper);self.write_receipt()
            with self.assertRaises(ValueError):self.load()
            self.helper = original

    def test_main_reference_and_replay_stage_bindings_do_not_mutate_frozen_plan(self):
        for argv in (["python", "main.py", "--mode", "no_takeover"],
                     ["python", "scripts/run_resumebench_reference.py", "--plan", "plan.json"],
                     ["python", "main.py", "--mode", "takeover", "--replay-takeover"]):
            stage = {"argv": argv, "output": "out"};before = deepcopy(stage)
            bound = bind_run_stage(stage, task=self.task, checker=self.checker, device="emulator-fixture",
                                   manifest=self.owner_path, manifest_sha256=self.digest)
            self.assertEqual(stage, before)
            self.assertEqual(bound["argv"][-4:], ["--calendar-preparation-manifest", str(self.owner_path),
                                                "--calendar-preparation-sha256", self.digest])
            with self.assertRaisesRegex(ValueError, "already attached"):
                bind_run_stage(bound, task=self.task, checker=self.checker, device="emulator-fixture", manifest=self.owner_path)
        old = {"id": 2003, "app": PACKAGE, "rule_key": "old_goal"}
        self.assertIs(bind_run_stage(stage, task=old, checker=self.checker, device="emulator-fixture", manifest=None), stage)
        with self.assertRaisesRegex(ValueError, "requires its verified"):
            bind_run_stage(stage, task=self.task, checker=self.checker, device="emulator-fixture", manifest=None)

    def test_acceptance_reference_and_replay_forward_the_verified_binding(self):
        from contextlib import nullcontext, redirect_stdout
        import io
        from types import SimpleNamespace
        from scripts import run_resumebench_acceptance as acceptance
        from scripts import run_resumebench_batch as batch
        from tests.cli.test_resumebench_acceptance import dummy_plan, restore_receipt
        for kind in ("reference", "replay"):
            out = self.root / ("acceptance-" + kind)
            plan = dummy_plan(out)
            plan["device"] = "emulator-fixture"
            trial = plan["trials"][0]
            trial.update(task_id=2128, kind=kind, mode="replay" if kind == "replay" else "no_takeover")
            trial["stages"]["run"]["argv"] = ["python", "main.py" if kind == "replay" else "scripts/run_resumebench_reference.py"]
            manager = Mock()
            manager.assert_manifest = Mock()
            manager.begin_trial.return_value = {"generation": "generation-1"}
            manager.restore.return_value = {**restore_receipt(), "device_serial": "emulator-fixture"}
            manager.mark_prepared.return_value = {"generation": "generation-1", "manifest_path": str(self.owner_path), "manifest_sha256": self.digest}
            manager.seal_result.return_value = {"path": "seal.json"}
            adapter = SimpleNamespace(verify_stage=Mock(return_value={"passed": True}),
                                      extract_manifest=lambda _: str(self.owner_path))
            contexts = {2128: {"task": self.task, "suite": {"checks": self.checker}}}
            executed = []
            def collect(stage):
                path = Path(stage["output"]) / "result.json"
                path.parent.mkdir(parents=True, exist_ok=True)
                report = {"takeover_status": "VALID", "task_success": True, "recovery_success": True}
                path.write_text(json.dumps(report))
                return path, report
            with patch.object(batch, "device_lock", return_value=nullcontext(41)), \
                 patch.object(batch, "create_environment", return_value=manager), \
                 patch.object(batch, "verify_sources"), \
                 patch.object(batch, "execute_stage", side_effect=lambda stage, **kw: executed.append(deepcopy(stage)) or 0), \
                 patch.object(batch, "collect", side_effect=collect), \
                 patch.object(acceptance, "fixture_stage", side_effect=lambda stage, _: stage), \
                 patch.object(acceptance, "adapter", return_value=adapter), \
                 patch.object(acceptance, "verify_reference"), patch.object(batch, "verify_run", return_value={}), \
                 redirect_stdout(io.StringIO()):
                code = acceptance.run_plan(plan, contexts)
                self.assertEqual(code, 0, (out / "summary.json").read_text())
            self.assertEqual(len(executed), 2)
            self.assertEqual(executed[1]["argv"][-4:], ["--calendar-preparation-manifest", str(self.owner_path),
                                                      "--calendar-preparation-sha256", self.digest])
            self.assertNotIn("--calendar-preparation-manifest", trial["stages"]["run"]["argv"])

    def test_main_agent_and_replay_dispatch_forward_preparation_without_model_calls(self):
        from resumebench import cli
        from tests.cli.test_resumebench_appium_cli import AppiumCliTests
        for replay in (False, True):
            harness = AppiumCliTests()
            harness.setUp()
            self.addCleanup(harness.doCleanups)
            scenario = {"id": "calendar_test", "task_id": 2128} if replay else None
            suite = {"tasks": [self.task], "checks": self.checker, "scenario": scenario,
                     "flow": None, "config_paths": []}
            extra = (["--scenario", "calendar_test", "--replay-takeover"] if replay else [])
            with patch.object(cli, "load_suite", return_value=suite), patch.object(cli, "provenance", return_value=[]):
                code = harness.invoke("--mode", "takeover" if replay else "no_takeover",
                    "--device", "emulator-fixture", "--calendar-preparation-manifest", str(self.owner_path),
                    "--calendar-preparation-sha256", self.digest, *extra, forbid_agent=replay)
            self.assertEqual(code, 0, harness.stderr.getvalue())
            kwargs = harness.runner.call_args.kwargs
            self.assertEqual(kwargs["prepared_calendar_date"], self.load())
            self.assertEqual(kwargs["metadata"]["calendar_preparation"]["sha256"], self.digest)
            self.assertEqual(kwargs["takeover_only"], replay)

    def test_reference_dispatch_forwards_authenticated_preparation(self):
        from contextlib import redirect_stdout
        import io
        from scripts import run_resumebench_reference as reference
        plan_path = self.root / "reference.json"
        plan_path.write_text(json.dumps({"version": 1, "task_id": 2128, "mode": "no_takeover",
            "steps": [{"name": "finish", "action": {"action": "done"}}]}))
        suite = {"tasks": [self.task], "checks": self.checker, "scenario": None,
                 "flow": None, "config_paths": []}
        def run(**kwargs):
            kwargs["run_dir"].mkdir(parents=True)
            kwargs["agent"].index = 1
            return {"task_success": True, "takeover_status": "NOT_APPLICABLE", "recovery_success": None}
        with patch.object(reference, "load_suite", return_value=suite), \
             patch.object(reference, "python_sources", return_value=[]), \
             patch.object(reference, "SCHEMA_DIR", self.root / "no-schemas"), \
             patch("resumebench.devices.appium.AppiumDevice") as device, \
             patch("resumebench.core.runner.run_task", side_effect=run) as runner, redirect_stdout(io.StringIO()):
            code = reference.main(["--plan", str(plan_path), "--device", "emulator-fixture",
                "--output-dir", str(self.root / "reference-output"),
                "--calendar-preparation-manifest", str(self.owner_path), "--calendar-preparation-sha256", self.digest])
        self.assertEqual(code, 0)
        self.assertEqual(runner.call_args.kwargs["prepared_calendar_date"], self.load())
        device.return_value.close.assert_called_once_with()

    def run_case(self, times, *, prepared=True):
        device = FakeDevice();device.serial = "emulator-fixture"
        agent = FakeAgent([{"action": "done"}])
        values = iter(times)
        def private_capture(device, directory, deadline=None):
            state = captured(next(values))
            Path(directory).mkdir(parents=True, exist_ok=True)
            return state
        with patch("resumebench.evaluation.apps.calendar_capture.capture_calendar_state", side_effect=private_capture):
            result = run_task(task=self.task, mode="no_takeover", device=device, agent=agent, checker=self.checker,
                              run_dir=self.root / ("bound" if prepared else "standalone"), preflight=True,
                              settle_seconds=0, prepared_calendar_date=self.load() if prepared else None)
        return result, agent, device

    def test_midnight_between_prepare_and_run_fails_before_any_agent_decision(self):
        result, agent, device = self.run_case(["2026-09-20T16:00:02"])
        self.assertEqual(result["termination_reason"], "preflight_error")
        self.assertIn("changed between preparation and run", result["error"]["message"])
        self.assertEqual(sum(result["counts"]["decisions"].values()), 0)
        self.assertEqual(agent.requests, []);self.assertEqual(device.actions, [])
        self.checker.check.assert_not_called()

    def test_public_goal_and_all_checks_keep_prepared_date_even_if_run_crosses_midnight(self):
        result, agent, _ = self.run_case(["2026-09-20T15:59:56", "2026-09-20T16:00:02"])
        self.assertTrue(result["task_success"])
        self.assertIn("tomorrow is 2026-09-21", agent.requests[0]["goal"])
        self.assertNotIn("fixture_clock", json.dumps(agent.requests))
        self.assertNotIn(str(self.owner_path), json.dumps(agent.requests))
        for call in self.checker.check.call_args_list:
            self.assertEqual(call.args[1]["calendar_fixture_date"]["date"], "2026-09-20")

    def test_standalone_without_receipt_freezes_only_at_run_preflight(self):
        result, agent, _ = self.run_case(["2026-09-20T16:00:02", "2026-09-20T16:00:04"], prepared=False)
        self.assertTrue(result["task_success"])
        self.assertIn("tomorrow is 2026-09-22", agent.requests[0]["goal"])


if __name__ == "__main__":
    unittest.main()

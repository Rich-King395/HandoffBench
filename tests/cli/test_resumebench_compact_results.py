"""Compact storage preserves scores and permits the next independent restore."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
import uuid
from unittest.mock import patch

from resumebench.batch import retention
from resumebench.batch.reporting import summarize
from resumebench.environments.manager import EnvironmentManager
from scripts import run_resumebench_batch as batch
from tests.cli.environment_fixtures import baseline_file
from tests.cli import test_resumebench_batch_environment as env_tests
from tests.cli import test_resumebench_batch_multi as multi_tests
from tests.environments.test_resumebench_environment_manager import FakeBackend


class CompactBatchTests(unittest.TestCase):
    _frozen = None

    def plan(self, *extra):
        # Freeze the real suite once; these tests vary lifecycle and storage,
        # not the catalog parser. No emulator, subprocess or provider runs.
        if CompactBatchTests._frozen is None:
            CompactBatchTests._frozen = batch.build_plan(batch.parser().parse_args(
                ["--save-details", "--task-id-space", "legacy"] + self.base + list(extra)))
        plan, contexts = deepcopy(CompactBatchTests._frozen)
        old, new = plan["directory"], str(self.root / "batch")
        def relocate(value):
            if isinstance(value, dict):
                return {k: relocate(v) for k, v in value.items()}
            if isinstance(value, list):
                return [relocate(v) for v in value]
            if isinstance(value, str) and (value == old or value.startswith(old + "/")):
                return new + value[len(old):]
            return value
        plan = relocate(plan)
        plan["batch_id"] = "offline-compact-" + uuid.uuid4().hex
        batch.configure_retention(plan, save_details="--save-details" in self.base)
        return plan, contexts
    execute = env_tests.EnvironmentBatchTests.execute

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.baseline = baseline_file(self.root)
        self.base = ["--device", "emulator-5998", "--output-dir", str(self.root / "batch"),
                     "--environment-baseline", str(self.baseline)]
        self.journal = self.root / "journal.json"
        self.manager = None
        self.backend = None
        self.work = []
        original = batch.configure_retention
        def configure(plan, **kwargs):
            original(plan, **kwargs)
            if "work_directory" in plan:
                self.work.append(Path(plan["work_directory"]))
        guard = patch.object(batch, "configure_retention", side_effect=configure)
        guard.start(); self.addCleanup(guard.stop)
        guard = patch.object(batch.subprocess, "Popen", side_effect=AssertionError("No live processes"))
        guard.start(); self.addCleanup(guard.stop)
        self.addCleanup(lambda: [shutil.rmtree(path, ignore_errors=True) for path in self.work])

    def factory(self, environment, events):
        self.backend = FakeBackend(environment["baseline"], self.journal)
        self.manager = EnvironmentManager(environment["baseline"], backend=self.backend, journal_path=self.journal)
        return self.manager

    def test_four_trials_publish_only_five_files_then_new_batch_restores(self):
        code, summary, manager, _, plan = self.execute(manager_factory=self.factory)
        self.assertEqual(code, 0, summary.get("error"))
        target = Path(plan["directory"])
        self.assertEqual({path.name for path in target.iterdir()}, set(retention.FILES))
        self.assertFalse(Path(plan["work_directory"]).exists())
        stored_plan = json.loads((target / "plan.json").read_text())
        stored_summary = json.loads((target / "summary.json").read_text())
        self.assertEqual(summarize(plan, summary), summarize(stored_plan, stored_summary))
        self.assertTrue(all(item["timings"]["total_seconds"] >= 0 for item in stored_summary["trials"]))
        self.assertNotIn("result_seal", stored_summary["trials"][-1]["environment"])
        self.assertIn("compact_result", manager.state["trial"])
        restarted = EnvironmentManager(manager.manifest, backend=self.backend, journal_path=self.journal)
        receipt = restarted.restore(self.root / "new-batch", reason="next_batch", verification_level="light")
        self.assertTrue(receipt["passed"], receipt)

    def test_failed_preparation_is_compacted_and_remaining_trials_continue(self):
        code, summary, _, _, plan = self.execute(manager_factory=self.factory, prepare_failed_receipt=True)
        self.assertEqual(code, 1, summary.get("error"))
        self.assertEqual(summary["status"], "COMPLETE_WITH_ERRORS")
        self.assertEqual(summary["trials"][0]["status"], "FAILED")
        self.assertTrue(all(item["status"] == "COMPLETE" for item in summary["trials"][1:]))
        self.assertFalse(Path(plan["work_directory"]).exists())
        metrics = json.loads((Path(plan["directory"]) / "metrics.json").read_text())
        self.assertEqual(metrics["by_mode"]["no_takeover"]["counts"]["scorable"], 1)

    def test_failed_compact_transition_keeps_raw_and_stops_next_restore(self):
        def factory(environment, events):
            manager = self.factory(environment, events)
            manager.compact_result = lambda value: (_ for _ in ()).throw(OSError("disk full"))
            return manager
        code, summary, manager, _, plan = self.execute(manager_factory=factory)
        self.assertEqual(code, 2)
        self.assertEqual(len(self.backend.calls), 1)
        self.assertTrue((Path(plan["work_directory"]) / plan["trials"][0]["id"]).exists())
        self.assertIn("result_seal", manager.state["trial"])
        self.assertNotIn("compact_result", manager.state["trial"])
        self.assertIn("run", summary["trials"][0])

    def test_details_opt_in_preserves_original_layout(self):
        self.base.append("--save-details")
        code, _, _, _, plan = self.execute(manager_factory=self.factory)
        self.assertEqual(code, 0)
        self.assertNotIn("work_directory", plan)
        self.assertTrue((Path(plan["directory"]) / plan["trials"][0]["id"]).is_dir())
        self.assertTrue((Path(plan["directory"]) / "events.jsonl").is_file())

    def test_interrupt_preserves_raw_but_next_fresh_manager_can_recover(self):
        code, summary, manager, _, plan = self.execute(manager_factory=self.factory,
                                                       prepare_error=KeyboardInterrupt())
        self.assertEqual(code, 2)
        self.assertTrue(Path(plan["work_directory"]).exists())
        self.assertTrue((Path(plan["work_directory"]) / plan["trials"][0]["id"]).exists())
        self.assertNotIn("compact_result", manager.state["trial"])
        restarted = EnvironmentManager(manager.manifest, backend=self.backend, journal_path=self.journal)
        self.assertTrue(restarted.restore(self.root / "recover-interrupt", reason="test", verification_level="light")["passed"])

    def test_non_snapshot_compact_reclaims_telemetry_but_preserves_owner_map(self):
        real_plan = self.plan
        def ownership_plan(*args):
            plan, contexts = real_plan("--tasks", "2001", "2002")
            plan.pop("environment")
            plan["task_error_policy"] = "stop"
            for trial in plan["trials"]:
                trial.pop("environment")
                trial["stages"].pop("environment_restore_before")
                stage = deepcopy(trial["stages"]["prepare"])
                stage["lifecycle"]["phase"] = "cleanup"
                stage["output"] = stage["output"].replace("/prepare/", "/cleanup/")
                trial["stages"]["cleanup"] = stage
            return plan, contexts
        self.fake_adapter = lambda: multi_tests.MultiLifecycleTests.fake_adapter(self)
        with patch.object(self, "plan", side_effect=ownership_plan), patch.object(batch, "verify_sources"):
            code, summary, _, plan = multi_tests.MultiLifecycleTests.execute_multi(self)
        self.assertEqual(code, 0, summary.get("error"))
        self.assertEqual({p.name for p in Path(plan["directory"]).iterdir()}, set(retention.FILES))
        owner_map = batch.ROOT / ".runtime/fixture-manifests" / (plan["batch_id"] + ".json")
        self.addCleanup(owner_map.unlink, missing_ok=True)
        owners = json.loads(owner_map.read_text())
        self.assertTrue(owners)
        self.assertTrue(all(Path(p).is_file() for p in owners.values()))
        remaining = [p for p in Path(plan["work_directory"]).rglob("*") if p.is_file()]
        self.assertTrue(all(p.name in {"owner.json", "events.jsonl"} for p in remaining), remaining)


class RetentionTests(unittest.TestCase):
    def test_full_metadata_and_null_diagnostics_survive_without_paths(self):
        agent = {"name": "qwen", "model": "qwen3.8-flash", "adapter_version": 4}
        plan = {"batch_id": "test", "trials": [{"id": "one", "task_id": 2001, "instance_id": 2,
                 "app": "clock", "mode": "no_takeover", "agent": "qwen", "repetition": 1,
                 "instance": {"template_id": "clock_create", "parameters_sha256": "abc"},
                 "stages": {"run": {"argv": ["python", "secret-not-configured"]}}},
                {"id": "not-run", "task_id": 2002, "app": "contacts", "mode": "no_takeover"}]}
        summary = {"status": "STOPPED", "trials": [{"id": "one", "status": "FAILED", "phase": "run",
            "diagnostic_verified": True, "run_error": {"agent": agent, "scope": "agent_evaluation",
            "termination_reason": "agent_error", "evaluation_status": "not_evaluated", "task_success": None,
            "error": {"type": "ConnectionError", "message": "offline error"}, "result": "/raw/result.json"},
            "stages": {"run": {"status": "FAILED", "seconds": 3, "argv": ["unused"], "result": "/raw/path"}}}]}
        with tempfile.TemporaryDirectory() as directory:
            retention.publish_compact(directory, plan, summary)
            p, s = (json.loads((Path(directory) / name).read_text()) for name in ("plan.json", "summary.json"))
            expected = summarize(plan, summary)
            expected["result_retention"] = "compact"
            self.assertEqual(expected, summarize(p, s))
            self.assertEqual(s["trials"][0]["run_error"]["agent"], agent)
            self.assertNotIn("/raw/", json.dumps(s))
            self.assertNotIn("argv", json.dumps(p))
            self.assertEqual(len(p["trials"]), 2)

    def test_cleanup_cannot_remove_root_or_follow_link(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            outside = root / "outside"; outside.mkdir()
            work = root / "work"; work.mkdir()
            linked = work / "link"; linked.symlink_to(outside, target_is_directory=True)
            for target in (work, outside, linked, linked / "child"):
                with self.subTest(target=target), self.assertRaises(ValueError):
                    retention.remove_work_directory(target, work)
            self.assertTrue(outside.is_dir())

    def test_only_live_ownership_record_remains_after_pruning(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            trial = work / "trial"; trial.mkdir()
            owner = trial / "owner.json"; owner.write_text('{"owned_id": 1}')
            (trial / "screenshot.png").write_bytes(b"raw")
            keep = retention.retained_owner_files({"2001": str(owner)}, work)
            retention.prune_work_directory(trial, work, keep)
            self.assertEqual(list(trial.iterdir()), [owner])
            retention.prune_work_directory(trial, work)
            self.assertFalse(trial.exists())

    def test_metric_parity_failure_does_not_publish(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "results"
            with patch("resumebench.batch.reporting.summarize", side_effect=[{"a": 1}, {"a": 2}]), self.assertRaises(ValueError):
                retention.publish_compact(target, {}, {})
            self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main()

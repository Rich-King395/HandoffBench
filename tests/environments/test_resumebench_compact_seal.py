"""Compact seals retain a durable score before disposable trial evidence is removed."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from resumebench.batch.retention import compact_trial
from resumebench.environments import journal
from resumebench.environments.manager import (
    COMPACT_SEAL_SCOPE, EnvironmentError, EnvironmentManager, MAX_COMPACT_RESULT_BYTES,
)
from tests.environments.test_resumebench_environment_manager import FakeBackend


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":"), allow_nan=False).encode()).hexdigest()


class CompactSealTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.manifest = {"baseline_id": "compact-baseline", "device_serial": "offline-device"}
        self.journal_path = self.root / "host/device.json"
        self.backend = FakeBackend(self.manifest, self.journal_path)
        self.manager = self.new_manager()
        self.restores = 0

    def new_manager(self):
        return EnvironmentManager(self.manifest, backend=self.backend, journal_path=self.journal_path)

    def restore(self, manager=None):
        self.restores += 1
        return (manager or self.manager).restore(self.root / f"restore-{self.restores}", reason="offline-compact")

    def running(self, trial_id="trial-1", manager=None):
        manager = manager or self.manager
        self.assertTrue(self.restore(manager)["passed"])
        directory = self.root / trial_id
        directory.mkdir()
        binding = manager.begin_trial(trial_id, directory=directory)
        owner = directory / "owner.json"
        owner.write_text('{"owned":true}')
        manager.mark_prepared(owner)
        manager.mark_running()
        (directory / "raw.log").write_text("Disposable history")
        return directory, binding

    def sealed(self):
        directory, binding = self.running()
        original = {
            "id": binding["trial_id"], "task_id": 101, "instance_id": 1,
            "app": "clock", "mode": "no_takeover", "status": "RUNNING", "phase": "run",
            "diagnostic_verified": True,
            "run": {"passed": False, "task_success": False, "recovery_success": None,
                    "evaluation_status": "ok", "termination_reason": "budget_exhausted",
                    "counts": {"decisions": 20}, "seconds": 7.0, "result": str(directory / "run.json")},
            "stages": {"run": {"status": "COLLECTED", "seconds": 8.0,
                               "returncode": 1, "argv": ["--output", str(directory)]}},
            "environment": {"baseline_id": binding["baseline_id"], "generation": binding["generation"],
                            "binding": binding, "resets": []},
        }
        full_seal = self.manager.seal_result(original)
        terminal = deepcopy(original)
        terminal.update(status="COMPLETE", started_at="start", finished_at="finish", timings={"total_seconds": 9.0})
        terminal["environment"].update(result_saved=True, restore_deferred=True, result_seal=full_seal)
        return directory, binding, full_seal, compact_trial(terminal)

    def test_compact_then_remove_raw_then_fresh_manager_restores_and_runs_next_batch(self):
        directory, binding, full, result = self.sealed()
        calls = list(self.backend.calls)
        receipt = self.manager.compact_result(result)
        self.assertEqual(self.backend.calls, calls)
        self.assertEqual(set(receipt), {"schema_version", "scope", "binding", "sha256", "storage"})
        self.assertEqual(receipt["scope"], COMPACT_SEAL_SCOPE)
        self.assertEqual(receipt["binding"], binding)
        self.assertEqual(receipt["storage"], "environment_host_journal")
        trial = self.manager.state["trial"]
        self.assertEqual(receipt["sha256"], fingerprint(trial["compact_result"]))
        self.assertEqual(trial["compact_result"]["result"], result)
        self.assertEqual(trial["compact_result"]["source_seal_sha256"],
                         hashlib.sha256(Path(full["path"]).read_bytes()).hexdigest())
        self.assertNotIn(str(directory), json.dumps(trial))
        self.assertTrue(Path(full["path"]).exists())
        shutil.rmtree(directory)
        restarted = self.new_manager()
        self.assertEqual(restarted.compact_result(result), receipt)
        self.assertTrue(self.restore(restarted)["passed"])
        self.assertEqual(restarted.state["previous_trial"]["compact_result"]["result"], result)
        self.assertNotEqual(restarted.generation, binding["generation"])
        second = self.root / "next-batch-trial"
        second.mkdir()
        restarted.begin_trial("next-batch-trial", directory=second)
        restarted.seal_result({"task_success": True})
        restarted.compact_result({"task_success": True})
        shutil.rmtree(second)
        self.assertTrue(self.restore(self.new_manager())["passed"])
        # Each restore replaces the prior slot rather than appending history.
        encoded = self.journal_path.read_text()
        self.assertNotIn('"trial-1"', encoded)
        self.assertLess(len(encoded), MAX_COMPACT_RESULT_BYTES)

    def test_corrupt_compact_score_blocks_restore_before_device_mutation(self):
        directory, _, _, result = self.sealed()
        self.manager.compact_result(result)
        shutil.rmtree(directory)
        state = journal.read_json(self.journal_path)
        state["trial"]["compact_result"]["result"]["run"]["task_success"] = True
        journal.atomic_write_json(self.journal_path, state)
        before = list(self.backend.calls)
        receipt = self.restore(self.new_manager())
        self.assertFalse(receipt["passed"])
        self.assertEqual(self.backend.calls, before)
        self.assertIn("changed", receipt["error"]["message"])

    def test_wrong_binding_is_rejected_even_with_recomputed_digest(self):
        _, _, _, result = self.sealed()
        self.manager.compact_result(result)
        pristine = journal.read_json(self.journal_path)
        for key in ("trial_id", "generation", "baseline_id", "device_serial"):
            with self.subTest(key=key):
                state = deepcopy(pristine)
                state["trial"]["compact_result"]["binding"][key] = "another"
                state["trial"]["compact_result_sha256"] = fingerprint(state["trial"]["compact_result"])
                journal.atomic_write_json(self.journal_path, state)
                restarted = self.new_manager()
                with self.assertRaisesRegex(EnvironmentError, "another trial/generation"):
                    restarted._verify_seal(restarted.state)

    def test_compact_score_identity_must_agree_with_its_binding(self):
        _, _, _, result = self.sealed()
        self.manager.compact_result(result)
        state = journal.read_json(self.journal_path)
        state["trial"]["compact_result"]["result"]["id"] = "another-trial"
        state["trial"]["compact_result_sha256"] = fingerprint(state["trial"]["compact_result"])
        journal.atomic_write_json(self.journal_path, state)
        with self.assertRaisesRegex(EnvironmentError, "another trial"):
            self.manager._verify_seal(self.manager.state)

    def test_raw_seal_and_every_evidence_file_are_verified_before_compacting(self):
        directory, _, full, result = self.sealed()
        before = self.journal_path.read_bytes()
        for path in (directory / "raw.log", Path(full["path"])):
            with self.subTest(path=path.name):
                content = path.read_bytes()
                path.write_text("changed")
                with self.assertRaises(EnvironmentError):
                    self.manager.compact_result(result)
                self.assertEqual(self.journal_path.read_bytes(), before)
                path.write_bytes(content)

    def test_unsealed_or_uncommitted_trial_cannot_be_compacted(self):
        self.running()
        result = {"task_success": False}
        with self.assertRaisesRegex(EnvironmentError, "durably sealed"):
            self.manager.compact_result(result)
        with patch.object(self.manager.journal, "write", side_effect=journal.JournalError("disk full")):
            with self.assertRaises(journal.JournalError):
                self.manager.seal_result(result)
        with self.assertRaisesRegex(EnvironmentError, "durably sealed"):
            self.new_manager().compact_result(result)
        self.assertFalse(self.manager.state["trial"]["result_saved"])

    def test_failed_journal_replacement_preserves_verifiable_full_seal(self):
        _, _, full, result = self.sealed()
        before = self.journal_path.read_bytes()
        with patch.object(journal.os, "replace", side_effect=OSError("disk full")):
            with self.assertRaises(journal.JournalError):
                self.manager.compact_result(result)
        self.assertEqual(self.journal_path.read_bytes(), before)
        restarted = self.new_manager()
        self.assertEqual(restarted._verify_seal(restarted.state), full)
        self.assertTrue(self.restore(restarted)["passed"])

    def test_failed_directory_sync_keeps_raw_evidence_and_allows_durable_retry(self):
        directory, _, full, result = self.sealed()
        original = Path(full["path"]).read_bytes()
        with patch.object(journal, "_sync_directory", side_effect=OSError("sync failed")):
            with self.assertRaises(journal.JournalError):
                self.manager.compact_result(result)
        self.assertEqual(Path(full["path"]).read_bytes(), original)
        self.assertTrue((directory / "raw.log").exists())
        restarted = self.new_manager()
        receipt = restarted.compact_result(result)
        self.assertEqual(receipt["sha256"], fingerprint(restarted.state["trial"]["compact_result"]))
        shutil.rmtree(directory)
        self.assertTrue(self.restore(self.new_manager())["passed"])

    def test_changed_score_identity_or_diagnostic_cannot_replace_original_seal(self):
        _, _, full, result = self.sealed()
        candidates = []
        for field, value in (("id", "wrong"), ("task_id", 102), ("diagnostic_verified", False)):
            candidate = deepcopy(result)
            candidate[field] = value
            candidates.append(candidate)
        for field, value in (("task_success", True), ("task_success", 0), ("counts", {"decisions": 1})):
            candidate = deepcopy(result)
            candidate["run"][field] = value
            candidates.append(candidate)
        candidate = deepcopy(result)
        candidate["environment"]["generation"] = "wrong"
        candidates.append(candidate)
        for candidate in candidates:
            with self.subTest(candidate=candidate):
                with self.assertRaises(EnvironmentError):
                    self.manager.compact_result(candidate)
                self.assertEqual(self.manager._verify_seal(self.manager.state), full)

    def test_error_record_stays_immutable_without_inferred_score(self):
        _, binding = self.running()
        original = {"id": binding["trial_id"], "status": "FAILED", "failed_phase": "run",
                    "error": {"type": "DeviceError", "message": "offline"},
                    "run_error": {"evaluation_status": "error", "counts": {"decisions": 2},
                                  "error": {"type": "DeviceError", "message": "offline"}}}
        self.manager.seal_result(original)
        result = compact_trial({**original, "error_disposition": "skip_trial"})
        changed = deepcopy(result)
        changed["run_error"]["error"]["message"] = "different"
        with self.assertRaises(EnvironmentError):
            self.manager.compact_result(changed)
        first = self.manager.compact_result(result)
        self.assertNotIn("task_success", self.manager.state["trial"]["compact_result"]["result"])
        self.assertEqual(self.new_manager().compact_result(result), first)
        with self.assertRaises(EnvironmentError):
            self.manager.compact_result(changed)

    def test_record_limit_never_truncates_or_replaces_original_result(self):
        self.running()
        result = {"task_success": None, "error": {"message": "x" * MAX_COMPACT_RESULT_BYTES}}
        full = self.manager.seal_result(result)
        with self.assertRaisesRegex(EnvironmentError, "64 KiB"):
            self.manager.compact_result(result)
        self.assertEqual(self.manager._verify_seal(self.manager.state), full)


if __name__ == "__main__":
    unittest.main()

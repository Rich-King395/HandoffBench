"""Environment journal boundaries with a fake backend; no devices or model API."""
from copy import deepcopy
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch

from resumebench.environments import journal
from resumebench.environments.manager import EnvironmentManager, EnvironmentError


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / "journal.json"

    def test_atomic_order_sync_file_before_replace_then_directory(self):
        events = []
        original_sync, original_replace = os.fsync, os.replace
        def sync(fd):
            events.append("file_sync" if stat.S_ISREG(os.fstat(fd).st_mode) else "directory_sync")
            return original_sync(fd)
        def replace(source, target):
            self.assertEqual(journal.read_json(source), {"dirty": True})
            events.append("replace")
            return original_replace(source, target)
        with patch.object(journal.os, "fsync", side_effect=sync), patch.object(journal.os, "replace", side_effect=replace):
            journal.atomic_write_json(self.path, {"dirty": True})
        self.assertEqual(events, ["file_sync", "replace", "directory_sync"])
        self.assertEqual(journal.read_json(self.path), {"dirty": True})

    def test_replace_failure_preserves_previous_record_and_removes_temporary(self):
        journal.atomic_write_json(self.path, {"old": True})
        with patch.object(journal.os, "replace", side_effect=OSError("disk error")), self.assertRaises(journal.JournalError):
            journal.atomic_write_json(self.path, {"dirty": True})
        self.assertEqual(journal.read_json(self.path), {"old": True})
        self.assertEqual(list(self.root.glob("*.tmp")), [])

    def test_first_sync_failure_never_replaces_previous_record(self):
        journal.atomic_write_json(self.path, {"old": True})
        with patch.object(journal.os, "fsync", side_effect=OSError("disk error")), self.assertRaises(journal.JournalError):
            journal.atomic_write_json(self.path, {"dirty": True})
        self.assertEqual(journal.read_json(self.path), {"old": True})

    def test_invalid_json_never_means_missing_or_clean(self):
        for raw in ('', '[]', '{"dirty": true, "dirty": false}', '{"x":NaN}', '{"x":'):
            with self.subTest(raw=raw):
                self.path.write_text(raw)
                with self.assertRaises(journal.JournalError):
                    journal.read_json(self.path, missing_ok=True)

    def test_symbolic_link_is_not_read_or_replaced(self):
        real = self.root / "original.json"
        real.write_text('{"old":true}')
        self.path.symlink_to(real)
        with self.assertRaises(journal.JournalError):
            journal.read_json(self.path)
        with self.assertRaises(journal.JournalError):
            journal.atomic_write_json(self.path, {"new": True})
        self.assertEqual(json.loads(real.read_text()), {"old": True})

    def test_new_parent_directories_are_persisted_and_bad_values_refused(self):
        path = self.root / "new/nested/state.json"
        journal.atomic_write_json(path, {"unicode": "接管"})
        self.assertEqual(journal.read_json(path), {"unicode": "接管"})
        for value in ([], {"nan": float("nan")}, {"not_json": object()}):
            with self.subTest(value=value), self.assertRaises(journal.JournalError):
                journal.atomic_write_json(path, value)
        self.assertIsNone(journal.read_json(self.root / "absent", missing_ok=True))


class FakeBackend:
    def __init__(self, manifest, journal_path):
        self.manifest = manifest
        self.journal_path = journal_path
        self.calls = []
        self.restore_error = None
        self.capture_error = None
        self.receipt_override = {}
        self.on_restore = None

    def restore(self, output, *, verification_level="full"):
        state = journal.read_json(self.journal_path)
        if not state["needs_recovery"] or state["phase"] != "RESTORING":
            raise AssertionError("Device mutation preceded a durable dirty restoration journal")
        if state.get("trial") and not state["trial"]["result_saved"]:
            raise AssertionError("Device restore would erase an unsealed trial")
        self.calls.append(("restore", str(output)))
        if self.on_restore:
            self.on_restore(state)
        if self.restore_error:
            raise self.restore_error
        return {"passed": True, "status": "ok", "scope": "whole_emulator_baseline",
                "baseline_id": self.manifest["baseline_id"], "device_serial": self.manifest["device_serial"],
                "verification_level": verification_level,
                "verification": {"passed": True, "scope": "emulator_runtime_ready" if verification_level == "light" else "pilot_public_baseline"},
                **self.receipt_override}

    def capture_evidence(self, output):
        self.calls.append(("capture", str(output)))
        if self.capture_error:
            raise self.capture_error
        output = Path(output)
        output.mkdir(parents=True)
        (output / "screen.txt").write_text("Fake interrupted terminal observation; no device contacted")
        return {"passed": True, "status": "ok", "directory": str(output)}


class ManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.manifest = {"baseline_id": "test-baseline-v1", "device_serial": "emulator-test", "app_versions": {"clock": "6.2.1"}}
        self.journal_path = self.root / "host/journal.json"
        self.backend = FakeBackend(self.manifest, self.journal_path)
        self.manager = self.new_manager()
        self.count = 0

    def new_manager(self):
        return EnvironmentManager(self.manifest, backend=self.backend, journal_path=self.journal_path)

    def restore(self, manager=None, *, verification_level="full"):
        self.count += 1
        return (manager or self.manager).restore(self.root / f"restore-{self.count}", reason="offline-test",
                                                verification_level=verification_level)

    def begin(self):
        self.assertTrue(self.restore()["passed"])
        directory = self.root / "trial-1"
        directory.mkdir()
        binding = self.manager.begin_trial("trial-1", directory=directory)
        return directory, binding

    def running(self):
        directory, binding = self.begin()
        owner = directory / "original-owner.json"
        journal.atomic_write_json(owner, {"object_id": 123, "owned": True})
        fixture = self.manager.mark_prepared(owner)
        self.manager.mark_running()
        return directory, binding, fixture

    def test_restore_marks_dirty_before_backend_and_verifies_new_generation(self):
        self.assertFalse(self.journal_path.exists())
        receipt = self.restore()
        self.assertTrue(receipt["passed"])
        self.assertEqual(receipt["scope"], "environment_reset")
        self.assertFalse(receipt["needs_recovery"])
        self.assertEqual(self.manager.state["phase"], "BASELINE_VERIFIED")
        self.assertEqual(self.manager.generation, receipt["generation"])
        self.assertEqual(json.loads(Path(receipt["result_path"]).read_text()), receipt)

    def test_light_boundary_can_run_seal_and_restore_with_a_new_generation(self):
        first = self.restore(verification_level="light")
        self.assertTrue(first["passed"])
        self.assertEqual(first["verification_level"], "light")
        self.assertEqual(first["backend"]["verification_level"], "light")
        self.assertEqual(self.manager.state["phase"], "BASELINE_READY")
        self.assertEqual(self.manager.state["verification_level"], "light")
        directory = self.root / "light-trial"
        directory.mkdir()
        self.manager.begin_trial("light-trial", directory=directory)
        owner = directory / "owner.json"
        owner.write_text('{"owned":1}')
        binding = self.manager.mark_prepared(owner)
        self.manager.mark_running()
        saved = self.manager.seal_result({"task_success": False, "decisions": 20})
        state = self.manager.state
        self.assertEqual(state["phase"], "RESULT_SAVED")
        self.assertTrue(state["needs_recovery"])
        self.assertEqual(state["generation"], first["generation"])
        with self.assertRaises(EnvironmentError):
            self.manager.begin_trial("without-restore", directory=self.root / "bad")
        second = self.restore(verification_level="light")
        self.assertTrue(second["passed"])
        self.assertNotEqual(second["generation"], first["generation"])
        self.assertFalse(self.manager.state["needs_recovery"])
        self.assertEqual(journal.read_json(saved["path"])["result"], {"task_success": False, "decisions": 20})
        self.manager.begin_trial("next", directory=self.root / "next")
        new_owner = self.root / "next-owner.json"; new_owner.write_text('{"owned":1}')
        self.manager.mark_prepared(new_owner)
        with self.assertRaises(EnvironmentError):
            self.manager.assert_manifest(binding)

    def test_light_clean_journal_does_not_allow_another_controller_to_begin(self):
        self.restore(verification_level="light")
        restarted = self.new_manager()
        self.assertEqual(restarted.state["phase"], "BASELINE_READY")
        with self.assertRaises(EnvironmentError):
            restarted.begin_trial("trial", directory=self.root / "trial")
        self.assertTrue(self.restore(restarted, verification_level="light")["passed"])
        restarted.begin_trial("trial", directory=self.root / "trial")

    def test_light_restore_preserves_interrupted_and_sealed_evidence_protection(self):
        directory, _, _ = self.running()
        (directory / "partial.log").write_text("partial observation")
        first = self.restore(self.new_manager(), verification_level="light")
        self.assertTrue(first["passed"])
        seal = journal.read_json(first["interrupted_seal"])
        self.assertEqual(seal["result"]["status"], "interrupted")
        self.assertIsNone(seal["result"]["task_success"])
        self.restore(verification_level="light")
        self.manager.begin_trial("protected-trial", directory=self.root / "protected-trial")
        protected = self.root / "protected.json"; protected.write_text('{"score":false}')
        self.manager.seal_result({"task_success": False}, evidence_paths=(protected,))
        protected.write_text('{"score":true}')
        calls = len(self.backend.calls)
        failed = self.restore(verification_level="light")
        self.assertFalse(failed["passed"])
        self.assertEqual(len(self.backend.calls), calls)
        self.assertTrue(self.manager.state["needs_recovery"])

    def test_light_backend_scope_or_level_mismatch_never_publishes_clean(self):
        for changes in ({"verification_level": "full"}, {"verification_level": None},
                        {"verification": {"scope": "catalog_public_baseline", "passed": True}},
                        {"verification": {"scope": "emulator_runtime_ready", "passed": False}},
                        {"verification": None}):
            with self.subTest(changes=changes):
                self.backend.receipt_override = changes
                result = self.restore(verification_level="light")
                self.assertFalse(result["passed"])
                self.assertEqual(result["verification_level"], "light")
                self.assertIsNone(self.manager.generation)
                self.assertTrue(self.manager.state["needs_recovery"])

    def test_invalid_verification_level_fails_before_journal_or_backend(self):
        for value in (None, "LIGHT", "business", True, []):
            with self.subTest(level=value), self.assertRaises(EnvironmentError):
                self.restore(verification_level=value)
        self.assertEqual(self.backend.calls, [])
        self.assertFalse(self.journal_path.exists())

    def test_phase_must_match_explicit_level_but_legacy_full_journal_is_readable(self):
        self.restore()
        original = journal.read_json(self.journal_path)
        legacy = deepcopy(original); legacy.pop("verification_level")
        journal.atomic_write_json(self.journal_path, legacy)
        self.assertEqual(self.new_manager().state["phase"], "BASELINE_VERIFIED")
        for changes in ({"phase": "BASELINE_READY"}, {"verification_level": "light"},
                        {"verification_level": "unknown"}, {"verification_level": []},
                        {"phase": "RESULT_SAVED"}):
            with self.subTest(changes=changes):
                journal.atomic_write_json(self.journal_path, {**legacy, **changes})
                with self.assertRaises(EnvironmentError):
                    self.new_manager()

    def test_default_full_restore_replaces_light_boundary_and_retains_full_semantics(self):
        first = self.restore(verification_level="light")
        second = self.restore()
        self.assertTrue(second["passed"])
        self.assertEqual(second["verification_level"], "full")
        self.assertEqual(self.manager.state["phase"], "BASELINE_VERIFIED")
        self.assertNotEqual(second["generation"], first["generation"])

    def test_trial_cannot_begin_without_this_controller_restore(self):
        with self.assertRaises(EnvironmentError):
            self.manager.begin_trial("trial", directory=self.root / "trial")
        self.restore()
        restarted = self.new_manager()
        with self.assertRaises(EnvironmentError):
            restarted.begin_trial("trial", directory=self.root / "trial")
        self.assertTrue(self.restore(restarted)["passed"])
        restarted.begin_trial("trial", directory=self.root / "trial")
        self.assertTrue(journal.read_json(self.journal_path)["needs_recovery"])

    def test_dirty_intent_is_durable_before_prepare_can_execute(self):
        directory, binding = self.begin()
        state = journal.read_json(self.journal_path)
        self.assertEqual(state["phase"], "PREPARING")
        self.assertTrue(state["needs_recovery"])
        self.assertEqual(state["trial"]["directory"], str(directory))
        self.assertEqual(state["generation"], binding["generation"])

    def test_prepared_binding_is_separate_and_does_not_modify_original_manifest(self):
        directory, _, binding = self.running()
        self.assertEqual(json.loads((directory / "original-owner.json").read_text()), {"object_id": 123, "owned": True})
        self.assertEqual(self.manager.assert_manifest(binding), binding)
        self.assertEqual(binding["generation"], self.manager.generation)
        self.assertEqual(self.manager.state["phase"], "RUNNING")
        self.assertTrue(self.manager.state["needs_recovery"])

    def test_missing_or_changed_ownership_is_rejected_before_running(self):
        directory, _ = self.begin()
        with self.assertRaises(EnvironmentError):
            self.manager.mark_prepared(None)
        owner = directory / "owner.json"
        owner.write_text('{"id":1}')
        self.manager.mark_prepared(owner)
        owner.write_text('{"id":2}')
        with self.assertRaises(EnvironmentError):
            self.manager.mark_running()
        self.assertEqual(self.manager.state["phase"], "READY")

    def test_score_is_frozen_before_restore_and_original_failure_retained(self):
        directory, binding, _ = self.running()
        result_file = directory / "run/result.json"
        journal.atomic_write_json(result_file, {"task_success": False, "termination_reason": "budget_exhausted"})
        result = {"task_success": False, "termination_reason": "budget_exhausted", "decisions": 20}
        sealed = self.manager.seal_result(result, evidence_paths=(result_file.parent,))
        self.assertTrue(self.manager.state["needs_recovery"])
        receipt = self.restore()
        self.assertTrue(receipt["passed"])
        self.assertNotEqual(receipt["generation"], binding["generation"])
        self.assertEqual(json.loads(Path(sealed["path"]).read_text())["result"], result)
        self.assertFalse(self.manager.state["needs_recovery"])

    def test_old_generation_and_previous_trial_bindings_are_not_reused(self):
        directory, _, fixture = self.running()
        self.manager.seal_result({"task_success": True})
        self.restore()
        self.manager.begin_trial("trial-2", directory=self.root / "trial-2")
        new_owner = self.root / "new-owner.json"
        new_owner.write_text('{"id":123}')  # Same numeric DB ID does not establish ownership.
        new_binding = self.manager.mark_prepared(new_owner)
        self.assertNotEqual(new_binding["generation"], fixture["generation"])
        with self.assertRaises(EnvironmentError):
            self.manager.assert_manifest(fixture)
        self.manager.assert_manifest(new_binding)

    def test_sealed_score_cannot_be_overwritten(self):
        self.running()
        self.manager.seal_result({"task_success": False})
        with self.assertRaises(EnvironmentError):
            self.manager.seal_result({"task_success": True})
        self.assertFalse(self.manager.seal_result({"task_success": False})["result"]["task_success"])

    def test_modified_sealed_evidence_blocks_backend_restore(self):
        directory, _, _ = self.running()
        file = directory / "run.json"
        file.write_text('{"result":false}')
        self.manager.seal_result({"task_success": False}, evidence_paths=(file,))
        file.write_text('{"result":true}')
        before = len(self.backend.calls)
        report = self.restore()
        self.assertFalse(report["passed"])
        self.assertEqual(len(self.backend.calls), before)
        self.assertTrue(self.manager.state["needs_recovery"])

    def test_restart_after_unsealed_run_records_interruption_and_capture_before_restore(self):
        directory, _, _ = self.running()
        (directory / "run.log").write_text("Partial model history already on host")
        restarted = self.new_manager()
        start = len(self.backend.calls)
        receipt = self.restore(restarted)
        self.assertTrue(receipt["passed"])
        self.assertEqual([kind for kind, _ in self.backend.calls[start:]], ["capture", "restore"])
        seal = json.loads(Path(receipt["interrupted_seal"]).read_text())
        self.assertEqual(seal["result"]["status"], "interrupted")
        self.assertIsNone(seal["result"]["task_success"])
        self.assertTrue(any(item["path"].endswith("run.log") for item in seal["evidence"]))

    def test_restart_after_prepare_interruption_also_captures_and_restores(self):
        directory, _ = self.begin()
        (directory / "partial-created.json").write_text('{"new_object_id":321}')
        receipt = self.restore(self.new_manager())
        self.assertTrue(receipt["passed"])
        seal = json.loads(Path(receipt["interrupted_seal"]).read_text())
        self.assertEqual(seal["result"]["previous_phase"], "PREPARING")

    def test_uncommitted_atomic_seal_is_recovered_without_losing_original_score(self):
        directory, _, _ = self.running()
        real_write = self.manager.journal.write
        def fail_result_commit(state):
            if state["phase"] == "RESULT_SAVED":
                raise journal.JournalError("Crash between seal replacement and journal update")
            return real_write(state)
        with patch.object(self.manager.journal, "write", side_effect=fail_result_commit), self.assertRaises(journal.JournalError):
            self.manager.seal_result({"task_success": True, "decisions": 7})
        self.assertFalse(journal.read_json(self.journal_path)["trial"]["result_saved"])
        receipt = self.restore(self.new_manager())
        self.assertTrue(receipt["passed"])
        seal = json.loads((directory / "environment/result-seal.json").read_text())
        self.assertEqual(seal["result"], {"task_success": True, "decisions": 7})
        self.assertFalse(any(kind == "capture" for kind, _ in self.backend.calls))

    def test_capture_io_failure_preserves_device_and_dirty_journal(self):
        self.running()
        self.backend.capture_error = OSError("host disk full")
        start = len(self.backend.calls)
        with self.assertRaises(OSError):
            self.restore(self.new_manager())
        self.assertEqual([kind for kind, _ in self.backend.calls[start:]], ["capture"])
        self.assertTrue(self.manager.state["needs_recovery"])

    def test_capture_unavailable_still_records_error_without_inferred_score(self):
        self.running()
        self.backend.capture_error = RuntimeError("device temporarily unavailable")
        receipt = self.restore(self.new_manager())
        self.assertTrue(receipt["passed"])
        seal = json.loads(Path(receipt["interrupted_seal"]).read_text())
        self.assertIsNone(seal["result"]["task_success"])
        self.assertEqual(seal["result"]["capture"]["status"], "error")

    def test_journal_write_failure_prevents_first_device_mutation(self):
        with patch.object(self.manager.journal, "write", side_effect=journal.JournalError("disk full")):
            with self.assertRaises(journal.JournalError):
                self.restore()
        self.assertEqual(self.backend.calls, [])

    def test_failure_to_seal_interruption_prevents_restore(self):
        self.running()
        original = journal.atomic_write_json
        def fail_seal(path, value):
            if str(path).endswith("result-seal.json"):
                raise journal.JournalError("Cannot persist terminal evidence")
            return original(path, value)
        start = len(self.backend.calls)
        with patch("resumebench.environments.manager.atomic_write_json", side_effect=fail_seal):
            with self.assertRaises(journal.JournalError):
                self.restore(self.new_manager())
        self.assertEqual([kind for kind, _ in self.backend.calls[start:]], ["capture"])
        self.assertTrue(self.manager.state["needs_recovery"])

    def test_backend_failure_retains_score_dirty_state_and_original_generation(self):
        _, binding, _ = self.running()
        self.manager.seal_result({"task_success": True})
        self.backend.restore_error = RuntimeError("snapshot unavailable")
        report = self.restore()
        self.assertFalse(report["passed"])
        self.assertEqual(report["generation"], binding["generation"])
        self.assertEqual(self.manager.state["phase"], "RESTORE_FAILED")
        self.assertTrue(self.manager.state["trial"]["result_saved"])
        self.backend.restore_error = None
        self.assertTrue(self.restore(self.new_manager())["passed"])

    def test_wrong_scope_or_identity_backend_cannot_publish_clean_state(self):
        for changes in ({"scope": "local_task_initial_state"}, {"device_serial": "other"},
                        {"baseline_id": "other"}, {"passed": False}, {"status": "partial"}):
            with self.subTest(changes=changes):
                self.backend.receipt_override = changes
                receipt = self.restore()
                self.assertFalse(receipt["passed"])
                self.assertTrue(self.manager.state["needs_recovery"])
                self.assertIsNone(self.manager.generation)

    def test_other_baseline_cannot_take_over_dirty_environment(self):
        self.begin()
        other = {**self.manifest, "baseline_id": "other"}
        before = self.journal_path.read_bytes()
        with self.assertRaises(EnvironmentError):
            EnvironmentManager(other, backend=FakeBackend(other, self.journal_path), journal_path=self.journal_path)
        self.assertEqual(self.journal_path.read_bytes(), before)

    def test_same_baseline_id_cannot_silently_change_configuration(self):
        self.restore()
        other = {**self.manifest, "app_versions": {"clock": "different"}}
        with self.assertRaises(EnvironmentError):
            EnvironmentManager(other, backend=self.backend, journal_path=self.journal_path)

    def test_clean_environment_allows_explicit_new_baseline_after_new_restore(self):
        self.restore()
        other = {**self.manifest, "baseline_id": "other-v2"}
        backend = FakeBackend(other, self.journal_path)
        manager = EnvironmentManager(other, backend=backend, journal_path=self.journal_path)
        with self.assertRaises(EnvironmentError):
            manager.begin_trial("trial", directory=self.root / "trial")
        result = manager.restore(self.root / "other-restore", reason="explicit baseline change")
        self.assertTrue(result["passed"])
        self.assertEqual(manager.state["baseline_id"], "other-v2")

    def test_process_death_during_restore_keeps_dirty_for_next_startup(self):
        class SimulatedHardKill(BaseException):
            pass
        self.backend.restore_error = SimulatedHardKill()
        with self.assertRaises(SimulatedHardKill):
            self.restore()
        self.assertEqual(journal.read_json(self.journal_path)["phase"], "RESTORING")
        self.assertTrue(journal.read_json(self.journal_path)["needs_recovery"])
        self.backend.restore_error = None
        self.assertTrue(self.restore(self.new_manager())["passed"])

    def test_result_publication_failure_after_backend_never_allows_next_trial(self):
        original = journal.atomic_write_json
        def fail_receipt(path, value):
            if str(path).endswith("result.json"):
                raise journal.JournalError("disk full after verified device restore")
            return original(path, value)
        with patch("resumebench.environments.manager.atomic_write_json", side_effect=fail_receipt), self.assertRaises(journal.JournalError):
            self.restore()
        self.assertTrue(self.manager.state["needs_recovery"])
        with self.assertRaises(EnvironmentError):
            self.manager.begin_trial("trial", directory=self.root / "trial")

    def test_dirty_record_with_missing_seal_never_restores_device(self):
        directory, _, _ = self.running()
        self.manager.seal_result({"task_success": True})
        (directory / "environment/result-seal.json").unlink()
        before = len(self.backend.calls)
        receipt = self.restore(self.new_manager())
        self.assertFalse(receipt["passed"])
        self.assertEqual(len(self.backend.calls), before)
        self.assertTrue(self.manager.state["needs_recovery"])


if __name__ == "__main__":
    unittest.main()

"""Retained-session replay receipts stay private, bound, and model-free."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from resumebench.batch import online
from scripts import run_resumebench_batch as batch


class Checker:
    config = {"checks": {"initial": {}, "entry": {}}}

    def check(self, name, state):
        return deepcopy(state[name])

    def required_evidence(self, names):
        return set()


class InSessionReplayVerificationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.path = self.directory / "run-id" / "result.json"
        self.path.parent.mkdir()
        private = self.path.parent / "private" / "replay-preparation"
        private.mkdir(parents=True)
        self.prep_path = private / "result.json"
        self.state_path = private / "final_state.json"
        self.receipt_path = private / "receipt.json"
        self.task = {"id": 2054, "app": online.PACKAGES["amazon"], "description": "Open the exact notebook",
                     "environment": {"app_version": "32.17.0.100"}, "preparation": {"initial_check": "initial"}}
        self.scenario = {"id": "scenario", "task_id": 2054, "entry_check": "entry"}
        suite = {"checks": Checker(), "scenario": self.scenario, "flow": {"steps": []}}
        self.context = {"task": self.task, "suite": suite, "suites": {"scenario": suite}, "device": "device-test"}
        budgets = {"task": 20, "prefix": 20, "resume": 20}
        self.trial = {"task_id": 2054, "mode": "replay", "scenario_id": "scenario", "agent": "qwen",
                      "budgets": budgets, "replay_preparation": "in_session"}
        self.config = {"task": self.task, "checks": suite["checks"].config, "mode": "takeover",
                       "scenario": self.scenario, "flow": suite["flow"], "budgets": budgets,
                       "budget_policy": batch.BUDGET_POLICY, "actual_environment": {"serial": "device-test"},
                       "metadata": {"scope": "takeover_replay_only", "agent": None}}
        self.report = {"task_id": 2054, "mode": "takeover", "scenario_id": "scenario", "run_id": self.path.parent.name,
                       "run_dir": str(self.path.parent), "budgets": budgets, "budget_policy": batch.BUDGET_POLICY,
                       "evaluation_status": "not_evaluated", "termination_reason": "takeover_replay_only",
                       "task_success": None, "recovery_success": None, "takeover_status": "VALID", "model_calls": 0,
                       "counts": {"decisions": {"task": 0, "prefix": 0, "resume": 0},
                                  "agent_gui_actions": 0, "takeover_actions": 1},
                       "preflight": {"passed": True, "initial_entry_check": {"status": "true"}},
                       "session_cleanup": {"status": "ok"}}
        self.prep = {"passed": True, "scope": "external_amazon_preparation", "task_id": 2054,
                     "requested_state": "entry", "device": "device-test", "model_calls": 0,
                     "final_state_path": str(self.state_path), "preparation_receipt": str(self.receipt_path),
                     "final_check": "entry", "session_id": "same-session",
                     "session_cleanup": {"status": "retained_for_replay", "session_id": "same-session"}}
        self.state = {"serial": "device-test", "initial": {"status": "false"}, "entry": {"status": "true"}}
        self.receipt = {"version": 1, "scope": online.RECEIPT_SCOPE, "task_id": 2054, "device": "device-test",
                        "package": self.task["app"], "app_version": "32.17.0.100", "requested_state": "entry",
                        "goal": self.task["description"], "evidence": str(self.state_path), "final_check": "entry",
                        "baseline_restoration_required": True, "session_id": "same-session"}
        self.persist()

    def persist(self):
        batch.write_json(self.path.parent / "config.json", self.config)
        batch.write_json(self.prep_path, self.prep)
        batch.write_json(self.receipt_path, self.receipt)
        batch.write_json(self.state_path, self.state)
        self.report["replay_preparation"] = {"status": "verified", "result_path": str(self.prep_path),
            "sha256": hashlib.sha256(self.prep_path.read_bytes()).hexdigest()}

    def verify(self):
        return batch.verify_run(self.path, self.report, 0, self.trial, self.context)

    def test_internal_receipt_is_recomputed_and_preserved_in_verified_result(self):
        verified = self.verify()
        self.assertTrue(verified["passed"])
        self.assertEqual(verified["replay_preparation"]["verification"]["entry_check"]["status"], "true")
        self.assertEqual(verified["replay_preparation"]["verification"]["session_id"], "same-session")
        self.assertIsNone(verified["agent"])

    def test_unmarked_or_unapproved_trials_reject_internal_preparation(self):
        for marker, mode, task_id in ((None, "replay", 2054), ("unknown", "replay", 2054),
                                      ("in_session", "takeover", 2054), ("in_session", "replay", 2056)):
            with self.subTest(marker=marker, mode=mode, task=task_id):
                trial = {**self.trial, "replay_preparation": marker, "mode": mode, "task_id": task_id}
                with self.assertRaises(batch.BatchError):
                    batch.verify_replay_preparation(self.path, self.report, trial, self.context)

    def test_missing_unverified_or_wrong_hash_result_is_rejected(self):
        original = deepcopy(self.report)
        for receipt in (None, {}, {"status": "failed"},
                        {**original["replay_preparation"], "sha256": "0" * 64}):
            self.report = deepcopy(original)
            self.report["replay_preparation"] = receipt
            with self.subTest(receipt=receipt), self.assertRaises(batch.BatchError):
                self.verify()

    def test_receipt_cannot_escape_run_private_area_or_use_symlink(self):
        copy = self.directory / "another-trial.json"
        copy.write_bytes(self.prep_path.read_bytes())
        link = self.prep_path.parent / "linked.json"
        link.symlink_to(self.prep_path)
        for path in (copy, self.path.parent / "public-result.json", link, Path("private/result.json")):
            self.report["replay_preparation"]["result_path"] = str(path)
            with self.subTest(path=path), self.assertRaises(batch.BatchError):
                self.verify()

    def test_formal_entry_false_rejects_a_forged_verified_flag(self):
        self.state["entry"]["status"] = "false"
        self.persist()
        with self.assertRaisesRegex(batch.BatchError, "formal initial/entry"):
            self.verify()

    def test_another_device_goal_or_retained_session_is_rejected(self):
        for target, key, value in ((self.prep, "device", "other"), (self.receipt, "goal", "other goal"),
                                   (self.receipt, "task_id", 2055), (self.receipt, "session_id", "other-session"),
                                   (self.prep, "session_id", ""),
                                   (self.prep, "session_cleanup", {"status": "ok"})):
            old = deepcopy(target[key])
            target[key] = value
            self.persist()
            with self.subTest(key=key, value=value), self.assertRaises(batch.BatchError):
                self.verify()
            target[key] = old

    def test_preflight_entry_and_final_cleanup_are_mandatory(self):
        original = deepcopy(self.report)
        for preflight, cleanup in (({"passed": False, "initial_entry_check": {"status": "true"}}, "ok"),
                                    ({"passed": True}, "ok"),
                                    ({"passed": True, "initial_entry_check": {"status": "false"}}, "ok"),
                                    (original["preflight"], "retained_for_replay")):
            self.report = deepcopy(original)
            self.report.update(preflight=preflight, session_cleanup={"status": cleanup})
            with self.subTest(preflight=preflight, cleanup=cleanup), self.assertRaises(batch.BatchError):
                self.verify()

    def test_internal_preparation_does_not_permit_model_calls_or_agent_decisions(self):
        original = deepcopy(self.report)
        for change in ("model", "decision", "metadata", "agent"):
            self.report = deepcopy(original)
            if change == "model":
                self.report["model_calls"] = 1
            elif change == "decision":
                self.report["counts"]["decisions"]["prefix"] = 1
            elif change == "metadata":
                self.config["metadata"]["model_calls"] = 1
                batch.write_json(self.path.parent / "config.json", self.config)
            else:
                self.config["metadata"]["agent"] = {"name": "qwen"}
                batch.write_json(self.path.parent / "config.json", self.config)
            with self.subTest(change=change), self.assertRaises(batch.BatchError):
                self.verify()
            self.config["metadata"].pop("model_calls", None)

    def test_an_old_replay_without_marker_keeps_its_existing_contract(self):
        self.trial.pop("replay_preparation")
        self.report.pop("replay_preparation")
        self.report.pop("preflight")
        self.assertTrue(self.verify()["passed"])


if __name__ == "__main__":
    unittest.main()

"""A terminal evaluator failure cannot erase a proven decision-budget failure."""
from copy import deepcopy
import unittest
from resumebench.core.scoring import forced_failure_basis


def failure(mode="no_takeover"):
    taking = mode == "takeover"
    return {"mode": mode, "task_success": False, "agent_done": False,
            "termination_reason": "budget_exhausted", "evaluation_status": "error",
            "error": {"type": "DeviceError", "message": "terminal capture unavailable"},
            "budgets": {"task": 20, "prefix": None, "resume": None},
            "counts": {"decisions": {"task": 0 if taking else 20, "prefix": 8 if taking else 0,
                                    "resume": 12 if taking else 0},
                       "agent_gui_actions": 19, "takeover_actions": 2 if taking else 0},
            "takeover_status": "VALID" if taking else "NOT_APPLICABLE",
            "recovery_success": False if taking else None}


class TerminalScoringTests(unittest.TestCase):
    def test_budget_failure_survives_terminal_capture_error_both_modes(self):
        for mode in ("no_takeover", "takeover"):
            report = failure(mode); before = deepcopy(report)
            self.assertEqual(forced_failure_basis(report, mode=mode), "budget_exhausted")
            self.assertEqual(report, before)

    def test_final_model_or_action_error_is_not_a_known_budget_failure(self):
        for reason in ("agent_error", "device_error", "preflight_error", "takeover_invalid", "agent_done"):
            report = failure(); report["termination_reason"] = reason
            self.assertIsNone(forced_failure_basis(report, mode="no_takeover"))

    def test_premature_overrun_false_success_and_unverified_counts_rejected(self):
        for change in ({"task_success": True}, {"agent_done": True}, {"evaluation_status": "not_evaluated"},
                       {"budgets": None}, {"counts": None}):
            report = failure(); report.update(change)
            self.assertIsNone(forced_failure_basis(report, mode="no_takeover"))
        for count in (0, 19, 21, True, 20.0):
            report = failure(); report["counts"]["decisions"]["task"] = count
            self.assertIsNone(forced_failure_basis(report, mode="no_takeover"))
        report = failure(); report["budgets"]["task"] = 21
        self.assertIsNone(forced_failure_basis(report, mode="no_takeover"))

    def test_frozen_budget_and_phase_must_match(self):
        report = failure(); planned = {"task": 10, "prefix": None, "resume": None}
        self.assertIsNone(forced_failure_basis(report, mode="no_takeover", budgets=planned))
        report["phase"] = "resume"
        self.assertIsNone(forced_failure_basis(report, mode="no_takeover"))

    def test_phase_counts_cannot_replace_exhaustion_of_the_shared_total(self):
        report = failure("takeover")
        report["budgets"]["prefix"] = 8
        report["counts"]["decisions"]["resume"] = 3
        report["counts"]["agent_gui_actions"] = 10
        self.assertIsNone(forced_failure_basis(report, mode="takeover"))
        report["budgets"]["resume"] = 3
        self.assertIsNone(forced_failure_basis(report, mode="takeover"))
        report["budgets"].update(task=11, prefix=None, resume=None)
        self.assertEqual(forced_failure_basis(report, mode="takeover"), "budget_exhausted")
        report["recovery_success"] = True
        self.assertIsNone(forced_failure_basis(report, mode="takeover"))

    def test_configured_total_above_old_ceilings_and_user_actions_score_independently(self):
        for mode in ("no_takeover", "takeover"):
            report = failure(mode)
            report["budgets"]["task"] = 250
            report["counts"]["decisions"] = ({"task": 250, "prefix": 0, "resume": 0}
                if mode == "no_takeover" else {"task": 0, "prefix": 7, "resume": 243})
            report["counts"]["agent_gui_actions"] = 249
            report["counts"]["takeover_actions"] = 1000 if mode == "takeover" else 0
            self.assertEqual(forced_failure_basis(report, mode=mode), "budget_exhausted")
            report["budgets"]["task"] = 249
            self.assertIsNone(forced_failure_basis(report, mode=mode))

    def test_not_triggered_and_declared_failure_preserve_correct_recovery_population(self):
        report = failure("takeover")
        report.update(takeover_status="NOT_TRIGGERED", recovery_success=None)
        report["counts"] = {"decisions": {"task": 0, "prefix": 20, "resume": 0},
                            "agent_gui_actions": 20, "takeover_actions": 0}
        self.assertEqual(forced_failure_basis(report, mode="takeover"), "budget_exhausted")
        report = failure(); report["termination_reason"] = "agent_failed"
        report["counts"]["decisions"]["task"] = 3
        report["counts"]["agent_gui_actions"] = 2
        self.assertEqual(forced_failure_basis(report, mode="no_takeover"), "agent_declared_failure")
        report["takeover_status"] = "INVALID"
        self.assertIsNone(forced_failure_basis(report, mode="no_takeover"))

"""Conservative terminal scoring, shared by direct and batch collection.

Infrastructure failures never become model failures merely because they used
an allocation's final decision. Only a normal, evidenced failure termination
can bypass an unavailable independent terminal evaluator.
"""
from __future__ import annotations

from resumebench.core.budgets import MAX_AGENT_DECISIONS

SCORING_POLICY_VERSION = 2
FORCED_FAILURE_REASONS = {"budget_exhausted", "agent_failed"}


def forced_failure_basis(report, *, mode, budgets=None):
    """Return an evidenced failure basis, or None when it cannot be verified.

    Callers still verify the source identity, exit code and lifecycle receipt.
    This function never upgrades a diagnostic-only historical record to a score.
    """
    if not isinstance(report, dict) or mode not in {"no_takeover", "takeover"}:
        return None
    reason = report.get("termination_reason")
    if (reason not in FORCED_FAILURE_REASONS or report.get("task_success") is not False
            or report.get("agent_done") is not False
            or report.get("evaluation_status") not in {"ok", "error"}
            or (report.get("error") and report.get("evaluation_status") != "error")
            or report.get("mode", mode) != mode):
        return None
    effective = budgets if budgets is not None else report.get("budgets")
    if not isinstance(effective, dict):
        return None
    if budgets is not None and report.get("budgets") is not None and report["budgets"] != budgets:
        return None
    limit = effective.get("task")
    if type(limit) is not int or not 1 <= limit <= MAX_AGENT_DECISIONS:
        return None
    counts = report.get("counts")
    decisions = counts.get("decisions") if isinstance(counts, dict) else None
    if (not isinstance(decisions, dict) or set(decisions) != {"task", "prefix", "resume"}
            or any(type(n) is not int or n < 0 for n in decisions.values())):
        return None
    total = sum(decisions.values())
    if not 1 <= total <= limit:
        return None
    gui, takeover_actions = counts.get("agent_gui_actions"), counts.get("takeover_actions")
    if (type(gui) is not int or not 0 <= gui <= total
            or type(takeover_actions) is not int or takeover_actions < 0):
        return None
    status = report.get("takeover_status")
    if mode == "no_takeover":
        if (decisions["prefix"] or decisions["resume"] or takeover_actions
                or status != "NOT_APPLICABLE" or report.get("recovery_success") is not None
                or effective.get("prefix") is not None or effective.get("resume") is not None):
            return None
        phase = "task"
    else:
        if decisions["task"] or status not in {"VALID", "NOT_TRIGGERED"}:
            return None
        for name in ("prefix", "resume"):
            cap = effective.get(name)
            if type(cap) is not int or not 1 <= cap <= MAX_AGENT_DECISIONS or decisions[name] > cap:
                return None
        if status == "VALID":
            if report.get("recovery_success") is not False:
                return None
            phase = "resume"
        else:
            if decisions["resume"] or takeover_actions or report.get("recovery_success") is not None:
                return None
            phase = "prefix"
    if report.get("phase", phase) != phase:
        return None
    if reason == "budget_exhausted":
        if total != limit and decisions[phase] != effective[phase]:
            return None
        return "budget_exhausted"
    # A fail declaration consumes a decision in the current control phase.
    if not decisions[phase]:
        return None
    return "agent_declared_failure"

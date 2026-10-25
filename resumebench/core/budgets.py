"""Model-free decision limits shared by the CLI, runner and batch tool.

The default is 30 decisions. Callers may supply any
positive integer; only that configured total limits the run.
"""

DEFAULT_AGENT_DECISIONS = 30
# Legacy import alias for the default, not an upper bound.
MAX_AGENT_DECISIONS = DEFAULT_AGENT_DECISIONS
BUDGET_POLICY = "shared_total_v1"


def decision_budget(value, name):
    if type(value) is not int or value < 1:
        raise ValueError(f"{name} must be a positive integer")
    return value


def resolve_budgets(mode, *, max_decisions=DEFAULT_AGENT_DECISIONS, scenario=None,
                    prefix_max_decisions=None, resume_max_decisions=None):
    """Return one shared GUI decision budget for the complete task.

    Takeover scenario fields are retained for descriptor/backward compatibility,
    but they no longer impose independent prefix or resume caps. The runner
    owns a single task budget across original execution, takeover recovery,
    verification, and fallback.
    """
    if mode not in {"no_takeover", "takeover"}:
        raise ValueError("Unknown ResumeBench mode")
    budgets = {"task": decision_budget(max_decisions, "max_decisions"), "prefix": None, "resume": None}
    if mode == "no_takeover":
        if prefix_max_decisions is not None or resume_max_decisions is not None:
            raise ValueError("no_takeover does not accept phase decision budgets")
    else:
        for name, value in (("prefix_max_decisions", prefix_max_decisions),
                            ("resume_max_decisions", resume_max_decisions)):
            if value is not None:
                decision_budget(value, name)
    return budgets

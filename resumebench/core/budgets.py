"""Model-free decision limits shared by the CLI, runner and batch tool."""

MAX_AGENT_DECISIONS = 20
BUDGET_POLICY = "shared_total_v1"


def decision_budget(value, name):
    if type(value) is not int or not 1 <= value <= MAX_AGENT_DECISIONS:
        raise ValueError(f"{name} must be a positive integer no greater than {MAX_AGENT_DECISIONS}")
    return value


def resolve_budgets(mode, *, max_decisions=MAX_AGENT_DECISIONS, scenario=None,
                    prefix_max_decisions=None, resume_max_decisions=None):
    """Phase caps can shorten a run; they never add to its shared total."""
    if mode not in {"no_takeover", "takeover"}:
        raise ValueError("Unknown ResumeBench mode")
    budgets = {"task": decision_budget(max_decisions, "max_decisions"), "prefix": None, "resume": None}
    overrides = {"prefix": prefix_max_decisions, "resume": resume_max_decisions}
    if mode == "no_takeover":
        if any(value is not None for value in overrides.values()):
            raise ValueError("no_takeover does not accept phase decision budgets")
    else:
        for phase, override in overrides.items():
            key = phase + "_max_decisions"
            value = override if override is not None else (scenario or {}).get(key, MAX_AGENT_DECISIONS)
            budgets[phase] = decision_budget(value, key)
    return budgets

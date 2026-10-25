"""Optional public lifecycle for agents that explicitly coordinate handoffs.

Callbacks are notifications, not decision opportunities: implementations must
not call models, capture observations or operate a device from a callback.
The runner retains control of observations, GUI execution, budgets and scores.
Legacy agents need only implement ``decide(observation, goal, history)``.
"""
from dataclasses import dataclass
from typing import Optional


PUBLIC_PROTOCOL_VERSION = "handoff_v1"


@dataclass(frozen=True)
class TaskStart:
    task_id: int
    goal: str
    max_decisions: int


@dataclass(frozen=True)
class ControlEvent:
    kind: str  # suspended or returned; no user actions or evaluator evidence
    observation: Optional[dict]
    decisions_used: int
    max_decisions: int


@dataclass(frozen=True)
class DecisionContext:
    decision_number: int
    decisions_used: int  # Before charging this decision.
    decisions_remaining: int  # Includes this decision; shared task budget remaining.
    max_decisions: int


@dataclass(frozen=True)
class ActionResult:
    decision_number: int
    success: bool
    # Optional host-owned evidence for recovery condition updates.  Existing
    # baseline runners only provide decision_number/success, so these fields
    # deliberately default to an empty/unknown value and do not alter the
    # baseline execution contract.
    state_changed: Optional[bool] = None
    satisfied_conditions: tuple[str, ...] = ()

    def __post_init__(self):
        if type(self.decision_number) is not int or self.decision_number < 1:
            raise ValueError("decision_number must be a positive integer")
        if type(self.success) is not bool:
            raise TypeError("success must be a boolean")
        if self.state_changed is not None and type(self.state_changed) is not bool:
            raise TypeError("state_changed must be a boolean or None")
        if not isinstance(self.satisfied_conditions, tuple):
            raise TypeError("satisfied_conditions must be a tuple of condition IDs")
        if any(not isinstance(value, str) or not value.strip()
               for value in self.satisfied_conditions):
            raise ValueError("satisfied_conditions must contain nonempty strings")


@dataclass(frozen=True)
class SubtaskCompletion:
    """One counted native done/fail for a verification subtask, not the task."""
    action: dict
    scope: str = "verification"


class AgentProtocolError(RuntimeError):
    """A public lifecycle callback failed; this is an agent-side error."""


def uses_public_protocol(agent):
    version = getattr(agent, "public_protocol_version", None)
    if version is None:
        return False
    if version != PUBLIC_PROTOCOL_VERSION:
        raise ValueError("Unsupported public Agent protocol version")
    return True


def notify(agent, name, context):
    """Notify an opted-in agent; each context is constructed from public data."""
    callback = getattr(agent, name, None)
    if callback is None:
        return
    if not callable(callback):
        raise AgentProtocolError(f"{name} must be callable")
    try:
        callback(context)
    except Exception as exc:
        raise AgentProtocolError(f"{name} failed: {type(exc).__name__}: {exc}") from exc

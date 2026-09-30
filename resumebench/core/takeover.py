"""Bounded, state-checked takeover flows. Never receives an Agent reference."""

from copy import deepcopy
import re
import time
import xml.etree.ElementTree as ET


def checked(checker, name, state):
    """Keep verifier failures separate from an ordinary nonmatching state."""
    try:
        result = checker.check(name, state)
        if not isinstance(result, dict) or result.get("status") not in {"true", "false", "error"}:
            raise ValueError("Checker returned an invalid verdict")
        return result
    except Exception as exc:
        return {"status": "error", "reason": str(exc)}


def check_many(checker, names, state):
    results = {name: checked(checker, name, state) for name in names}
    statuses = [r["status"] for r in results.values()]
    status = "error" if "error" in statuses else ("false" if "false" in statuses else "true")
    if not names:
        return {"status": "error", "reason": "No checks configured"}
    return {"status": status, "checks": results}


def thumbnail_scroll(before, after, min_up_pixels):
    """Geometric list-motion evidence; does not identify photo content."""
    def positions(state):
        result = {}
        for node in ET.fromstring(state["xml"]).iter("node"):
            label = node.get("content-desc", "")
            if re.fullmatch(r"Thumbnail #\d+", label):
                bounds = re.fullmatch(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]", node.get("bounds", ""))
                if not bounds:
                    raise ValueError("Malformed thumbnail bounds")
                if label in result:
                    raise ValueError("Ambiguous thumbnail index")
                result[label] = list(map(int, bounds.groups()))
        return result
    try:
        old, new = positions(before), positions(after)
        moved = [{"thumbnail": key, "before": old[key], "after": new[key]}
                 for key in sorted(old.keys() & new.keys())
                 if old[key][1] - new[key][1] > min_up_pixels]
        return {"status": "true" if moved else "false", "moved": moved,
                "scope": "thumbnail_geometry_only"}
    except (KeyError, ValueError, ET.ParseError) as exc:
        return {"status": "error", "reason": str(exc)}


def scroll_evidence(before, after, change):
    """Scale the geometric movement threshold to the observed list, not pixels."""
    try:
        containers = [node for node in ET.fromstring(before["xml"]).iter("node")
                      if node.get("resource-id") == change["container_resource_id"]]
        if len(containers) != 1:
            raise ValueError("Scroll evidence requires one declared container")
        bounds = re.fullmatch(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]", containers[0].get("bounds", ""))
        if bounds is None:
            raise ValueError("Malformed scroll container bounds")
        _, top, _, bottom = map(int, bounds.groups())
        if bottom <= top:
            raise ValueError("Scroll container has no height")
        threshold = (bottom - top) * change["min_up_fraction"]
        verdict = thumbnail_scroll(before, after, threshold)
        verdict.update(min_up_fraction=change["min_up_fraction"], threshold_pixels=threshold)
        return verdict
    except (KeyError, ValueError, ET.ParseError) as exc:
        return {"status": "error", "reason": str(exc)}


def execute_takeover(*, device, checker, flow, recorder):
    """Follow declared state transitions, waiting for evidence before each action.

    Each mutation is sent once. We never guess a target, repeat a failed click,
    or call an Agent to repair a flow. Polling is private and deadline bounded.
    """
    start = time.monotonic()
    deadline = start + flow["timeout_seconds"]
    result = {"status": "TAKEOVER_INVALID", "actions": [], "checks": [],
              "timeout_seconds": flow["timeout_seconds"], "agent_calls": 0,
              "backend": "appium_uiautomator2", "visited_states": []}
    states = {}

    def guard_time(limit=deadline, label="Takeover flow"):
        if time.monotonic() >= limit:
            raise TimeoutError(f"{label} exceeded its deadline")

    def verify(name, state, label):
        guard_time()
        verdict = checked(checker, name, state)
        record = {"label": label, "check": name, **verdict}
        result["checks"].append(record)
        recorder.event("flow_check", record, actor="evaluator", phase="takeover")
        guard_time()
        return verdict

    def require(name, state, label):
        verdict = verify(name, state, label)
        if verdict["status"] != "true":
            raise ValueError(f"{label}: {name} returned {verdict['status']}")

    def error_details(exc):
        details = {"type": type(exc).__name__, "message": str(exc)}
        if exc.__cause__ is not None:
            # Appium's wrapper message is safe to record; its underlying error
            # may contain remote paths or entered text, so retain only the type.
            details["cause_type"] = type(exc.__cause__).__name__
        return details

    def record_wait_failure(limit, label, last_checks, expired, capture_error=None):
        record = {"label": label, "deadline": limit, "deadline_exceeded": expired,
                  "last_checks": deepcopy(last_checks)}
        if capture_error is not None:
            record["capture_error"] = error_details(capture_error)
        result["wait_failure"] = record
        recorder.event("flow_wait_failure", record, actor="evaluator", phase="takeover")

    def guard_wait(limit, label, last_checks):
        if time.monotonic() >= limit:
            record_wait_failure(limit, label, last_checks, True)
            raise TimeoutError(f"{label} exceeded its deadline")

    def capture_wait(limit, label, last_checks):
        try:
            return recorder.capture(device, actor="evaluator", phase="takeover", deadline=limit)
        except Exception as exc:
            expired = time.monotonic() >= limit
            record_wait_failure(limit, label, last_checks, expired, exc)
            if expired:
                # A capture still gets the full remaining budget. Only after
                # that budget is spent does its failure become a wait timeout.
                raise TimeoutError(f"{label} exceeded its deadline") from exc
            raise

    def await_state(name, configured, initial=None):
        limit = min(deadline, time.monotonic() + configured.get("timeout_seconds", 15))
        state = initial
        label, last_checks = f"State {name} wait", {}
        while True:
            guard_wait(limit, label, last_checks)
            if state is None:
                state = capture_wait(limit, label, last_checks)
            verdict = verify(configured["check"], state, name)
            last_checks[configured["check"]] = verdict
            guard_wait(limit, label, last_checks)
            if verdict["status"] == "true":
                change = flow.get("change_check")
                if not change or name != change["after_state"]:
                    return state
                motion = scroll_evidence(states[change["before_state"]], state, change)
                recorder.event("flow_change_wait", motion, actor="evaluator", phase="takeover")
                if motion["status"] == "true":
                    return state
                if motion["status"] == "error":
                    raise ValueError(f"State {name} change evidence cannot be verified: {motion}")
            if verdict["status"] == "error":
                raise ValueError(f"State {name} cannot be verified: {verdict}")
            time.sleep(min(0.5, max(0, limit - time.monotonic())))
            state = None

    def await_successor(candidates, source):
        """Choose one declared successor from fresh UI evidence, never retry an action."""
        # The action's source state owns this shared transition wait. Candidate
        # timeouts apply after selection and must not shorten other branches.
        limit = min(deadline, time.monotonic() + source.get("timeout_seconds", 15))
        label, last_checks = "Successor selection", {}
        while True:
            guard_wait(limit, label, last_checks)
            state = capture_wait(limit, label, last_checks)
            results = {name: verify(flow["states"][name]["check"], state, f"next:{name}")
                       for name in candidates}
            last_checks = results
            guard_wait(limit, label, last_checks)
            if any(value["status"] == "error" for value in results.values()):
                raise ValueError("Cannot verify a declared successor")
            matching = [name for name, value in results.items() if value["status"] == "true"]
            if len(matching) > 1:
                raise ValueError("Ambiguous successor checks; refusing to choose an action")
            if matching:
                return matching[0], state
            time.sleep(min(0.5, max(0, limit - time.monotonic())))

    def settle_after_action(name, configured):
        seconds = configured.get("settle_seconds", 0)
        if not seconds:
            return
        started = time.monotonic()
        limit = min(deadline, started + configured.get("timeout_seconds", 15))
        record = {"state": name, "requested_seconds": seconds, "completed": False}
        recorder.event("flow_settle_start", dict(record), actor="evaluator", phase="takeover")
        try:
            # Do not consume the remaining deadline when it cannot accommodate
            # the complete declared wait and a subsequent fresh observation.
            if started + seconds >= deadline:
                raise TimeoutError(f"State {name} settle exceeds the remaining flow deadline")
            until = started + seconds
            while True:
                now = time.monotonic()
                if now >= deadline or now > limit:
                    raise TimeoutError(f"State {name} settle exceeded its deadline")
                remaining = until - now
                if remaining <= 0:
                    break
                time.sleep(min(remaining, max(0, limit - now)))
            guard_time()
            record["completed"] = True
        finally:
            record["elapsed_seconds"] = round(time.monotonic() - started, 6)
            recorder.event("flow_settle_end", record, actor="evaluator", phase="takeover")

    recorder.event("takeover_start", {"backend": "appium_uiautomator2"}, actor="takeover", phase="takeover")
    try:
        initial = recorder.capture(device, actor="evaluator", phase="takeover", deadline=deadline)
        require(flow["before_check"], initial, "before")
        current = flow["initial_state"]
        transitions = 0
        while True:
            configured = flow["states"][current]
            state = await_state(current, configured, initial)
            initial = None
            states[current] = state
            result["visited_states"].append(current)
            if configured.get("terminal"):
                require(flow["after_check"], state, "after")
                break
            if transitions >= flow["max_transitions"]:
                raise ValueError("Takeover flow exhausted max_transitions")
            action = deepcopy(configured["action"])
            for key in ("target", "destination"):
                if key in action:
                    action[key] = deepcopy(flow["locators"][action[key]])
            record = {"index": transitions + 1, "state": current,
                      "action": action, "completed": False}
            result["actions"].append(record)
            recorder.event("flow_action_start", record, actor="takeover", phase="takeover")
            execution = recorder.execute_control(device, action, deadline=deadline)
            record["execution"] = execution
            if execution is False or (isinstance(execution, dict) and execution.get("success") is False):
                raise RuntimeError("Device reported flow action failure")
            guard_time()
            record["completed"] = True
            recorder.event("flow_action_end", record, actor="takeover", phase="takeover")
            transitions += 1
            settle_after_action(current, configured)
            following = configured["next"]
            if isinstance(following, list):
                current, initial = await_successor(following, configured)
            else:
                current = following
        change = flow.get("change_check")
        if change:
            verdict = scroll_evidence(states[change["before_state"]], states[change["after_state"]], change)
            result["change_check"] = verdict
            recorder.event("flow_change_check", verdict, actor="evaluator", phase="takeover")
            if verdict["status"] != "true":
                raise ValueError(f"Flow change check returned {verdict['status']}")
        if "preserve_fields" in flow:
            from resumebench.evaluation.ui_bindings import compare_preserved_fields
            verdict = compare_preserved_fields(flow["preserve_fields"], states)
            result["preserve_fields"] = verdict
            recorder.event("flow_preserve_fields", verdict, actor="evaluator", phase="takeover")
            if verdict["status"] != "true":
                raise ValueError(f"Flow field preservation returned {verdict['status']}")
        guard_time()
        result["status"] = "VALID"
    except Exception as exc:
        result["error"] = error_details(exc)
    result["seconds"] = round(time.monotonic() - start, 6)
    recorder.event("takeover_end", result, actor="takeover", phase="takeover")
    return result

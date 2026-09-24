"""Pure comparisons of UI fields before and after a private takeover flow.

These bindings prove equality of captured strings, not object/database identity.
Both endpoints must contain a unique matching node in the declared package.
No device access, file reads, Agent calls, or UI mutation happen in this module.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET

MAX_PRESERVED_FIELDS = 32
_FIELD_KEYS = {"name", "before_state", "after_state", "package", "match", "attribute"}
_MATCH_KEYS = {"equals", "prefixes", "regex"}


def _nonempty(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a nonempty string")


def _validate_fields(fields):
    if not isinstance(fields, list) or not 1 <= len(fields) <= MAX_PRESERVED_FIELDS:
        raise ValueError(f"preserve_fields must contain 1..{MAX_PRESERVED_FIELDS} fields")
    names = set()
    for field in fields:
        if not isinstance(field, dict) or set(field) != _FIELD_KEYS:
            raise ValueError("preserve_fields item has unknown or missing fields")
        for key in _FIELD_KEYS - {"match"}:
            _nonempty(field[key], f"preserve_fields.{key}")
        if field["before_state"] == field["after_state"]:
            raise ValueError("preserve_fields endpoints must differ")
        if field["name"] in names:
            raise ValueError("preserve_fields contains duplicate names")
        names.add(field["name"])
        match = field["match"]
        if not isinstance(match, dict) or not match or set(match) - _MATCH_KEYS:
            raise ValueError("preserve_fields.match requires attribute predicates only")
        predicates = 0
        for kind, values in match.items():
            if not isinstance(values, dict):
                raise ValueError(f"preserve_fields.match.{kind} must be an object")
            for attribute, value in values.items():
                _nonempty(attribute, "preserve_fields.match attribute")
                if not isinstance(value, str):
                    raise ValueError("preserve_fields.match values must be strings")
                predicates += 1
                if kind == "regex":
                    try:
                        re.compile(value)
                    except re.error as exc:
                        raise ValueError("preserve_fields.match contains invalid regex") from exc
        if not predicates:
            raise ValueError("preserve_fields.match requires attribute predicates")


def validate_preserve_fields(fields, states, initial_state):
    """Validate field declarations and their ordered endpoints in a fixed flow.

    ``states`` is the existing flow state mapping: each nonterminal state has a
    string ``next`` and the final state has ``terminal: True``. A before state
    may be any reachable state (for example the form after hiding a keyboard).
    Raises ValueError for invalid declarations; returns None on success.
    """
    _validate_fields(fields)
    if not isinstance(states, dict) or not states:
        raise ValueError("preserve_fields states must be a nonempty object")
    _nonempty(initial_state, "preserve_fields initial_state")
    for name in states:
        _nonempty(name, "preserve_fields state name")
    current, positions = initial_state, {}
    while True:
        if current not in states:
            raise ValueError("preserve_fields flow references a nonexistent state")
        if current in positions:
            raise ValueError("preserve_fields requires an acyclic fixed next chain")
        positions[current] = len(positions)
        state = states[current]
        if not isinstance(state, dict):
            raise ValueError("preserve_fields flow states must be objects")
        if "terminal" in state and type(state["terminal"]) is not bool:
            raise ValueError("preserve_fields terminal must be boolean")
        if state.get("terminal", False):
            if "next" in state:
                raise ValueError("preserve_fields terminal state cannot have next")
            break
        current = state.get("next")
        _nonempty(current, "preserve_fields next state")
    if set(positions) != set(states):
        raise ValueError("preserve_fields flow contains unreachable states")
    for field in fields:
        before, after = field["before_state"], field["after_state"]
        if before not in positions or after not in positions:
            raise ValueError("preserve_fields endpoint is not a reachable state")
        if positions[before] >= positions[after]:
            raise ValueError("preserve_fields before_state must precede after_state")


def _matches(node, predicates):
    # Requiring each attribute avoids matching a missing attribute against an
    # empty prefix or regex. Empty *present* attribute values remain valid.
    for kind, values in predicates.items():
        for key, expected in values.items():
            actual = node.get(key)
            if not isinstance(actual, str):
                return False
            if kind == "equals" and actual != expected:
                return False
            if kind == "prefixes" and not actual.startswith(expected):
                return False
            if kind == "regex" and re.fullmatch(expected, actual) is None:
                return False
    return True


def _read(field, state):
    if not isinstance(state, dict) or not isinstance(state.get("xml"), str):
        return {"status": "error", "reason": "missing_or_malformed_xml"}
    try:
        root = ET.fromstring(state["xml"])
    except (ET.ParseError, ValueError, UnicodeError):
        return {"status": "error", "reason": "malformed_xml"}
    nodes = list(root.iter("node"))
    if root.tag != "hierarchy" or not nodes:
        return {"status": "error", "reason": "missing_normalized_ui_hierarchy"}
    matched = [node for node in nodes if _matches(node, field["match"])]
    candidates = [node for node in matched if node.get("package") == field["package"]]
    if len(candidates) != 1:
        reason = "ambiguous_node" if candidates else "missing_node"
        if not candidates and matched:
            reason = "package_mismatch" if any(node.get("package") for node in matched) else "missing_package_evidence"
        return {"status": "error", "reason": reason, "matches": len(candidates)}
    value = candidates[0].get(field["attribute"])
    if not isinstance(value, str):
        return {"status": "error", "reason": "missing_attribute", "matches": 1}
    return {"status": "true", "value": value, "matches": 1}


def compare_preserved_fields(fields, captured_states):
    """Compare raw values in ``{flow_state_name: observation_dict}``.

    Call validate_preserve_fields while loading the flow to validate topology.
    Here unavailable/ambiguous evidence is error, a value change is false, and
    every comparable field staying identical is true. Error takes precedence
    over false; all field results are retained for private evidence auditing.
    """
    try:
        _validate_fields(fields)
    except ValueError as exc:
        return {"status": "error", "reason": "invalid_preserve_fields", "detail": str(exc), "fields": []}
    if not isinstance(captured_states, dict):
        return {"status": "error", "reason": "missing_captured_states", "fields": []}
    results = []
    for field in fields:
        result = {key: field[key] for key in ("name", "before_state", "after_state", "package", "attribute")}
        endpoints = {}
        for label, state_name in (("before", field["before_state"]), ("after", field["after_state"])):
            endpoints[label] = (_read(field, captured_states[state_name]) if state_name in captured_states else
                                {"status": "error", "reason": "missing_captured_state"})
        result.update(endpoints)
        if any(endpoint["status"] == "error" for endpoint in endpoints.values()):
            result.update(status="error", reason="unavailable_field_evidence")
        else:
            before, after = endpoints["before"]["value"], endpoints["after"]["value"]
            result.update(status="true" if before == after else "false", before_value=before, after_value=after)
            if before != after:
                result["reason"] = "field_changed"
        results.append(result)
    statuses = {result["status"] for result in results}
    return {"status": "error" if "error" in statuses else "false" if "false" in statuses else "true",
            "fields": results}

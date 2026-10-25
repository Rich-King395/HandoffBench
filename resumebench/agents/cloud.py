"""Shared screenshot/action contract for Qwen, DeepSeek, OpenAI and Claude.

The providers have independent transports. This module only handles public
observations, provider coordinate contracts, unambiguous parsing and audit data.
Import and construction never read credentials or import provider SDKs.
"""
from __future__ import annotations

from importlib import import_module
import hashlib
import json
import math
import os
from pathlib import Path
import re

from resumebench.devices.android import validate_action
from resumebench.models.gui_policy import (
    ACTION_FIELDS, FRAMEWORK_VERSION, PROMPT_VERSION, PROMPT_SHA256,
    IMAGE_MAX_EDGE, IMAGE_PIXEL_BUDGET, HISTORY_LIMIT, action_prompt, public_history,
    PROTOCOL_VERSION, protocol_sha256,
)


def model_image_size(width: int, height: int) -> tuple[int, int]:
    """Fit the public image within both limits without enlarging either axis.

    These conservative dimensions are used by OpenAI/Claude. Claude's
    documented large-image downscaling threshold is avoided, and coordinates
    always refer to this actual request image, never an inferred normalization.
    Integer flooring can alter the aspect ratio very slightly; mapping handles
    each axis separately.
    """
    for value in (width, height):
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValueError("Image dimensions must be positive integers")
    try:
        scale = min(1.0, IMAGE_MAX_EDGE / width, IMAGE_MAX_EDGE / height,
                    math.sqrt(IMAGE_PIXEL_BUDGET / (width * height)))
        size = (max(1, math.floor(width * scale)), max(1, math.floor(height * scale)))
    except (OverflowError, ZeroDivisionError):
        raise ValueError("Image dimensions exceed the supported resize range") from None
    if max(size) > IMAGE_MAX_EDGE or size[0] * size[1] > IMAGE_PIXEL_BUDGET:
        raise ValueError("Cannot fit image dimensions within the configured limits")
    return size


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Action JSON contains duplicate keys")
        result[key] = value
    return result


def _nonfinite_constant(_value):
    raise ValueError("Action JSON contains a nonfinite number")


def _finite_float(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("Action JSON contains a nonfinite number")
    return number


def _json_object(text):
    try:
        result = json.loads(text, object_pairs_hook=_unique_object,
                            parse_constant=_nonfinite_constant, parse_float=_finite_float)
    except RecursionError:
        raise ValueError("Action JSON exceeds the supported nesting depth") from None
    if not isinstance(result, dict):
        raise ValueError("Action must be a JSON object")
    stack = [(result, 0)]
    while stack:
        value, depth = stack.pop()
        if depth > 16:
            raise ValueError("Action JSON exceeds the supported nesting depth")
        if isinstance(value, dict):
            stack.extend((item, depth + 1) for item in value.values())
        elif isinstance(value, list):
            stack.extend((item, depth + 1) for item in value)
    return result


def parse_action(raw_text, *, diagnostics=None) -> dict:
    """Extract exactly one complete JSON object, without repairing its contents.

    Scan balanced outer containers, including malformed ones: never rescue an
    inner action from a truncated object/array or choose among several objects.
    Pure presentation wrappers cost no new model call or decision.
    """
    if not isinstance(raw_text, str):
        raise ValueError("Completion did not contain JSON text")
    if diagnostics is not None:
        diagnostics.update(format=None, extracted=False)
    try:
        result = _json_object(raw_text)
        form = "bare_json"
    except json.JSONDecodeError:
        containers = []
        start = None
        stack = []
        in_string = escaped = False
        for index, char in enumerate(raw_text):
            if start is None:
                if char in "{[":
                    start = index
                    stack = [char]
                    in_string = escaped = False
                elif char in "}]":
                    raise ValueError("Unmatched JSON container in completion")
                continue
            if in_string:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    in_string = False
                continue
            if char == '"':
                in_string = True
            elif char in "{[":
                stack.append(char)
                if len(stack) > 16:
                    raise ValueError("Action JSON exceeds the supported nesting depth")
            elif char in "}]":
                if not stack or stack.pop() != ("{" if char == "}" else "["):
                    raise ValueError("Mismatched JSON containers")
                if not stack:
                    containers.append((start, index + 1))
                    start = None
        if start is not None:
            raise ValueError("Incomplete JSON container in completion")
        objects = []
        coordinate_mentions = 0
        for begin, stop in containers:
            if raw_text[begin] == "{":
                objects.append((begin, stop))
                continue
            # Explanations may mention numeric coordinate pairs/quads. They
            # cannot encode an action. Never extract an object from an array.
            values = json.loads(raw_text[begin:stop], object_pairs_hook=_unique_object,
                                parse_constant=_nonfinite_constant, parse_float=_finite_float)
            if (len(values) not in (2, 4)
                    or not all(type(v) in (int, float) for v in values)):
                raise ValueError("Unexpected JSON array outside the action object")
            coordinate_mentions += 1
        if len(objects) != 1:
            raise ValueError("Completion must contain exactly one JSON object")
        start, end = objects[0]
        if diagnostics is not None:
            diagnostics["ignored_coordinate_mentions"] = coordinate_mentions
        # Fence markers inside JSON strings are ordinary input_text, not wrappers.
        prefix, suffix = raw_text[:start], raw_text[end:]
        has_fence = "```" in prefix or "```" in suffix
        if has_fence:
            if (prefix.count("```") != 1 or suffix.count("```") != 1
                    or not re.search(r"```(?:json)?[ \t]*\r?\n\s*$", prefix, re.IGNORECASE)
                    or not re.match(r"\s*```", suffix)):
                raise ValueError("Ambiguous or incomplete JSON code fence")
        result = _json_object(raw_text[start:end])
        form = "fenced_json" if has_fence else "embedded_json"
    if diagnostics is not None:
        diagnostics.update(format=form, extracted=form != "bare_json")
    return result


def normalize_model_output(raw_text: str, *, diagnostics=None) -> str:
    """Normalize only provider transport wrappers before JSON parsing.

    The default cloud protocol has no provider-specific wrapper. DeepSeek
    overrides this hook for its documented JSON envelope and thinking markers;
    action fields are still parsed and validated by the shared implementation.
    """
    if not isinstance(raw_text, str):
        raise ValueError("Completion did not contain JSON text")
    return raw_text


def normalize_json_transport_output(raw_text: str, *, diagnostics=None) -> str:
    """Remove only an explicit provider JSON envelope before shared parsing.

    Compatible endpoints sometimes return the requested JSON response format as
    ``{"type": "json_object", ...action...}``.  This is transport metadata,
    not an action field.  Unknown wrappers, prose, duplicate objects and
    malformed action contents remain untouched for the strict parser.
    """
    if not isinstance(raw_text, str):
        raise ValueError("Completion did not contain JSON text")
    text = raw_text.strip()
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        return text
    if isinstance(value, dict) and value.get("type") == "json_object" and "action" in value:
        value = dict(value)
        value.pop("type", None)
        if diagnostics is not None:
            diagnostics["json_transport_wrapper_removed"] = True
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return text


def map_image_pixel_action(result, model_size, original_size, *, optional_fields=None,
                           thought_max_chars=None) -> dict:
    """Validate before mapping, without guesses, clipping or action repair."""
    if not isinstance(result, dict):
        raise ValueError("Action must be a JSON object")
    result = dict(result)
    condition_updates = None
    if optional_fields is not None and "condition_updates" in optional_fields:
        condition_updates = result.pop("condition_updates", None)
    kind = result.get("action")
    if not isinstance(kind, str) or kind not in ACTION_FIELDS:
        raise ValueError("Action must use an exact name from the shared GUI action set")
    if optional_fields is None:
        optional_fields = {"target", "thought"}
    else:
        optional_fields = set(optional_fields)
    extra = set(result) - ACTION_FIELDS[kind] - {"action"} - optional_fields
    if extra:
        raise ValueError(f"Unexpected fields for {kind}: {sorted(extra)}")
    if "thought" in result:
        if not isinstance(result["thought"], str):
            raise ValueError("thought must be a string")
    if ("thought" in result and thought_max_chars is not None
            and len(result["thought"]) > thought_max_chars):
        raise ValueError(f"thought exceeds {thought_max_chars} characters")
    if "duration_ms" in result:
        value = result["duration_ms"]
        if type(value) is not int or not 1 <= value <= 60_000:
            raise ValueError("duration_ms must be an integer from 1 to 60000")
    # These actions never execute a coordinate; preserve raw evidence separately.
    if kind in {"back", "home", "wait", "done"} and "coords" in result:
        result["coords"] = []
    if "coords" in result and not isinstance(result["coords"], list):
        raise ValueError("Image pixel coordinates must be a JSON list")
    validate_action({"action": "done"}, *original_size, allow_done=True)
    validate_action(result, *model_size, allow_done=True)
    mapped = dict(result)
    if "coords" in mapped:
        mapped["coords"] = [
            value * original_size[index % 2] // model_size[index % 2]
            for index, value in enumerate(mapped["coords"])
        ]
    validate_action(mapped, *original_size, allow_done=True)
    # Keep timing defaults absent: the runner, not this adapter, owns settling.
    if condition_updates is not None:
        mapped["condition_updates"] = condition_updates
    return mapped


def _audit_value(value, secret):
    """Make JSON standards compliant and redact an accidentally echoed key."""
    if isinstance(value, str):
        return value.replace(secret, "[REDACTED]") if secret else value
    if isinstance(value, float) and not math.isfinite(value):
        return {"non_finite_number": repr(value)}
    if isinstance(value, dict):
        return {_audit_value(key, secret): _audit_value(item, secret) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_audit_value(item, secret) for item in value]
    return value


def _prompt_sha256(text: str) -> str:
    """Hash the exact UTF-8 prompt sent to the shared provider adapter."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _canonical_json_sha256(value) -> str:
    """Hash structured recovery metadata without depending on key order/spacing."""
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":"), allow_nan=False)
    return _prompt_sha256(encoded)


def _safe_error(error, transport_stats):
    # External exception text may contain headers, URLs or request bodies. The
    # transport exposes safe machine-readable categories; keep only those.
    result = {"type": type(error).__name__}
    kind = getattr(error, "error_kind", None)
    if isinstance(kind, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]{0,63}", kind):
        result["error_kind"] = kind
    status = getattr(error, "status_code", None)
    if type(status) is int and 100 <= status <= 599:
        result["status_code"] = status
    for name in ("attempts", "retries"):
        value = transport_stats.get(name)
        if type(value) is int and value >= 0:
            result[name] = value
    elapsed = transport_stats.get("elapsed_seconds")
    if type(elapsed) in (int, float) and math.isfinite(elapsed) and elapsed >= 0:
        result["elapsed_seconds"] = elapsed
    return result


class CloudAgentRequestError(RuntimeError):
    """API failure with a safe summary, distinct from an invalid model action."""


class CloudScreenshotAgent:
    """Stateless GUI policy; effective provider configuration freezes once."""

    name: str
    api_module: str
    thinking_strategy: str
    adapter_version = 3
    coordinate_space = "image_pixels"
    image_size = staticmethod(model_image_size)
    image_resize = "fit_max_edge_and_pixel_budget_without_upscale"
    image_max_edge = IMAGE_MAX_EDGE
    image_pixel_budget = IMAGE_PIXEL_BUDGET
    image_factor = None
    message_order = "image_then_text"
    output_constraint = "prompt_only"
    output_normalization = "none"
    normalize_model_output = staticmethod(normalize_model_output)
    parse_model_output = staticmethod(parse_action)
    prompt_builder = staticmethod(action_prompt)
    output_optional_fields = frozenset({"target", "thought"})
    thought_max_chars = None
    strict_json_output = False
    retain_full_public_history = True

    def __init__(self):
        self._configuration = None

    @property
    def _api(self):
        return import_module(self.api_module)

    @property
    def descriptor(self):
        api = self._api
        configuration = self._configuration

        def configured(name, default):
            return getattr(configuration, name, default) if configuration is not None else default

        return {
            "name": self.name, "adapter_version": self.adapter_version, "action_protocol_version": 5,
            "framework": FRAMEWORK_VERSION, "prompt_version": PROMPT_VERSION,
            "prompt_sha256": PROMPT_SHA256, "shared_prompt_sha256": PROMPT_SHA256,
            "prompt_language": "en", "prompt_hash_scope": "shared_policy_template",
            "request_prompt_hash_scope": "request_prompt",
            "base_prompt_hash_scope": "same_request_without_recovery_context",
            "recovery_context_hash": "canonical_json_sha256",
            "prompt_hash_invariant": "no_recovery_context_means_request_equals_baseline",
            "protocol_version": PROTOCOL_VERSION,
            "protocol_sha256": protocol_sha256(self.coordinate_space),
            "output_constraint": self.output_constraint,
            "output_normalization": self.output_normalization,
            "output_optional_fields": sorted(self.output_optional_fields),
            "strict_json_output": self.strict_json_output,
            "message_order": self.message_order,
            "allowed_actions": list(ACTION_FIELDS),
            "long_press_enabled": True, "drag_enabled": True,
            "drag_backend": "appium_w3c_touch",
            "model": configured("model", api.DEFAULT_MODEL),
            "base_url": configured("base_url", api.DEFAULT_BASE_URL),
            "timeout_seconds": configured("timeout_seconds", api.DEFAULT_TIMEOUT_SECONDS),
            "total_timeout_seconds": configured("total_timeout_seconds", api.DEFAULT_TOTAL_TIMEOUT_SECONDS),
            "proxy_mode": configured("proxy_mode", api.DEFAULT_PROXY_MODE),
            "max_output_tokens": configured("max_output_tokens", getattr(api, "DEFAULT_MAX_OUTPUT_TOKENS", 2048)),
            "configuration_validated": configuration is not None,
            "enable_thinking": False, "thinking_strategy": self.thinking_strategy,
            "max_retries": api.MAX_CONNECTION_RETRIES, "sdk_max_retries": 0,
            "transport_policy_version": api.TRANSPORT_POLICY_VERSION,
            "retry_scope": "temporary_connection_errors_only" if api.MAX_CONNECTION_RETRIES else "none",
            "retry_backoff_seconds": list(getattr(api, "RETRY_BACKOFF_SECONDS", (1.0, 2.0))) if api.MAX_CONNECTION_RETRIES else [],
            "total_deadline_enforced": getattr(api, "TOTAL_DEADLINE_ENFORCED", True),
            "observation": "screenshot", "history_limit": HISTORY_LIMIT,
            "history_format": "allowlisted_own_action_json",
            "history_scope": "current_task_only_retained_across_takeover",
            "image_resize": self.image_resize, "image_factor": self.image_factor,
            "image_max_edge": self.image_max_edge, "image_pixel_budget": self.image_pixel_budget,
            "image_transport": "png", "image_overlay": "none",
            "coordinate_space": self.coordinate_space,
            "coordinate_bounds": ("0 <= x < 1000; 0 <= y < 1000"
                if self.coordinate_space == "normalized_1000"
                else "0 <= x < model_width; 0 <= y < model_height"),
            "coordinate_mapping": "floor_per_axis",
            "coordinate_denominator": 1000 if self.coordinate_space == "normalized_1000" else None,
            "protocol": "unique_json_action_v2",
            "format_compatibility": "bare_json_or_single_fenced_or_embedded_object",
            "nonspatial_coordinates": "ignored",
        }

    def validate_configuration(self):
        if self._configuration is None:
            self._configuration = self._api.validate_configuration()

    def validate(self):
        self.validate_configuration()

    @staticmethod
    def _recovery_prompt_fields(goal: str, recovery_context=None):
        if recovery_context is None:
            return goal, None, None, None
        if not isinstance(recovery_context, dict):
            raise TypeError("recovery_context must be a mapping or None")
        scope = recovery_context.get("scope")
        if scope not in {"verification", "execution", "fallback"}:
            raise ValueError(
                "recovery_context scope must be verification, execution, or fallback"
            )
        if scope == "verification":
            task = recovery_context.get("verification")
            if not isinstance(task, dict):
                raise ValueError("verification recovery context is missing its task")
            objective, conditions = (task.get("objective"),
                                    task.get("required_evidence"))
        elif scope == "execution":
            task = recovery_context.get("handoff")
            if not isinstance(task, dict):
                raise ValueError("execution recovery context is missing its handoff")
            objective, conditions = (task.get("remaining_objective"),
                                     task.get("completion_conditions"))
        else:
            # FALLBACK intentionally uses the unchanged original task prompt.
            return goal, None, None, None
        condition_status = recovery_context.get("condition_status", [])
        completion_check_required = recovery_context.get("completion_check_required", False)
        completion_policy = recovery_context.get("completion_policy", "conditions")
        updates_enabled = recovery_context.get("condition_updates_enabled")
        if updates_enabled is not None and type(updates_enabled) is not bool:
            raise TypeError("condition_updates_enabled must be boolean or None")
        if completion_policy not in {"conditions", "native"}:
            raise ValueError("completion_policy must be conditions or native")
        if completion_policy == "native" and completion_check_required:
            raise ValueError("native completion cannot require completion_check")
        if type(completion_check_required) is not bool:
            raise ValueError("completion_check_required must be boolean")
        if not isinstance(condition_status, list):
            raise ValueError("recovery condition_status must be a list")
        if (not isinstance(objective, str) or not objective.strip()
                or not isinstance(conditions, list)):
            raise ValueError("recovery context task fields are invalid")
        if not condition_status:
            condition_status = [{"condition": condition, "status": "pending"}
                                for condition in conditions]
        if scope == "verification":
            guidance = ("Perform only this bounded read-only check. Do not edit, save, delete, "
                        "or treat obtaining evidence as completion of the original task.")
            if recovery_context.get("verification", {}).get("final_confirmation", False):
                guidance = ("Perform only this final read-only confirmation. Do not edit, save, "
                            "or delete task data. Return done when the original task's required "
                            "final state is visible on screen.")
        elif completion_policy == "native":
            guidance = (
                "Execute the recovery objective while preserving every original task requirement. "
                "Check all completion conditions against the visible state yourself and use "
                "the existing done action. Do not add condition_updates or completion_check fields. "
                "Recorded condition statuses are diagnostics, not a prerequisite for completion. "
                "The independent task evaluator decides success."
            )
        else:
            guidance = (
                "Carry out the recovery objective from the current screen while preserving "
                "the original task requirements. When reporting a condition update, use "
                "condition_id, status, and evidence. After a successful action, use "
                "condition_updates to mark a condition [satisfied] only when the latest "
                "screenshot provides visible evidence. Each update must contain condition_id "
                "(c1, c2, ...), status=\"satisfied\", and concise evidence. Use "
                "the JSON extension condition_updates: [{\"condition_id\":\"c1\","
                "\"status\":\"satisfied\",\"evidence\":\"...\"}]. Use "
                "condition_updates: [] when no condition became satisfied; omitting the field "
                "is treated as empty. Do not use any other status. Before returning done, check "
                "every completion_condition yourself. You may include newly satisfied conditions "
                "in condition_updates in the same done response; those claims are applied before "
                "the terminal check. Return done only when every condition in Completion condition "
                "status is marked [satisfied]."
            )
            if completion_check_required:
                guidance += (" When returning done, include a completion_check array with exactly "
                             "one item for every condition in Completion condition status, in order. Each item "
                             "must contain condition_id (c1, c2, ...), status=satisfied, and concise "
                             "visible evidence. Do not return done without this complete check.")
        if scope == "execution" and (updates_enabled is True
                                     or updates_enabled is False and completion_policy != "native"):
            guidance = (
                "Execute the recovery objective while preserving every original task requirement. "
                "Check all completion conditions against the visible state yourself. "
            )
            if updates_enabled:
                guidance += (
                    "Report newly satisfied conditions with the JSON extension \"condition_updates\": "
                    "[{\"condition_id\":\"c1\",\"status\":\"satisfied\",\"evidence\":\"visible evidence\"}]. "
                    "Use [] or omit the field when there are no new claims. Base claims on the current screenshot, "
                    "not predicted effects of the action you are about to perform. "
                    "You may include the last updates in the same done response. "
                )
            else:
                guidance += "Do not output condition_updates. "
            if completion_policy == "native":
                guidance += ("Use the existing done action. Recorded condition statuses are diagnostics, "
                             "not a prerequisite for completion; the independent evaluator decides success.")
            else:
                guidance += "Return done only when every recorded condition is satisfied, including this reply's claims."
            if completion_check_required:
                guidance += (" Include completion_check with one satisfied condition_id and visible evidence "
                             "for every original condition, in its original order.")
        status_lines = []
        pending_conditions = []
        for item in condition_status:
            if (not isinstance(item, dict) or set(item) != {"condition", "status"}
                    or not isinstance(item["condition"], str)
                    or item["status"] not in {"pending", "satisfied", "unverifiable"}):
                raise ValueError("recovery condition_status entries are invalid")
            label = ""
            if updates_enabled is True and scope == "execution":
                if item["condition"] not in conditions:
                    raise ValueError("Condition status is not part of this recovery objective")
                label = f"c{conditions.index(item['condition']) + 1} "
            status_lines.append(f"- {label}[{item['status']}] {item['condition']}")
            if item["status"] == "pending":
                pending_conditions.append(item["condition"])
        if not status_lines:
            status_lines = ["- [pending] No condition status recorded"]
        # Keep action receipts internal so they cannot bypass native history isolation.
        layered_goal = (
            "Original task (final goal and required values):\n" + goal
            + "\n\nA user takeover occurred while the original task was being executed. "
            + "The Planner has provided the recovery objective below."
            + "\n\nCurrent recovery objective (execute this now):\n" + objective
            + "\n\nCompletion condition status:\n" + "\n".join(status_lines)
            + "\n\nExecution guidance:\n- " + guidance
        )
        # A terminal completion_check must cover the original full condition
        # set, including conditions already marked satisfied. Without this,
        # the prompt could ask the model to omit an item that Coordinator
        # still requires for exact ordered coverage.
        prompt_conditions = (conditions if completion_check_required or updates_enabled is True
                             else (pending_conditions or conditions))
        return layered_goal, prompt_conditions, None, scope

    def decide(self, observation: dict, goal: str, history: list, *,
               recovery_context=None, include_recovery_constraints=True,
               allow_condition_updates=False, allow_completion_check=False) -> dict | None:
        from PIL import Image

        self.validate_configuration()
        # FALLBACK resumes the original task with the native baseline prompt.
        # It is a recovery control transition, not a prompt extension.
        prompt_recovery_context = recovery_context
        if (isinstance(recovery_context, dict)
                and recovery_context.get("scope") == "fallback"):
            prompt_recovery_context = None
        request_goal, completion_conditions, constraints, recovery_scope = self._recovery_prompt_fields(
            goal, prompt_recovery_context)
        if type(include_recovery_constraints) is not bool:
            raise TypeError("include_recovery_constraints must be boolean")
        if type(allow_condition_updates) is not bool:
            raise TypeError("allow_condition_updates must be boolean")
        if type(allow_completion_check) is not bool:
            raise TypeError("allow_completion_check must be boolean")
        # Planner constraints are intentionally excluded from the recovery
        # prompt; the original task and completion status are authoritative.
        prompt_constraints = None
        public = public_history(history)
        screenshot = Path(observation["screenshot"])
        original_size = (observation["width"], observation["height"])
        model_size = self.image_size(*original_size)
        coordinate_size = (1000, 1000) if self.coordinate_space == "normalized_1000" else model_size
        baseline_prompt = self.prompt_builder(
            goal, *model_size, public, coordinate_space=self.coordinate_space,
        )
        # Recovery EXECUTE uses the status block as the sole condition list;
        # repeating the raw condition array creates two competing representations.
        prompt_completion_conditions = (
            None if (recovery_scope == "execution"
                     and prompt_recovery_context.get("completion_policy", "conditions") == "conditions"
                     and prompt_recovery_context.get("condition_updates_enabled") is not False)
            else completion_conditions
        )
        request_prompt = self.prompt_builder(
            request_goal, *model_size, public, coordinate_space=self.coordinate_space,
            completion_conditions=prompt_completion_conditions, constraints=prompt_constraints,
            recovery_scope=recovery_scope,
        )
        baseline_prompt_hash = _prompt_sha256(baseline_prompt)
        request_prompt_hash = _prompt_sha256(request_prompt)
        recovery_context_hash = (
            _canonical_json_sha256(prompt_recovery_context)
            if prompt_recovery_context is not None else None
        )
        if prompt_recovery_context is None:
            if request_prompt_hash != baseline_prompt_hash:
                raise ValueError(
                    "Baseline prompt hash changed without recovery_context"
                )
            prompt_hash_delta_source = "none"
        else:
            if request_prompt_hash == baseline_prompt_hash:
                raise ValueError(
                    "Recovery prompt hash did not change despite recovery_context"
                )
            prompt_hash_delta_source = "recovery_context"
        model_image = screenshot.with_name(screenshot.stem + "_model.png")
        resampling = getattr(Image, "Resampling", Image)
        with Image.open(screenshot) as image:
            if image.size != original_size:
                raise ValueError("Public screenshot dimensions differ from the observation")
            image.convert("RGB").resize(model_size, resampling.LANCZOS).save(model_image, "PNG")

        transport_stats = {}
        raw_text = None
        raw_response = None
        raw_text_redacted = False
        result = None
        request_error = None
        parsing = {}
        validation = {"valid": None, "reason": "request_not_completed"}
        try:
            try:
                raw_text = self._api.request_action(
                    str(model_image), request_goal, *model_size, configuration=self._configuration,
                    history=public, allow_long_press=True, allow_drag=True,
                    transport_stats=transport_stats, completion_conditions=prompt_completion_conditions,
                    constraints=prompt_constraints, recovery_scope=recovery_scope,
                )
            except Exception as error:
                request_error = _safe_error(error, transport_stats)
                validation = {"valid": None, "reason": "request_failed"}
                kind = request_error.get("error_kind", request_error["type"])
                status = request_error.get("status_code")
                suffix = f"; HTTP {status}" if status is not None else ""
                for name in ("attempts", "retries", "elapsed_seconds"):
                    if name in request_error:
                        suffix += f"; {name}={request_error[name]:g}"
                raise CloudAgentRequestError(f"{self.name} API request failed: {kind}{suffix}") from None
            try:
                normalized_text = self.normalize_model_output(raw_text, diagnostics=parsing)
                raw_response = self.parse_model_output(normalized_text, diagnostics=parsing)
                # Redact decoded strings too: an escaped key in JSON must not
                # reach device input, the runner trace or subsequent history.
                safe_response = _audit_value(raw_response, getattr(self._configuration, "redaction_key",
                                             getattr(self._configuration, "api_key", "")))
                if safe_response != raw_response:
                    raw_text = json.dumps(safe_response, ensure_ascii=False, allow_nan=False)
                    raw_text_redacted = True
                raw_response = safe_response
                optional_fields = set(self.output_optional_fields)
                if allow_condition_updates and recovery_scope == "execution":
                    optional_fields.add("condition_updates")
                if allow_completion_check and recovery_scope == "execution":
                    optional_fields.add("completion_check")
                result = map_image_pixel_action(
                    raw_response, coordinate_size, original_size,
                    optional_fields=optional_fields,
                    thought_max_chars=self.thought_max_chars,
                )
                validation = {"valid": True, "reason": None}
            except (ValueError, OverflowError) as error:
                validation = {"valid": False,
                              "reason": transport_stats.get("model_output_status") or str(error)}
        finally:
            audit = {
                "adapter": self.descriptor, "transport": transport_stats,
                "request_prompt": request_prompt,
                "baseline_prompt": baseline_prompt,
                "baseline_prompt_sha256": baseline_prompt_hash,
                "request_prompt_sha256": request_prompt_hash,
                "recovery_context_present": prompt_recovery_context is not None,
                "recovery_context_sha256": recovery_context_hash,
                "prompt_hash_delta_source": prompt_hash_delta_source,
                "request_error": request_error, "parsing": parsing,
                "original_size": list(original_size), "model_size": list(model_size),
                "coordinate_bounds": {"x": [0, coordinate_size[0] - 1], "y": [0, coordinate_size[1] - 1]},
                "axis_scale": {
                    axis: {"numerator": original_size[index], "denominator": coordinate_size[index],
                           "factor": original_size[index] / coordinate_size[index]}
                    for index, axis in enumerate(("x", "y"))
                },
                "model_input_file": str(model_image), "raw_text": raw_text,
                "raw_text_redacted": raw_text_redacted,
                "raw_response": raw_response, "mapped_decision": result, "validation": validation,
            }
            secret = getattr(self._configuration, "redaction_key", getattr(self._configuration, "api_key", ""))
            for filename, value in ((f"{self.name}_transport.json", transport_stats),
                                    (f"{self.name}_coordinates.json", audit)):
                (screenshot.parent / filename).write_text(
                    json.dumps(_audit_value(value, secret), ensure_ascii=False, indent=2,
                               allow_nan=False) + "\n", encoding="utf-8",
                )
        return result

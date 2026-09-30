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


def map_image_pixel_action(result, model_size, original_size) -> dict:
    """Validate before mapping, without guesses, clipping or action repair."""
    if not isinstance(result, dict):
        raise ValueError("Action must be a JSON object")
    result = dict(result)
    kind = result.get("action")
    if not isinstance(kind, str) or kind not in ACTION_FIELDS:
        raise ValueError("Action must use an exact name from the shared GUI action set")
    extra = set(result) - ACTION_FIELDS[kind] - {"action", "target", "thought"}
    if extra:
        raise ValueError(f"Unexpected fields for {kind}: {sorted(extra)}")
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
            "protocol_version": PROTOCOL_VERSION,
            "protocol_sha256": protocol_sha256(self.coordinate_space),
            "output_constraint": self.output_constraint, "message_order": self.message_order,
            "allowed_actions": list(ACTION_FIELDS),
            "long_press_enabled": True, "drag_enabled": True,
            "drag_backend": "appium_w3c_touch",
            "model": configured("model", api.DEFAULT_MODEL),
            "base_url": configured("base_url", api.DEFAULT_BASE_URL),
            "timeout_seconds": configured("timeout_seconds", api.DEFAULT_TIMEOUT_SECONDS),
            "total_timeout_seconds": configured("total_timeout_seconds", api.DEFAULT_TOTAL_TIMEOUT_SECONDS),
            "proxy_mode": configured("proxy_mode", api.DEFAULT_PROXY_MODE),
            "max_output_tokens": configured("max_output_tokens", 2048),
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

    def decide(self, observation: dict, goal: str, history: list) -> dict | None:
        from PIL import Image

        self.validate_configuration()
        screenshot = Path(observation["screenshot"])
        original_size = (observation["width"], observation["height"])
        model_size = self.image_size(*original_size)
        coordinate_size = (1000, 1000) if self.coordinate_space == "normalized_1000" else model_size
        model_image = screenshot.with_name(screenshot.stem + "_model.png")
        with Image.open(screenshot) as image:
            if image.size != original_size:
                raise ValueError("Public screenshot dimensions differ from the observation")
            image.convert("RGB").resize(model_size, Image.Resampling.LANCZOS).save(model_image, "PNG")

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
                    str(model_image), goal, *model_size, configuration=self._configuration,
                    history=public_history(history), allow_long_press=True, allow_drag=True,
                    transport_stats=transport_stats,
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
                raw_response = parse_action(raw_text, diagnostics=parsing)
                # Redact decoded strings too: an escaped key in JSON must not
                # reach device input, the runner trace or subsequent history.
                safe_response = _audit_value(raw_response, getattr(self._configuration, "api_key", ""))
                if safe_response != raw_response:
                    raw_text = json.dumps(safe_response, ensure_ascii=False, allow_nan=False)
                    raw_text_redacted = True
                raw_response = safe_response
                result = map_image_pixel_action(raw_response, coordinate_size, original_size)
                validation = {"valid": True, "reason": None}
            except (ValueError, OverflowError) as error:
                validation = {"valid": False,
                              "reason": transport_stats.get("model_output_status") or str(error)}
        finally:
            audit = {
                "adapter": self.descriptor, "transport": transport_stats,
                "request_prompt_sha256": hashlib.sha256(action_prompt(
                    goal, *model_size, public_history(history), coordinate_space=self.coordinate_space
                ).encode("utf-8")).hexdigest(),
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
            secret = getattr(self._configuration, "api_key", "")
            for filename, value in ((f"{self.name}_transport.json", transport_stats),
                                    (f"{self.name}_coordinates.json", audit)):
                (screenshot.parent / filename).write_text(
                    json.dumps(_audit_value(value, secret), ensure_ascii=False, indent=2,
                               allow_nan=False) + "\n", encoding="utf-8",
                )
        return result

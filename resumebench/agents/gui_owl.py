"""GUI-Owl 1.5 native mobile_use actions and private own-task visual history."""
from __future__ import annotations

from decimal import Decimal
import json
import math
from pathlib import Path
import re

from resumebench.agents.phonebuddy import APP_PACKAGES, _unique_object, _nonfinite_constant
from resumebench.agents.qwen import _audit_json
from resumebench.devices.android import validate_action
from resumebench.devices.keycodes import normalize_key
from resumebench.models import api_method_gui_owl as api


_PACKAGE = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+")


def parse_tool_call(raw_text):
    """Require the native Action line and exactly one strict JSON tool call."""
    if not isinstance(raw_text, str) or not raw_text.strip():
        raise ValueError("Completion must contain nonempty native Action/tool_call text")
    # Parse framing independently from JSON strings. A quoted tag is data,
    # not another tool invocation; '<' and '>' also occur in UI labels.
    prefix, opening, body = raw_text.partition("<tool_call>")
    match = re.fullmatch(r"\s*Action:[ \t]*([^\r\n]+?)\s*", prefix)
    if not opening or match is None or not match[1].strip():
        raise ValueError("Completion must follow the native Action then JSON tool_call layout")

    def finite_float(value):
        result = float(value)
        if not math.isfinite(result):
            _nonfinite_constant(value)
        return result

    decoder = json.JSONDecoder(object_pairs_hook=_unique_object, parse_constant=_nonfinite_constant,
                               parse_float=finite_float)
    body = body.lstrip()
    call, end = decoder.raw_decode(body)
    if re.fullmatch(r"\s*</tool_call>\s*", body[end:]) is None:
        raise ValueError("Completion must contain exactly one complete tool_call without trailing text")
    if (not isinstance(call, dict) or set(call) != {"name", "arguments"}
            or call["name"] != "mobile_use" or not isinstance(call["arguments"], dict)):
        raise ValueError("Tool call requires exactly mobile_use name and arguments object")
    return call, match[1].strip()


def _seconds(value):
    if type(value) not in (int, float):
        raise ValueError("time must be finite positive seconds")
    try:
        valid = value > 0 and math.isfinite(value)
    except OverflowError:
        valid = False
    if not valid:
        raise ValueError("time must be finite positive seconds")
    return value


def map_mobile_use_action(call, original_size):
    """Validate 0..1000 first, then map to original display pixels.

    Native int(c / 1000 * axis) is preserved except the valid 1000 endpoint
    maps to the last pixel. This explicit endpoint rule never repairs an
    out-of-range model coordinate and never infers a coordinate space.
    """
    validate_action({"action": "done"}, *original_size, allow_done=True)
    if (not isinstance(call, dict) or set(call) != {"name", "arguments"}
            or call["name"] != "mobile_use" or not isinstance(call["arguments"], dict)):
        raise ValueError("Tool call requires exactly mobile_use name and arguments object")
    args = call["arguments"]
    kind = args.get("action")
    fields = {"key": {"text"}, "click": {"coordinate"},
              "long_press": {"coordinate", "time"}, "swipe": {"coordinate", "coordinate2"},
              "type": {"text"}, "system_button": {"button"}, "open": {"text"},
              "wait": {"time"}, "answer": {"text"}, "interact": {"text"}, "terminate": {"status"}}
    if not isinstance(kind, str) or kind not in fields:
        raise ValueError("Unsupported mobile_use action; no local tool extensions are enabled")
    if set(args) != fields[kind] | {"action"}:
        raise ValueError(f"mobile_use {kind} has missing or unexpected fields")

    def point(name):
        values = args[name]
        if not isinstance(values, list) or len(values) != 2:
            raise ValueError(f"{name} must be a two-item coordinate list")
        result = []
        for index, value in enumerate(values):
            if (type(value) not in (int, float) or not 0 <= value <= 1000
                    or not math.isfinite(value)):
                raise ValueError("Coordinates must be finite numbers within 0..1000")
            result.append(min(int(value / 1000 * original_size[index]), original_size[index] - 1))
        return result

    if kind == "click":
        action = {"action": "tap", "coords": point("coordinate")}
    elif kind == "key":
        action = {"action": "keyevent", "coords": [], "key": normalize_key(args["text"])}
    elif kind == "long_press":
        duration = Decimal(str(_seconds(args["time"]))) * 1000
        if duration != duration.to_integral_value():
            raise ValueError("long_press time must resolve to integer milliseconds")
        action = {"action": "long_press", "coords": point("coordinate"), "duration_ms": int(duration)}
    elif kind == "swipe":
        action = {"action": "swipe", "coords": point("coordinate") + point("coordinate2"), "duration_ms": 800}
    elif kind == "type":
        action = {"action": "text", "coords": [], "input_text": args["text"]}
    elif kind == "system_button":
        buttons = {"Back": {"action": "back"}, "Home": {"action": "home"},
                   "Menu": {"action": "keyevent", "key": "APP_SWITCH"},
                   "Enter": {"action": "keyevent", "key": "ENTER"}}
        if not isinstance(args["button"], str) or args["button"] not in buttons:
            raise ValueError("system_button requires Back, Home, Menu or Enter")
        action = {**buttons[args["button"]], "coords": []}
    elif kind == "open":
        package = args["text"]
        if not isinstance(package, str):
            raise ValueError("open text must be a public app name or Android package")
        package = APP_PACKAGES.get(package.casefold(), package)
        if not _PACKAGE.fullmatch(package):
            raise ValueError("open requires a public supported app name or dotted Android package; no LLM resolver")
        action = {"action": "launch_app", "coords": [], "package": package}
    elif kind == "wait":
        action = {"action": "wait", "coords": [], "seconds": _seconds(args["time"])}
    elif kind == "answer":
        # Native answer ends the episode, just like the upstream mobile runner.
        # Its text is a user-facing response, never device input or a score.
        # Empty strings are valid in the native schema (no minLength).
        if not isinstance(args["text"], str):
            raise ValueError("answer text must be a string")
        action = {"action": "done", "coords": [], "reason": args["text"]}
    elif kind == "terminate":
        status = args["status"]
        if not isinstance(status, str) or status not in {"success", "failure"}:
            raise ValueError("terminate status must be success or failure")
        action = {"action": "done" if status == "success" else "fail", "coords": []}
    else:
        reason = {"interact": "live-user interaction is unsupported during benchmark execution"}[kind]
        raise ValueError(f"mobile_use {kind} is unsupported: {reason}")
    try:
        validate_action(action, *original_size, allow_done=True)
    except OverflowError:
        raise ValueError("Action duration exceeds the finite execution range") from None
    return action


def _image_evidence(image):
    if image is None:
        return None
    return {"file": image.path, "original_size": list(image.original_size),
            "request_size": list(image.request_size), "request_png_sha256": image.sha256}


class GUIOwlAgent:
    def __init__(self):
        self._configuration = None
        self._context = []
        self._goal = None

    @property
    def descriptor(self):
        configuration = self._configuration or api.GUIOwlConfiguration()
        return {
            "name": "gui_owl", "adapter_version": 4,
            "model": configuration.model, "base_url": configuration.base_url,
            "timeout_seconds": configuration.timeout_seconds, "max_tokens": configuration.max_tokens,
            "temperature": api.TEMPERATURE, "top_p": api.TOP_P, "top_k": api.TOP_K,
            "generation_parameters_source": "pinned_checkpoint_generation_config; local_explicit_max_tokens",
            "max_retries": 0, "configuration_validated": self._configuration is not None,
            "prompt_sha256": api.PROMPT_SHA256, "upstream_commit": api.UPSTREAM_COMMIT,
            "default_checkpoint_revision": api.MODEL_REVISION,
            "protocol": "single_native_Action_mobile_use_json_tool_call",
            "observation": "screenshot", "image_transport": "png",
            "image_resize": "native_smart_resize_factor_28", "image_factor": api.IMAGE_FACTOR,
            "image_min_pixels": api.IMAGE_MIN_PIXELS, "image_max_pixels": api.IMAGE_MAX_PIXELS,
            "image_overlay": "none", "vision_preprocessing": "server_model_processor_after_native_resize",
            "history_limit": None, "history_image_limit": api.HISTORY_IMAGES + 1,
            "history_format": "four_own_image_output_pairs_plus_current; older_own_Action_prose",
            "history_scope": "current_task_only_retained_across_takeover",
            "date_source": "public_goal_only_no_host_date",
            "coordinate_space": "normalized_1000", "coordinate_denominator": 1000,
            "coordinate_bounds": "finite numbers, 0 <= x <= 1000; 0 <= y <= 1000",
            "coordinate_mapping": "min(int(c / 1000 * original_axis_size), original_axis_size - 1); validate first",
            "drag_enabled": False, "unsupported_actions": ["key", "interact", "drag"],
            "completion_policy": "native_answer_and_terminate_success_end_with_independent_scoring; terminate_failure_fails",
            "upstream_differences": {
                "coordinates": "map to original display, not upstream factor16-resized axes; 1000 maps to last pixel",
                "androidworld_protocol": "mobile_use source uses denominator1000; AndroidWorld999 mapper not used",
                "sampling": "explicit pinned HF temperature0.6/top_p0.95/top_k40; upstream wrapper omits parameters",
                "max_tokens": {"upstream": "omitted", "resumebench": configuration.max_tokens},
                "timeout_seconds": {"upstream": 30, "resumebench": configuration.timeout_seconds},
                "retries": "single request, SDK retries disabled; upstream wrapper retries",
                "parser": "native Action line plus one decoded JSON call; tags inside JSON strings are data; no output repair or fallback",
                "date": "public goal only; omit the mobile demo host date, as in upstream AndroidWorld",
                "execution": "honor long_press/wait time; answer and terminate success end for independent scoring; terminate failure fails; Menu/Enter supported; shared device validation",
                "text": "shared device validator accepts printable ASCII only and rejects literal %s",
                "open": "PhoneBuddy public app aliases or dotted package; no cloud name resolver",
                "unsupported": "interact fails validation; key supports one API31 key; no fabricated drag tool",
                "history": "valid own decisions only; snapshot prior images; reject hidden runner fields",
                "decision_budget": "shared ResumeBench budget, not an upstream evaluation score",
            },
        }

    def validate_configuration(self):
        if self._configuration is None:
            self._configuration = api.validate_configuration()

    def validate(self):
        self.validate_configuration()

    def reset(self):
        """Clear task memory, including screenshots, while retaining configuration."""
        self._context = []
        self._goal = None

    def decide(self, observation, goal, history):
        self.validate_configuration()
        if not isinstance(history, list):
            raise ValueError("Agent history must be a list")
        # Runner begins each task with empty own history, even for identical
        # goals. Its values are NEVER serialized or copied into model context.
        if not history or goal != self._goal:
            self._context = []
        self._goal = goal
        screenshot = Path(observation["screenshot"])
        size = (observation["width"], observation["height"])
        validate_action({"action": "done"}, *size, allow_done=True)
        image = api.encode_screenshot(screenshot, expected_size=size)
        input_history = list(self._context)
        raw_text = api.request_action(str(screenshot), goal, configuration=self._configuration,
                                      history=input_history, current_image=image)
        call = None
        try:
            call, target = parse_tool_call(raw_text)
            decision = map_mobile_use_action(call, size)
            decision["target"] = target
            self._context.append({"output": raw_text, "image": image})
            # Keep complete own text, but release images outside the native
            # window. Copy records so the request's audit view stays stable.
            self._context = [{"output": item["output"],
                              "image": item["image"] if i >= len(self._context) - api.HISTORY_IMAGES else None}
                             for i, item in enumerate(self._context)]
            validation = {"valid": True, "reason": None}
        except (ValueError, OverflowError) as error:
            decision = None
            validation = {"valid": False, "reason": str(error)}
        audit = {
            "adapter": self.descriptor, "original_size": list(size),
            "request_image_size": list(image.request_size), "model_input_file": str(screenshot),
            "vision_processor_size": None, "vision_processor_size_source": "not_exposed_by_chat_completions",
            "coordinate_bounds": {"x": [0, 1000], "y": [0, 1000]},
            "current_image": _image_evidence(image),
            "native_history": [{"output": item["output"], "image": _image_evidence(item["image"])}
                               for item in input_history],
            "raw_text": raw_text, "raw_response": call, "mapped_decision": decision,
            "validation": validation,
        }
        evidence = api.sanitize_evidence(_audit_json(audit), self._configuration)
        (screenshot.parent / "gui_owl_coordinates.json").write_text(
            json.dumps(evidence, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        return decision

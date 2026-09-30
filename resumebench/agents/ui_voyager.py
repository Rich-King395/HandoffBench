"""UI-Voyager native mobile_use protocol with an explicit display mapping."""
from __future__ import annotations

from decimal import Decimal
import json
import hashlib
import math
from pathlib import Path
import re

from resumebench.models.api_method_ui_voyager import (
    DEFAULT_BASE_URL, DEFAULT_MODEL, DEFAULT_TIMEOUT_SECONDS, DEFAULT_MAX_TOKENS,
    TEMPERATURE, TOP_P, TOP_K, PROMPT_SHA256, EFFECTIVE_PROMPT_SHA256,
    PROMPT_LOADING_RULE, UPSTREAM_COMMIT, HISTORY_LIMIT, runtime_system_prompt,
)
from resumebench.agents.qwen import _audit_json
from resumebench.devices.android import validate_action


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Tool-call JSON contains duplicate keys")
        result[key] = value
    return result


def _nonfinite_constant(_value):
    raise ValueError("Tool-call JSON contains a nonfinite number")


def parse_tool_call(raw_text) -> dict:
    """Parse exactly one native call, without JSON repair or fallback actions.

    Thought/Action prose may precede the call in the native layout. A lone
    tool_call is also parseable, as in the official executor. Multiple calls,
    code fences, trailing text and an alternate action protocol are rejected.
    """
    if not isinstance(raw_text, str):
        raise ValueError("Completion did not contain a tool-call text")
    if raw_text.count("<tool_call>") != 1 or raw_text.count("</tool_call>") != 1:
        raise ValueError("Completion must contain exactly one tool_call")
    match = re.fullmatch(r"\s*(.*?)<tool_call>\s*(.*?)\s*</tool_call>\s*", raw_text, re.DOTALL)
    if match is None:
        raise ValueError("Completion has text after its tool_call")
    prefix = match.group(1).strip()
    if prefix and re.fullmatch(r"Thought:\s*.+?\s+Action:\s*.+", prefix, re.DOTALL) is None:
        raise ValueError("Tool call must follow the native Thought/Action layout")
    result = json.loads(match.group(2), object_pairs_hook=_unique_object,
                        parse_constant=_nonfinite_constant)
    if not isinstance(result, dict):
        raise ValueError("Tool call must be a JSON object")
    return result


def _seconds(value):
    if type(value) not in (int, float):
        raise ValueError("time must be a finite positive number of seconds")
    try:
        valid = math.isfinite(value) and value > 0
    except OverflowError:
        valid = False
    if not valid:
        raise ValueError("time must be a finite positive number of seconds")
    return value


def map_mobile_use_action(call, original_size) -> dict:
    """Map integer 0..999 coordinates onto each closed pixel interval.

    Upstream round(c / 999 * size) sends 999 outside the display. ResumeBench
    explicitly uses round(c * (size - 1) / 999), including the last pixel.
    This is a documented protocol adaptation, never inferred/clipped output.
    """
    validate_action({"action": "done"}, *original_size, allow_done=True)
    if not isinstance(call, dict) or set(call) != {"name", "arguments"}:
        raise ValueError("Tool call requires exactly name and arguments")
    if call["name"] == "mobile_drag":
        arguments = call["arguments"]
        required = {"coordinate", "coordinate2"}
        if (not isinstance(arguments, dict) or not required <= set(arguments)
                or set(arguments) - required - {"duration_ms", "hold_ms"}):
            raise ValueError("mobile_drag requires coordinate/coordinate2 and optional duration_ms/hold_ms")
        coords = []
        for name in ("coordinate", "coordinate2"):
            values = arguments[name]
            if (not isinstance(values, list) or len(values) != 2
                    or any(type(v) is not int or not 0 <= v <= 999 for v in values)):
                raise ValueError("mobile_drag coordinates must be two integer 0..999 values")
            coords.extend(round(v * (original_size[i] - 1) / 999) for i, v in enumerate(values))
        result = {"action": "drag", "coords": coords,
                  **{k: arguments[k] for k in ("duration_ms", "hold_ms") if k in arguments}}
        validate_action(result, *original_size, allow_done=True)
        return result
    if call["name"] != "mobile_use":
        raise ValueError("Only mobile_use and the local mobile_drag extension are supported")
    arguments = call["arguments"]
    if not isinstance(arguments, dict) or not isinstance(arguments.get("action"), str):
        raise ValueError("mobile_use arguments must contain an action string")
    kind = arguments["action"]
    fields = {
        "click": {"coordinate"}, "long_press": {"coordinate", "time"},
        "swipe": {"coordinate", "coordinate2"}, "type": {"text"},
        "answer": {"text"}, "system_button": {"button"},
        "wait": {"time"}, "terminate": {"status"},
    }
    if kind not in fields:
        raise ValueError("Unsupported mobile_use action")
    if set(arguments) != fields[kind] | {"action"}:
        raise ValueError(f"mobile_use {kind} has missing or unexpected fields")

    def point(name):
        coordinates = arguments[name]
        if not isinstance(coordinates, list) or len(coordinates) != 2:
            raise ValueError(f"{name} must be a two-item JSON list")
        if any(type(value) is not int or not 0 <= value <= 999 for value in coordinates):
            raise ValueError(f"{name} must contain integers within 0..999")
        return [round(value * (original_size[index] - 1) / 999)
                for index, value in enumerate(coordinates)]

    if kind == "click":
        result = {"action": "tap", "coords": point("coordinate")}
    elif kind == "long_press":
        duration = Decimal(str(_seconds(arguments["time"]))) * 1000
        if duration != duration.to_integral_value():
            raise ValueError("long_press time must resolve to an integer number of milliseconds")
        result = {"action": "long_press", "coords": point("coordinate"), "duration_ms": int(duration)}
    elif kind == "swipe":
        result = {"action": "swipe", "coords": point("coordinate") + point("coordinate2")}
    elif kind == "type":
        result = {"action": "text", "coords": [], "input_text": arguments["text"]}
    elif kind == "system_button":
        buttons = {"Back": {"action": "back", "coords": []},
                   "Home": {"action": "home", "coords": []},
                   "Menu": {"action": "keyevent", "coords": [], "key": "APP_SWITCH"},
                   "Enter": {"action": "keyevent", "coords": [], "key": "ENTER"}}
        button = arguments["button"]
        if not isinstance(button, str) or button not in buttons:
            raise ValueError("system_button requires Back, Home, Menu or Enter")
        result = buttons[button]
    elif kind == "wait":
        result = {"action": "wait", "coords": [], "seconds": _seconds(arguments["time"])}
    elif kind == "terminate":
        status = arguments["status"]
        if not isinstance(status, str) or status not in {"success", "failure"}:
            raise ValueError("terminate status must be success or failure")
        result = {"action": "done" if status == "success" else "fail", "coords": []}
    else:
        raise ValueError("answer is unsupported for ResumeBench's current GUI operation tasks")
    try:
        validate_action(result, *original_size, allow_done=True)
    except OverflowError:
        raise ValueError("Action duration exceeds the finite execution range") from None
    return result


def native_action_description(response: str) -> str:
    """Extract the own-action summary as in the pinned upstream QwenAgent."""
    for tag in ("action", "conclusion"):
        if f"<{tag}>" in response:
            content = response.split(f"<{tag}>")[1].strip('\n')
            if f"</{tag}>" in content:
                content = content.split(f"</{tag}>")[0].strip('\n')
            else:
                content = content.split('\n')[0]
            if content:
                return content
    if "Action:" in response:
        content = response.split("Action:", 1)[1].split('\n', 1)[0].strip()
        if content:
            return content
    return response[:200]


class UIVoyagerAgent:
    def __init__(self):
        self._configuration = None
        self._history: list[str] = []
        self._goal: str | None = None

    @property
    def descriptor(self):
        configuration = self._configuration
        return {
            "name": "ui_voyager", "adapter_version": 3,
            "drag_enabled": True, "drag_backend": "appium_w3c_touch",
            "model": configuration.model if configuration else DEFAULT_MODEL,
            "base_url": configuration.base_url if configuration else DEFAULT_BASE_URL,
            "timeout_seconds": configuration.timeout_seconds if configuration else DEFAULT_TIMEOUT_SECONDS,
            "max_tokens": configuration.max_tokens if configuration else DEFAULT_MAX_TOKENS,
            "temperature": TEMPERATURE, "top_p": TOP_P, "top_k": TOP_K,
            "configuration_validated": configuration is not None, "max_retries": 0,
            "observation": "screenshot", "history_limit": HISTORY_LIMIT,
            "history_format": "native_action_prose",
            "history_step_numbering": "absolute_valid_own_action_index",
            "history_scope": "current_task_only_retained_across_takeover",
            "image_resize": "none", "image_overlay": "none",
            "image_transport": "original_png", "vision_preprocessing": "server_model_processor",
            "protocol": "single_mobile_use_or_mobile_drag_tool_call", "coordinate_space": "normalized_999",
            "coordinate_bounds": "0 <= x <= 999; 0 <= y <= 999; integers only",
            "coordinate_mapping": "round(c * (axis_size - 1) / 999)",
            "coordinate_denominator": 999, "answer_policy": "reject_unsupported_task_kind",
            "prompt_archive_sha256": PROMPT_SHA256, "prompt_native_effective_sha256": EFFECTIVE_PROMPT_SHA256,
            "prompt_effective_sha256": hashlib.sha256(runtime_system_prompt().encode("utf-8")).hexdigest(),
            "prompt_loading_rule": PROMPT_LOADING_RULE, "upstream_commit": UPSTREAM_COMMIT,
            "upstream_differences": {
                "local_tools": ["mobile_drag"],
                "coordinate_mapping": "upstream round(c / 999 * axis_size) can exceed bounds",
                "max_tokens": {"upstream": 16384, "resumebench": configuration.max_tokens if configuration else DEFAULT_MAX_TOKENS},
                "max_retries": {"upstream": 3, "resumebench": 0},
            },
        }

    def validate_configuration(self):
        if self._configuration is None:
            from resumebench.models.api_method_ui_voyager import validate_configuration
            self._configuration = validate_configuration()

    def validate(self):
        self.validate_configuration()

    def reset(self):
        """Forget the previous task, keeping the validated service configuration."""
        self._history.clear()
        self._goal = None

    def decide(self, observation: dict, goal: str, history: list) -> dict | None:
        from resumebench.models.api_method_ui_voyager import request_action
        from PIL import Image

        self.validate_configuration()
        if not isinstance(history, list):
            raise ValueError("Public own-action history must be a list")
        # The runner resets each task, but direct adapter callers also signal
        # a fresh task with an empty history. Never rebuild native memory from
        # the runner's five-action window or ingest its private metadata.
        if not history or self._goal != goal:
            self.reset()
            self._goal = goal
        input_history = list(self._history)
        screenshot = Path(observation["screenshot"])
        original_size = (observation["width"], observation["height"])
        validate_action({"action": "done"}, *original_size, allow_done=True)
        with Image.open(screenshot) as image:
            if image.size != original_size:
                raise ValueError("Public screenshot dimensions differ from the observation")
            if image.format != "PNG":
                raise ValueError("UI-Voyager requires the original public PNG screenshot")
        raw_text = request_action(str(screenshot), goal, *original_size,
                                  configuration=self._configuration, history=input_history)
        raw_response = None
        try:
            raw_response = parse_tool_call(raw_text)
            result = map_mobile_use_action(raw_response, original_size)
            prefix = raw_text.split("<tool_call>", 1)[0].strip()
            if prefix:
                metadata = re.fullmatch(r"Thought:\s*(.+?)\s+Action:\s*(.+)", prefix, re.DOTALL)
                result.update(thought=metadata.group(1).strip(), target=metadata.group(2).strip())
            validation = {"valid": True, "reason": None}
            # Device execution is owned by the runner; an execution error ends
            # that run, so this pending valid action cannot become input to a
            # subsequent decision after a failed execution. Invalid output is
            # never appended and still consumes the normal decision budget.
            self._history.append(native_action_description(raw_text))
        except ValueError as error:
            result = None
            validation = {"valid": False, "reason": str(error)}
        audit = {
            "adapter": self.descriptor, "original_size": list(original_size),
            "request_image_size": list(original_size), "model_input_file": str(screenshot),
            "vision_processor_size": None, "vision_processor_size_source": "not_exposed_by_chat_completions",
            "coordinate_bounds": {"x": [0, 999], "y": [0, 999]},
            "axis_scale": {axis: {"numerator": original_size[index] - 1, "denominator": 999,
                                   "factor": (original_size[index] - 1) / 999}
                           for index, axis in enumerate(("x", "y"))},
            "raw_text": raw_text, "raw_response": raw_response,
            "native_history": input_history[-HISTORY_LIMIT:],
            "history_start_step": len(input_history) - min(len(input_history), HISTORY_LIMIT) + 1,
            "history_total_actions": len(input_history),
            "mapped_decision": result, "validation": validation,
        }
        (screenshot.parent / "ui_voyager_coordinates.json").write_text(
            json.dumps(_audit_json(audit), ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        return result

"""UI-Venus-2's native function text, full reasoning history and 1000 scale."""
from __future__ import annotations

import ast
from copy import deepcopy
import math
from pathlib import Path
import re

from resumebench.agents.phonebuddy import APP_PACKAGES
from resumebench.devices.android import validate_action
from resumebench.models import api_method_ui_venus as api


_ACTION_FIELDS = {
    "Click": {"point"}, "DoubleClick": {"point"}, "LongPress": {"point"},
    "Swipe": {"start", "end"}, "Drag": {"start", "end"},
    "Type": {"content"}, "LaunchApp": {"app"}, "Wait": set(),
    "CallUser": {"content"}, "GetScreenshot": set(), "PressBack": set(),
    "PressHome": set(), "PressEnter": set(), "PressRecent": set(),
    "Answer": {"content"}, "Finished": {"content"},
}


def parse_completion(raw):
    """Parse one literal call; never eval, repair or execute model code."""
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("UI-Venus completion must be nonempty text")
    text = re.sub(r"(?:<\|im_end\|>|<\|endoftext\|>)+$", "", raw.strip()).strip()
    match = re.fullmatch(r"(?:<think>(?P<thought>.*?)</think>\s*)?<action>(?P<call>.*)</action>",
                         text, re.DOTALL)
    if match is None:
        raise ValueError("UI-Venus requires one complete native action block")
    try:
        expression = match["call"].strip()
        try:
            call = ast.parse(expression, mode="eval").body
        except SyntaxError:
            # Upstream escapes literal line breaks in model-generated strings.
            expression = expression.replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")
            call = ast.parse(expression, mode="eval").body
        if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name) or call.args:
            raise ValueError("UI-Venus action must be one named call with keyword arguments")
        arguments = {}
        for keyword in call.keywords:
            if keyword.arg is None or keyword.arg in arguments:
                raise ValueError("UI-Venus action has expanded or duplicate arguments")
            arguments[keyword.arg] = ast.literal_eval(keyword.value)
    except (SyntaxError, TypeError, RecursionError):
        raise ValueError("UI-Venus action must contain literal keyword arguments") from None
    return {"name": call.func.id, "arguments": arguments, "thought": match["thought"] or ""}


def map_ui_venus_action(call, original_size):
    if not isinstance(call, dict) or set(call) != {"name", "arguments", "thought"}:
        raise ValueError("Invalid parsed UI-Venus action")
    name, args = call["name"], call["arguments"]
    if not isinstance(name, str) or name not in _ACTION_FIELDS or not isinstance(args, dict):
        raise ValueError("Unknown UI-Venus action")
    expected = _ACTION_FIELDS[name]
    # Upstream permits an omitted content argument to mean empty text.
    if set(args) != expected and not (expected == {"content"} and not args):
        raise ValueError("Unexpected or missing UI-Venus action arguments")
    width, height = original_size
    validate_action({"action": "done"}, width, height, allow_done=True)

    def point(key):
        value = args[key]
        if not isinstance(value, (list, tuple)) or len(value) != 2:
            raise ValueError("UI-Venus point requires two coordinates")
        if any(type(c) not in (int, float) or not math.isfinite(c) or not 0 <= c < 1000 for c in value):
            raise ValueError("UI-Venus coordinates must be finite numbers in [0, 1000)")
        return [int(value[0] / 1000 * width), int(value[1] / 1000 * height)]

    action = {"coords": []}
    if name in {"Click", "DoubleClick", "LongPress"}:
        action.update(action={"Click": "tap", "DoubleClick": "double_tap", "LongPress": "long_press"}[name],
                      coords=point("point"))
        if name == "LongPress":
            action["duration_ms"] = 500
    elif name in {"Swipe", "Drag"}:
        action.update(action="drag" if name == "Drag" else "swipe", coords=point("start") + point("end"))
        if name == "Drag":
            action.update(duration_ms=1000, hold_ms=600)
        else:
            x1, y1, x2, y2 = action["coords"]
            action["duration_ms"] = max(1000, min(((x2-x1)**2 + (y2-y1)**2) // 1000, 2000))
    elif name in {"Type", "CallUser", "Answer", "Finished"}:
        content = args.get("content", "")
        if not isinstance(content, str):
            raise ValueError("UI-Venus content must be text")
        if name == "Type":
            action.update(action="replace_text", input_text=content)
        else:
            # Upstream Answer is a CallUser stop, not a success declaration.
            action.update(action="done" if name == "Finished" else "fail", reason=name, meaning=content)
    elif name == "LaunchApp":
        app = args["app"]
        if not isinstance(app, str):
            raise ValueError("UI-Venus app must be a public app name or package")
        action.update(action="launch_app", package=APP_PACKAGES.get(app.casefold(), app))
    elif name == "Wait":
        action.update(action="wait", seconds=1)
    elif name == "GetScreenshot":
        action["action"] = "save_screenshot"
    elif name in {"PressBack", "PressHome"}:
        action["action"] = "back" if name == "PressBack" else "home"
    else:
        action.update(action="keyevent", key="ENTER" if name == "PressEnter" else "APP_SWITCH")
    if call["thought"]:
        action["thought"] = call["thought"]
    validated = validate_action(action, width, height, allow_done=True)
    # Leave host settling to Runner, matching the existing native adapters.
    validated.pop("wait_seconds")
    return validated


class UIVenusAgent:
    def __init__(self, configuration=None):
        self._configuration = configuration
        self._history = []
        self._goal = None

    @property
    def descriptor(self):
        config = self._configuration or api.UIVenusConfiguration()
        return {"name": "ui_venus", "adapter_version": 1, "model": config.model,
                "base_url": config.base_url, "timeout_seconds": config.timeout_seconds,
                "max_tokens": config.max_tokens, "max_retries": 0,
                "configuration_validated": self._configuration is not None,
                "protocol": "ui_venus_2_native_function_text", "coordinate_space": "normalized_1000",
                "coordinate_mapping": "int(c / 1000 * axis_size)", "coordinate_bounds": "0 <= c < 1000",
                "image_transport": "original_png", "image_resize": "none", "image_overlay": "none",
                "history_format": "full_native_reasoning_and_action", "history_images": api.HISTORY_IMAGES,
                "history_scope": "current_task_only_retained_across_takeover", "history_limit": None,
                "temperature": api.TEMPERATURE, "repetition_penalty": 1.05, "frequency_penalty": 0.3,
                "prompt_sha256": api.PROMPT_SHA256, "upstream_commit": api.UPSTREAM_COMMIT,
                "sampling_profile": "model_card_agentic_temperature_reference_client_penalties",
                "requires_backend": "appium_for_replace_text_drag_double_tap",
                "native_stop_policy": "Finished=done; CallUser/Answer=fail; independent_scoring",
                "upstream_differences": ["zero_retries", "continuous_drag", "exact_text_no_fullwidth_rewrite",
                                         "public_app_aliases", "strict_single_literal_call"]}

    def validate_configuration(self):
        if self._configuration is None:
            self._configuration = api.validate_configuration()

    def validate(self):
        self.validate_configuration()

    def reset(self):
        self._history.clear()
        self._goal = None

    def decide(self, observation, goal, history):
        self.validate_configuration()
        if not isinstance(history, list):
            raise ValueError("Public own-action history must be a list")
        if not history or self._goal != goal:
            self.reset()
            self._goal = goal
        screenshot = Path(observation["screenshot"])
        size = observation["width"], observation["height"]
        image = api.encode_screenshot(screenshot.read_bytes(), *size)
        raw = api.request_action(str(screenshot), goal, *size,
                                 configuration=self._configuration, history=deepcopy(self._history))
        try:
            result = map_ui_venus_action(parse_completion(raw), size)
        except (ValueError, OverflowError, RecursionError):
            return None
        self._history.append({"image": image, "raw_response": raw})
        return result

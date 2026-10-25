"""PhoneBuddy's released thought/action history and native 0..1000 tool calls."""
from __future__ import annotations

from copy import deepcopy
import json
import math
from pathlib import Path
import re

from resumebench.agents.qwen import _audit_json
from resumebench.devices.android import validate_action
from resumebench.models import api_method_phonebuddy as api


# Public application identities only. This mapping never consults task fixtures,
# XML, success checks, preparation data, or takeover configuration.
APP_PACKAGES = {
    "maps": "com.google.android.apps.maps", "google maps": "com.google.android.apps.maps",
    "clock": "com.google.android.deskclock", "google clock": "com.google.android.deskclock",
    "contacts": "com.android.contacts", "calendar": "com.google.android.calendar",
    "google calendar": "com.google.android.calendar", "markor": "net.gsantner.markor",
    "files": "org.fossify.filemanager", "file manager": "org.fossify.filemanager",
    "fossify file manager": "org.fossify.filemanager", "tasks": "org.tasks",
    "tasks.org": "org.tasks", "gallery": "org.fossify.gallery",
    "fossify gallery": "org.fossify.gallery", "vlc": "org.videolan.vlc",
    "wikipedia": "org.wikipedia", "amazon": "com.amazon.mShop.android.shopping",
    "amazon shopping": "com.amazon.mShop.android.shopping", "youtube": "com.google.android.youtube",
    "chrome": "com.android.chrome", "google chrome": "com.android.chrome",
    "antennapod": "de.danoeh.antennapod", "readera": "org.readera",
    "translate": "com.google.android.apps.translate", "google translate": "com.google.android.apps.translate",
    "loop": "org.isoron.uhabits", "loop habit tracker": "org.isoron.uhabits",
    "breezy weather": "org.breezyweather",
}
_PACKAGE = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+")


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Tool-call JSON contains duplicate keys")
        result[key] = value
    return result


def _nonfinite_constant(_value):
    raise ValueError("Tool-call JSON contains a nonfinite number")


def _json(text):
    return json.loads(text, object_pairs_hook=_unique_object, parse_constant=_nonfinite_constant)


def parse_tool_call(raw_text):
    """Return (native call, own thought); never repair or guess an action.

    JSON is the released evaluation protocol. Qwen XML is also accepted because
    the released checkpoint's chat template explicitly specifies that format.
    Tool-looking text inside the completed reasoning block is not executable.
    """
    if not isinstance(raw_text, str) or not raw_text.strip():
        raise ValueError("Completion must contain nonempty text")
    text = raw_text.strip()
    text = re.sub(r"(?:<\|im_end\|>|<\|endoftext\|>)+$", "", text).strip()
    thought = ""
    if text.startswith("<think>"):
        if text.count("</think>") != 1:
            raise ValueError("Completion must close its reasoning block once")
        thought, text = text[len("<think>"):].split("</think>", 1)
    elif "</think>" in text:
        # Qwen's generation prefix can contain the opening <think> already.
        if text.count("</think>") != 1:
            raise ValueError("Completion has multiple reasoning terminators")
        thought, text = text.split("</think>", 1)
    if "<think>" in text or "</think>" in text:
        raise ValueError("Completion has an unclosed or misplaced reasoning block")
    if text.count("<tool_call>") != 1 or text.count("</tool_call>") != 1:
        raise ValueError("Completion must contain exactly one tool_call")
    match = re.fullmatch(r"\s*(.*?)<tool_call>\s*(.*?)\s*</tool_call>\s*", text, re.DOTALL)
    if match is None:
        raise ValueError("Unexpected content after tool_call")
    prefix, body = match.groups()
    thought = "\n".join(part.strip() for part in (thought, prefix) if part.strip())
    if body.startswith("{"):
        call = _json(body)
        if not isinstance(call, dict) or set(call) != {"name", "arguments"}:
            raise ValueError("Tool call requires exactly name and arguments")
    else:
        match = re.fullmatch(r"<function=([A-Za-z_][A-Za-z_0-9]*)>\s*(.*?)\s*</function>", body, re.DOTALL)
        if match is None:
            raise ValueError("Malformed Qwen XML function call")
        name, parameters = match.groups()
        arguments = {}
        end = 0
        for parameter in re.finditer(r"<parameter=([A-Za-z_][A-Za-z_0-9]*)>(.*?)</parameter>", parameters, re.DOTALL):
            if parameters[end:parameter.start()].strip():
                raise ValueError("Unexpected content between XML parameters")
            key, value = parameter.groups()
            if key in arguments:
                raise ValueError("Duplicate XML parameter")
            arguments[key] = value.strip("\r\n") if key in {"text", "type", "package"} else _json(value.strip())
            end = parameter.end()
        if parameters[end:].strip():
            raise ValueError("Malformed XML parameters")
        call = {"name": name, "arguments": arguments}
    if not isinstance(call["name"], str) or not isinstance(call["arguments"], dict):
        raise ValueError("Tool name must be text and arguments must be an object")
    return call, thought


def _milliseconds(value, name):
    if type(value) is not int or not 1 <= value <= 60_000:
        raise ValueError(f"{name} must be integer milliseconds within 1..60000")
    return value


def map_phonebuddy_action(call, original_size):
    validate_action({"action": "done"}, *original_size, allow_done=True)
    if (not isinstance(call, dict) or set(call) != {"name", "arguments"}
            or not isinstance(call["name"], str) or not isinstance(call["arguments"], dict)):
        raise ValueError("Tool call requires name and arguments")
    name, args = call["name"], call["arguments"]
    fields = {
        "click": ({"points"}, set()), "double_click": ({"points"}, {"interval"}),
        "long_press": ({"points"}, {"duration"}), "scroll": ({"points"}, {"duration"}),
        "drag": ({"points"}, {"duration"}), "type": ({"text"}, set()),
        "button_press": ({"type"}, set()), "open_app": ({"package"}, set()),
        "close_app": ({"package"}, set()), "wait": ({"time"}, set()),
        "output": ({"text"}, set()), "finish": ({"text"}, set()),
    }
    if name not in fields:
        raise ValueError("Unsupported PhoneBuddy tool")
    required, optional = fields[name]
    if not required <= set(args) or set(args) - required - optional:
        raise ValueError("Missing or unexpected PhoneBuddy action parameters")

    def points(count):
        values = args["points"]
        if not isinstance(values, list) or len(values) != count:
            raise ValueError(f"points must contain {count} coordinate pair(s)")
        coords = []
        for pair in values:
            if not isinstance(pair, list) or len(pair) != 2:
                raise ValueError("Each point must be a two-item coordinate list")
            for index, value in enumerate(pair):
                if (type(value) not in (int, float) or not 0 <= value <= 1000
                        or not math.isfinite(value)):
                    raise ValueError("Coordinates must be finite numbers within 0..1000")
                # Match the released width-based scaling; only the valid 1000
                # endpoint needs mapping to the last closed pixel coordinate.
                coords.append(min(int(value * original_size[index] / 1000), original_size[index] - 1))
        return coords

    if name in {"click", "double_click", "long_press", "scroll", "drag"}:
        action = {"action": {"click": "tap", "double_click": "double_tap", "scroll": "swipe"}.get(name, name),
                  "coords": points(2 if name in {"scroll", "drag"} else 1)}
        if "duration" in args:
            action["duration_ms"] = _milliseconds(args["duration"], "duration")
        if "interval" in args:
            action["interval_ms"] = _milliseconds(args["interval"], "interval")
    elif name == "type":
        action = {"action": "text", "coords": [], "input_text": args["text"]}
    elif name == "button_press":
        buttons = {"back": {"action": "back"}, "home": {"action": "home"},
                   "menu": {"action": "keyevent", "key": "APP_SWITCH"},
                   "enter": {"action": "keyevent", "key": "ENTER"}}
        if not isinstance(args["type"], str) or args["type"] not in buttons:
            raise ValueError("button_press requires back, home, menu or enter")
        action = {**buttons[args["type"]], "coords": []}
    elif name in {"open_app", "close_app"}:
        package = args["package"]
        if not isinstance(package, str):
            raise ValueError("App package must be text")
        package = APP_PACKAGES.get(package.casefold(), package)
        if not _PACKAGE.fullmatch(package):
            raise ValueError("App must be a public supported name or a dotted Android package")
        action = {"action": "launch_app" if name == "open_app" else "close_app", "coords": [], "package": package}
    elif name == "wait":
        action = {"action": "wait", "coords": [], "seconds": _milliseconds(args["time"], "time") / 1000}
    else:
        if not isinstance(args["text"], str):
            raise ValueError("Terminal text must be a string")
        if name == "output":
            raise ValueError("output is unsupported for ResumeBench GUI-operation tasks; only finish declares completion")
        action = {"action": "done", "coords": [], "reason": args["text"]}
    validate_action(action, *original_size, allow_done=True)
    return action


def history_entry(call, thought):
    """Match the released action_to_history_str serialization exactly."""
    name, args = call["name"], call["arguments"]
    if name in {"click", "double_click", "long_press", "scroll", "drag"}:
        ordered = {"points": args["points"]}
        if name != "double_click" and "duration" in args:
            ordered["duration"] = args["duration"]
    elif name in {"open_app", "close_app"}:
        ordered = {"app": args["package"]}
    else:
        ordered = dict(args)
    return {"thought": thought, "action_str": f"{name}({json.dumps(ordered, ensure_ascii=False)})"}


class PhoneBuddyAgent:
    def __init__(self):
        self._configuration = None
        self._context = []
        self._goal = None

    @property
    def descriptor(self):
        configuration = self._configuration or api.PhoneBuddyConfiguration()
        return {
            "name": "phonebuddy", "adapter_version": 1,
            "model": configuration.model, "base_url": configuration.base_url,
            "timeout_seconds": configuration.timeout_seconds, "max_tokens": configuration.max_tokens,
            "temperature": api.TEMPERATURE, "top_p": api.TOP_P, "top_k": api.TOP_K,
            "max_retries": 0, "configuration_validated": self._configuration is not None,
            "prompt_path": str(configuration.prompt_path), "prompt_sha256": api.PROMPT_SHA256,
            "upstream_commit": api.UPSTREAM_COMMIT, "default_checkpoint_revision": api.MODEL_REVISION,
            "protocol": "single_native_json_or_qwen_xml_tool_call",
            "observation": "screenshot", "image_transport": "jpeg_quality_90",
            "image_resize": "none", "image_overlay": "none", "vision_preprocessing": "server_model_processor",
            "history_limit": None, "history_format": "all_own_native_thought_action_pairs",
            "history_scope": "current_task_only_retained_across_takeover",
            "intermediate_state": "not_present_in_released_runner",
            "coordinate_space": "normalized_1000", "coordinate_denominator": 1000,
            "coordinate_mapping": "min(floor(c * axis_size / 1000), axis_size - 1); validate 0..1000 first",
            "drag_enabled": True, "drag_backend": "appium_w3c_touch",
            "upstream_differences": {
                "max_retries": {"upstream": 3, "resumebench": 0},
                "parser": "strict_one_call_no_json_repair; also_checkpoint_qwen_xml",
                "execution": "menu_to_recents_close_app_timed_wait_and_held_drag; public_app_name_aliases",
                "output": "reject_answer_only_tool; only_finish_declares_completion",
                "history": "full_native_own_context; other_ResumeBench_adapters_may_use_last_five",
                "decision_budget": "shared_ResumeBench_budget_20_not_upstream_50",
            },
        }

    def validate_configuration(self):
        if self._configuration is None:
            self._configuration = api.validate_configuration()

    def validate(self):
        self.validate_configuration()

    def reset(self):
        """Start a new task while retaining the validated service configuration."""
        self._context = []
        self._goal = None

    def decide(self, observation, goal, history):
        from PIL import Image

        self.validate_configuration()
        if not isinstance(history, list):
            raise ValueError("Agent history must be a list")
        # The runner begins every task with empty history (even for the same
        # goal). Invalid replies never enter context. During takeover it keeps
        # the own-action history and invokes no model, so context stays intact.
        if not history or goal != self._goal:
            self._context = []
        self._goal = goal
        screenshot = Path(observation["screenshot"])
        size = (observation["width"], observation["height"])
        validate_action({"action": "done"}, *size, allow_done=True)
        with Image.open(screenshot) as image:
            if image.size != size or image.format != "PNG":
                raise ValueError("PhoneBuddy requires the original public PNG at the observation dimensions")
        input_history = deepcopy(self._context)
        raw_text = api.request_action(str(screenshot), goal, configuration=self._configuration,
                                      history=input_history)
        call = None
        try:
            call, thought = parse_tool_call(raw_text)
            decision = map_phonebuddy_action(call, size)
            if thought:
                decision["thought"] = thought
            self._context.append(history_entry(call, thought))
            validation = {"valid": True, "reason": None}
        except (ValueError, OverflowError) as error:
            decision = None
            validation = {"valid": False, "reason": str(error)}
        audit = {
            "adapter": self.descriptor, "original_size": list(size),
            "request_image_size": list(size), "model_input_file": str(screenshot),
            "vision_processor_size": None, "vision_processor_size_source": "not_exposed_by_chat_completions",
            "coordinate_bounds": {"x": [0, 1000], "y": [0, 1000]},
            "native_history": input_history, "raw_text": raw_text, "raw_response": call,
            "mapped_decision": decision, "validation": validation,
        }
        (screenshot.parent / "phonebuddy_coordinates.json").write_text(
            json.dumps(_audit_json(audit), ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        return decision

"""Holo 3.1 native function calls with an explicit local Android bridge."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import json
import math
from pathlib import Path
import re

from resumebench.agents.phonebuddy import APP_PACKAGES
from resumebench.agents.qwen import _audit_json
from resumebench.devices.android import validate_action
from resumebench.models import api_method_holo as api


_PACKAGE = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+")
_NUMERIC = {"x", "y", "x1", "y1", "x2", "y2", "duration_ms", "hold_ms", "seconds"}


@dataclass(frozen=True)
class ParsedCompletion:
    call: dict | None
    content: str
    reasoning: str


def _json(text):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Holo tool-call JSON contains duplicate keys")
            result[key] = value
        return result

    def nonfinite(value):
        raise ValueError("Holo tool-call JSON contains a nonfinite number")

    def finite_float(value):
        result = float(value)
        if not math.isfinite(result):
            nonfinite(value)
        return result

    return json.loads(text, object_pairs_hook=unique, parse_constant=nonfinite, parse_float=finite_float)


def _split_reasoning(text):
    text = re.sub(r"(?:<\|im_end\|>|<\|endoftext\|>)+\s*$", "", text.strip()).strip()
    thought = ""
    if text.startswith("<think>"):
        before, closed, text = text[len("<think>"):].partition("</think>")
        if not closed or "<think>" in before:
            raise ValueError("Holo reasoning must have one complete block")
        thought = before
    elif "</think>" in text.partition("<tool_call>")[0]:
        thought, text = text.split("</think>", 1)
        if "<think>" in thought:
            raise ValueError("Holo reasoning has a misplaced opening block")
    prefix = text.partition("<tool_call>")[0]
    if "<think>" in prefix or "</think>" in prefix:
        raise ValueError("Holo reasoning has an unclosed or misplaced block")
    return text.strip(), thought.strip()


def parse_completion(completion):
    """Accept one Qwen XML call or one structured API call, never repair it.

    A complete assistant message without calls is a native nonterminal no-op.
    Only one paired framing newline emitted by the native template is removed
    from XML string values; spaces and interior newlines are preserved.
    Structural XML delimiters inside values remain ambiguous and
    are rejected rather than silently changing the requested input.
    """
    if isinstance(completion, str):
        completion = api.Completion(completion)
    if not isinstance(completion, api.Completion) or not isinstance(completion.content, str):
        raise ValueError("Holo completion must contain text or native function calls")
    text, reasoning = _split_reasoning(completion.content)
    if not isinstance(completion.reasoning, str):
        raise ValueError("Holo reasoning content must be text")
    if completion.reasoning and reasoning:
        raise ValueError("Holo response contains two reasoning representations")
    reasoning = completion.reasoning or reasoning
    if not isinstance(completion.tool_calls, list):
        raise ValueError("Holo tool_calls must be a list")
    if completion.tool_calls:
        if len(completion.tool_calls) != 1 or any(tag in text for tag in ("<tool_call", "</tool_call", "<function=")):
            raise ValueError("Holo requires exactly one native function call")
        native = completion.tool_calls[0]
        if (not isinstance(native, dict) or set(native) - {"id", "type", "function"}
                or native.get("type") != "function" or not isinstance(native.get("function"), dict)
                or set(native["function"]) != {"name", "arguments"}):
            raise ValueError("Holo requires a native function-call object")
        call = deepcopy(native["function"])
        if isinstance(call["arguments"], str):
            call["arguments"] = _json(call["arguments"])
    elif "<tool_call>" in text:
        content, _, body = text.partition("<tool_call>")
        if any(marker in content for marker in ("</tool_call", "<function=", "</function", "<parameter=")):
            raise ValueError("Malformed Holo tool-call prefix")
        match = re.fullmatch(r"\s*<function=([A-Za-z_][A-Za-z_0-9]*)>\s*(.*?)\s*</function>\s*</tool_call>\s*", body, re.DOTALL)
        if match is None:
            raise ValueError("Holo requires exactly one complete Qwen XML function call")
        name, parameters = match.groups()
        arguments, end = {}, 0
        for parameter in re.finditer(r"<parameter=([A-Za-z_][A-Za-z_0-9]*)>(.*?)</parameter>", parameters, re.DOTALL):
            if parameters[end:parameter.start()].strip():
                raise ValueError("Unexpected content between Holo XML parameters")
            key, value = parameter.groups()
            if key in arguments or "<parameter=" in value or "</function>" in value:
                raise ValueError("Duplicate or ambiguous Holo XML parameter")
            # The pinned Qwen template serializes every value as newline +
            # value + newline. Remove exactly that pair, never user spaces,
            # extra newlines or JSON/string escapes inside the value.
            if key not in _NUMERIC and value.startswith("\n") and value.endswith("\n"):
                value = value[1:-1]
            arguments[key] = _json(value.strip()) if key in _NUMERIC else value
            end = parameter.end()
        if parameters[end:].strip():
            raise ValueError("Malformed Holo XML parameters")
        call = {"name": name, "arguments": arguments}
        text = content.strip()
    else:
        if any(marker in text for marker in ("<tool_call", "</tool_call", "<function=", "</function", "<parameter=")):
            raise ValueError("Truncated or misplaced Holo function-call markup")
        return ParsedCompletion(None, text, reasoning)
    if not isinstance(call["name"], str) or not isinstance(call["arguments"], dict):
        raise ValueError("Holo call requires a string name and arguments object")
    return ParsedCompletion(call, text, reasoning)


def parse_tool_call(raw_text):
    """Compatibility helper for callers requiring an actual action."""
    parsed = parse_completion(raw_text)
    if parsed.call is None:
        raise ValueError("Holo completion contains no tool call")
    return parsed.call, parsed.reasoning


def map_holo_action(call, original_size):
    """Validate the native schema, then map normalized integers to display pixels."""
    validate_action({"action": "done"}, *original_size, allow_done=True)
    if (not isinstance(call, dict) or set(call) != {"name", "arguments"}
            or not isinstance(call["name"], str) or not isinstance(call["arguments"], dict)):
        raise ValueError("Holo call requires name and arguments")
    name, args = call["name"], call["arguments"]
    fields = {"click": {"element", "x", "y"}, "type": {"text"}, "scroll": {"direction"},
              "answer": {"content"}, "long_press": {"element", "x", "y", "duration_ms"},
              "swipe": {"x1", "y1", "x2", "y2", "duration_ms"},
              "drag": {"x1", "y1", "x2", "y2", "duration_ms", "hold_ms"},
              "back": set(), "home": set(), "press_key": {"key"},
              "open_app": {"package"}, "wait": {"seconds"}}
    if name not in fields or set(args) != fields[name]:
        raise ValueError("Unsupported Holo tool or missing/unexpected parameters")
    for key in fields[name] - _NUMERIC:
        if not isinstance(args[key], str):
            raise ValueError(f"Holo {key} must be a string")

    def point(x, y):
        result = []
        for index, key in enumerate((x, y)):
            value = args[key]
            if type(value) is not int or not 0 <= value <= 1000:
                raise ValueError("Holo coordinates must be integers within 0..1000")
            result.append(min(value * original_size[index] // 1000, original_size[index] - 1))
        return result

    def duration(key, minimum=1):
        value = args[key]
        if type(value) is not int or not minimum <= value <= 10000:
            raise ValueError(f"Holo {key} must be integer milliseconds within {minimum}..10000")
        return value

    if name in {"click", "long_press"}:
        action = {"action": "tap" if name == "click" else name, "coords": point("x", "y"), "target": args["element"]}
        if name == "long_press":
            action["duration_ms"] = duration("duration_ms")
    elif name in {"swipe", "drag"}:
        action = {"action": name, "coords": point("x1", "y1") + point("x2", "y2"),
                  "duration_ms": duration("duration_ms")}
        if name == "drag":
            action["hold_ms"] = duration("hold_ms", 0)
    elif name == "type":
        action = {"action": "text", "coords": [], "input_text": args["text"]}
    elif name == "scroll":
        if args["direction"] not in {"up", "down"}:
            raise ValueError("Holo scroll direction must be up or down")
        width, height = original_size
        x, top, bottom = width // 2, height // 4, 3 * height // 4
        start, end = (bottom, top) if args["direction"] == "down" else (top, bottom)
        action = {"action": "swipe", "coords": [x, start, x, end], "duration_ms": 500}
    elif name in {"back", "home"}:
        action = {"action": name, "coords": []}
    elif name == "press_key":
        if args["key"] not in {"ENTER", "APP_SWITCH"}:
            raise ValueError("Holo press_key supports ENTER or APP_SWITCH")
        action = {"action": "keyevent", "coords": [], "key": args["key"]}
    elif name == "open_app":
        package = APP_PACKAGES.get(args["package"].casefold(), args["package"])
        if not _PACKAGE.fullmatch(package):
            raise ValueError("Holo open_app requires a public supported app name or dotted Android package")
        action = {"action": "launch_app", "coords": [], "package": package}
    elif name == "wait":
        seconds = args["seconds"]
        if type(seconds) not in (int, float) or not 0 < seconds <= 30 or not math.isfinite(seconds):
            raise ValueError("Holo wait seconds must be finite within (0, 30]")
        action = {"action": "wait", "coords": [], "seconds": seconds}
    else:
        # Native answer terminates the agent loop. The private benchmark checker
        # still decides success independently of this model declaration.
        action = {"action": "done", "coords": [], "reason": args["content"]}
    validate_action(action, *original_size, allow_done=True)
    return action


def _image_evidence(image):
    return None if image is None else {"file": image.path, "original_size": list(image.original_size),
                                       "request_size": list(image.request_size), "request_png_sha256": image.sha256}


class HoloAgent:
    def __init__(self, *, configuration=None, requester=None):
        if configuration is not None and not isinstance(configuration, api.HoloConfiguration):
            raise ValueError("Holo configuration must be a HoloConfiguration")
        if requester is not None and not callable(requester):
            raise ValueError("Holo requester must be callable")
        self._configuration = configuration
        self._requester = requester
        self.reset()

    @property
    def descriptor(self):
        config = self._configuration or api.HoloConfiguration()
        return {
            "name": "holo", "adapter_version": 1, "model": config.model, "base_url": config.base_url,
            "timeout_seconds": config.timeout_seconds, "max_tokens": config.max_tokens,
            "temperature": api.TEMPERATURE, "top_p": api.TOP_P, "top_k": api.TOP_K,
            "enable_thinking": True, "max_retries": 0, "configuration_validated": self._configuration is not None,
            "prompt_sha256": api.PROMPT_SHA256, "tools_sha256": api.TOOLS_SHA256,
            "default_checkpoint_revision": api.MODEL_REVISION, "chat_template_sha256": api.CHAT_TEMPLATE_SHA256,
            "protocol": "single_native_qwen_xml_or_structured_function_call",
            "observation": "screenshot", "image_transport": "png", "image_resize": "none",
            "image_overlay": "none", "vision_preprocessing": "server_pinned_model_processor",
            "image_min_pixels": api.IMAGE_MIN_PIXELS, "image_max_pixels": api.IMAGE_MAX_PIXELS,
            "history_limit": None, "history_image_limit": api.HISTORY_IMAGES + 1,
            "history_format": "all_own_assistant_content_tool_calls_and_results; oldest_images_evicted",
            "history_reasoning": "never_replayed", "history_scope": "current_task_only_retained_across_takeover",
            "coordinate_space": "normalized_1000", "coordinate_denominator": 1000,
            "coordinate_bounds": "integers only; 0 <= x,y <= 1000",
            "coordinate_mapping": "min(c * original_axis_size // 1000, original_axis_size - 1); validate first",
            "drag_enabled": True, "drag_backend": "appium_w3c_touch",
            "completion": "answer(content) maps to done; private checker determines success",
            "upstream_differences": {
                "prompt_tools": "official generic function-call flow; explicitly local Android system prompt and tool bridge",
                "type": "text only; ENTER is a separate press_key call, not browser press_enter",
                "scroll": "local fixed center swipe: down y=.75h to .25h; up reverse; 500ms",
                "tool_choice": "omitted because local pinned service does not support tool_choice=required",
                "no_tool": "nonterminal no-op consumes one shared decision; host records invalid_decision for None",
                "parser": "exactly one call; reject malformed/multiple calls and illegal coordinates; no repair",
                "sampling": "official agent temperature0.8; pinned checkpoint top_p0.95/top_k20",
                "image_processing": "three images; original PNG transport; local processor pixels65536..1048576",
                "context": "local service context16384/max_output2048; no silent text truncation",
                "execution": "bounded Android primitives; tool results confirm control return, never task success",
                "text": "shared device supports printable ASCII and rejects literal %s; preserve model text exactly",
                "retries": "SDK retries disabled; no local action or API retry budget",
                "decision_budget": "shared ResumeBench 20-decision task budget",
            },
        }

    def validate_configuration(self):
        if self._configuration is None:
            self._configuration = api.validate_configuration()

    def validate(self):
        self.validate_configuration()

    def reset(self):
        self._context = []
        self._goal = None

    def decide(self, observation, goal, history):
        self.validate_configuration()
        if not isinstance(history, list):
            raise ValueError("Agent history must be a list")
        # run_task calls reset even for identical goals. The runner history is
        # never inspected or serialized; empty history also occurs after no-ops.
        if goal != self._goal:
            self._context = []
        self._goal = goal
        screenshot = Path(observation["screenshot"])
        size = (observation["width"], observation["height"])
        validate_action({"action": "done"}, *size, allow_done=True)
        image = api.encode_screenshot(screenshot, expected_size=size)
        input_history = list(self._context)
        request = self._requester or api.request_action
        response = request(str(screenshot), goal, configuration=self._configuration,
                           history=input_history, current_image=image)
        parsed, decision = None, None
        try:
            parsed = parse_completion(response)
            if parsed.call is not None:
                decision = map_holo_action(parsed.call, size)
            assistant = {"role": "assistant", "content": parsed.content}
            if parsed.call is not None:
                assistant["tool_calls"] = [{"id": f"holo_call_{len(self._context) + 1}",
                                            "type": "function", "function": deepcopy(parsed.call)}]
            self._context.append({"assistant": assistant, "image": image})
            self._context = [{"assistant": item["assistant"],
                              "image": item["image"] if index >= len(self._context) - api.HISTORY_IMAGES else None}
                             for index, item in enumerate(self._context)]
            validation = {"valid": True, "reason": None,
                          "kind": "action" if decision is not None else "nonterminal_noop"}
        except (ValueError, OverflowError) as error:
            validation = {"valid": False, "reason": str(error), "kind": "invalid_response"}
        raw = ({"content": response.content, "tool_calls": response.tool_calls, "reasoning": response.reasoning}
               if isinstance(response, api.Completion) else response)
        audit = {"adapter": self.descriptor, "original_size": list(size),
                 "request_image_size": list(image.request_size), "model_input_file": str(screenshot),
                 "vision_processor_size": None, "vision_processor_size_source": "not_exposed_by_chat_completions",
                 "coordinate_bounds": {"x": [0, 1000], "y": [0, 1000]}, "current_image": _image_evidence(image),
                 "native_history": [{"assistant": item["assistant"], "image": _image_evidence(item["image"])}
                                    for item in input_history],
                 "raw_text": response.content if isinstance(response, api.Completion) else response,
                 "raw_response": raw, "native_call": parsed.call if parsed is not None else None,
                 "mapped_decision": decision, "validation": validation}
        evidence = api.sanitize_evidence(_audit_json(audit), self._configuration)
        (screenshot.parent / "holo_coordinates.json").write_text(
            json.dumps(evidence, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        return decision

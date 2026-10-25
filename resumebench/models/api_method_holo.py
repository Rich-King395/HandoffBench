"""Lazy, single-request transport for Holo 3.1 native function calling.

Only public screenshots, the task instruction and the adapter's own messages
enter the request. The Android tool definitions are a documented local bridge.
"""
from __future__ import annotations

import base64
from copy import deepcopy
from dataclasses import dataclass, field
import hashlib
import json
import math
import os
from pathlib import Path
import re
from urllib.parse import urlsplit


ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
DEFAULT_MODEL = "Holo-3.1-4B"
DEFAULT_BASE_URL = "http://127.0.0.1:8003/v1"
DEFAULT_TIMEOUT_SECONDS = 200.0
DEFAULT_MAX_TOKENS = 2048
MODEL_REVISION = "8c88265a5a159bfd1492db9243733dd2e6e04a6e"
CHAT_TEMPLATE_SHA256 = "a4aee8afcf2e0711942cf848899be66016f8d14a889ff9ede07bca099c28f715"
TEMPERATURE = 0.8
TOP_P = 0.95
TOP_K = 20
HISTORY_IMAGES = 2  # Two previous screenshots plus the fresh observation.
IMAGE_MIN_PIXELS = 65536
IMAGE_MAX_PIXELS = 1048576
PROMPT_FILE = Path(__file__).with_name("prompts") / "holo_mobile_system.txt"
TOOLS_FILE = Path(__file__).with_name("prompts") / "holo_tools.json"
PROMPT_SHA256 = "3442e5ff27df575eaa328892af251e2a160b09da889223093e4b4cfaf1f0ea2b"
TOOLS_SHA256 = "89fc6220769e03f4fe6477b7a618a738b08e0821a9a9dd0634cccd8a72e0fe30"


@dataclass(frozen=True)
class HoloConfiguration:
    api_key: str = field(default="EMPTY", repr=False)
    model: str = DEFAULT_MODEL
    base_url: str = DEFAULT_BASE_URL
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    max_tokens: int = DEFAULT_MAX_TOKENS


@dataclass(frozen=True)
class Screenshot:
    url: str = field(repr=False)
    path: str
    original_size: tuple[int, int]
    request_size: tuple[int, int]
    sha256: str


@dataclass(frozen=True)
class Completion:
    content: str
    tool_calls: list = field(default_factory=list)
    reasoning: str = ""


def _openai_class():
    try:
        from openai import OpenAI
    except ImportError:
        raise ValueError("Holo requires openai; install requirements.txt") from None
    return OpenAI


def _asset(path, digest, label):
    try:
        data = path.read_bytes()
    except OSError:
        raise ValueError(f"Holo pinned {label} is unavailable") from None
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Holo {label} differs from its pinned source")
    return data.decode("utf-8")


def system_prompt():
    return _asset(PROMPT_FILE, PROMPT_SHA256, "Android bridge prompt")


def tools_schema():
    return json.loads(_asset(TOOLS_FILE, TOOLS_SHA256, "tool definitions"))


def validate_configuration():
    try:
        from dotenv import load_dotenv
    except ImportError:
        raise ValueError("Holo requires python-dotenv; install requirements.txt") from None
    load_dotenv(ENV_FILE, override=False)
    model = os.environ.get("HOLO_MODEL", DEFAULT_MODEL).strip()
    if not model or any(c.isspace() for c in model):
        raise ValueError("HOLO_MODEL must be a nonempty identifier without whitespace")
    base_url = os.environ.get("HOLO_BASE_URL", DEFAULT_BASE_URL).strip().rstrip("/")
    try:
        parsed = urlsplit(base_url)
        valid = (parsed.scheme in {"http", "https"} and parsed.hostname
                 and parsed.username is None and parsed.password is None
                 and not parsed.query and not parsed.fragment
                 and not any(c.isspace() for c in base_url))
        parsed.port
    except ValueError:
        valid = False
    if not valid:
        raise ValueError("HOLO_BASE_URL must be an HTTP(S) URL without credentials, query or fragment")
    try:
        timeout = float(os.environ.get("HOLO_TIMEOUT_SECONDS", DEFAULT_TIMEOUT_SECONDS))
    except ValueError:
        timeout = float("nan")
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("HOLO_TIMEOUT_SECONDS must be finite and positive")
    try:
        tokens = int(os.environ.get("HOLO_MAX_TOKENS", DEFAULT_MAX_TOKENS))
    except ValueError:
        tokens = 0
    if not 1 <= tokens <= 2048:
        raise ValueError("HOLO_MAX_TOKENS must be an integer from 1 to 2048")
    system_prompt()
    tools_schema()
    _openai_class()
    return HoloConfiguration(api_key=os.environ.get("HOLO_API_KEY", "").strip() or "EMPTY",
                             model=model, base_url=base_url, timeout_seconds=timeout, max_tokens=tokens)


def encode_screenshot(path, expected_size=None):
    """Snapshot the original public PNG; the pinned service processor resizes it."""
    from PIL import Image
    import io

    path = Path(path)
    data = path.read_bytes()
    with Image.open(io.BytesIO(data)) as image:
        size = image.size
        if image.format != "PNG" or (expected_size is not None and size != expected_size):
            raise ValueError("Holo requires the original public PNG at the observation dimensions")
        if size[0] * size[1] > 16 * 1024 * 1024 or len(data) > 12 * 1024 * 1024:
            raise ValueError("Holo screenshot exceeds the local service image limit")
        image.verify()
    return Screenshot("data:image/png;base64," + base64.b64encode(data).decode("ascii"),
                      str(path), size, size, hashlib.sha256(data).hexdigest())


def _observation(image):
    middle = ({"type": "image_url", "image_url": {"url": image.url}}
              if image is not None else {"type": "text", "text": "[screenshot evicted]"})
    return {"role": "user", "content": [
        {"type": "text", "text": "<observation>"}, middle,
        {"type": "text", "text": "</observation>"}]}


def build_messages(current_image, goal, history=None, *, response_format_extension=""):
    """Native conversation with all own text and at most three images.

    Tool results are added only when a subsequent decision is requested after
    the previous control operation returned. They never claim task success.
    Reasoning is intentionally absent from assistant history.
    """
    if not isinstance(goal, str) or not goal.strip():
        raise ValueError("Holo requires a nonempty task instruction")
    if not isinstance(current_image, Screenshot):
        raise ValueError("Holo requires a snapshotted public screenshot")
    history = [] if history is None else history
    if not isinstance(history, list):
        raise ValueError("Holo history must be a list")
    if not isinstance(response_format_extension, str):
        raise TypeError("response_format_extension must be text")
    messages = [{"role": "system", "content": system_prompt() + response_format_extension}, {"role": "user", "content": goal}]
    for index, item in enumerate(history):
        if (not isinstance(item, dict) or set(item) != {"assistant", "image"}
                or not isinstance(item["assistant"], dict)
                or set(item["assistant"]) - {"role", "content", "tool_calls"}
                or item["assistant"].get("role") != "assistant"
                or not isinstance(item["assistant"].get("content"), str)
                or (item["image"] is not None and not isinstance(item["image"], Screenshot))):
            raise ValueError("Holo history requires only own native assistant messages and public screenshots")
        image = item["image"] if index >= len(history) - HISTORY_IMAGES else None
        if index >= len(history) - HISTORY_IMAGES and image is None:
            raise ValueError("Holo recent own history is missing its screenshot")
        messages.append(_observation(image))
        assistant = deepcopy(item["assistant"])
        calls = assistant.get("tool_calls", [])
        if not isinstance(calls, list) or len(calls) > 1:
            raise ValueError("Holo history contains multiple or invalid tool calls")
        for call in calls:
            if (not isinstance(call, dict) or set(call) != {"id", "type", "function"}
                    or not isinstance(call["id"], str) or not call["id"] or call["type"] != "function"
                    or not isinstance(call["function"], dict) or set(call["function"]) != {"name", "arguments"}
                    or not isinstance(call["function"]["name"], str)
                    or not isinstance(call["function"]["arguments"], dict)):
                raise ValueError("Holo history contains an invalid native function call")
        messages.append(assistant)
        for call in calls:
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": "Action dispatched."})
    messages.append(_observation(current_image))
    return messages


def sanitize_evidence(value, configuration):
    if isinstance(value, str):
        if configuration.api_key and configuration.api_key != "EMPTY":
            value = value.replace(configuration.api_key, "[REDACTED_API_KEY]")
        return re.sub(r"data:image/[^;\s]+;base64,[A-Za-z0-9+/=\r\n]+", "[REDACTED_IMAGE_DATA]", value)
    if isinstance(value, dict):
        return {key: sanitize_evidence(item, configuration) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize_evidence(item, configuration) for item in value]
    return value


def request_action(image_path, goal, *, configuration, history=None, current_image=None,
                   response_format_extension=""):
    current_image = current_image or encode_screenshot(image_path)
    messages = build_messages(current_image, goal, history, response_format_extension=response_format_extension)
    schema = tools_schema()
    OpenAI = _openai_class()
    try:
        with OpenAI(api_key=configuration.api_key, base_url=configuration.base_url,
                    timeout=configuration.timeout_seconds, max_retries=0) as client:
            response = client.chat.completions.create(
                model=configuration.model, messages=messages, tools=schema, stream=False,
                max_tokens=configuration.max_tokens, temperature=TEMPERATURE, top_p=TOP_P,
                extra_body={"top_k": TOP_K, "chat_template_kwargs": {"enable_thinking": True},
                            "skip_special_tokens": False})
    except Exception as error:
        status = getattr(error, "status_code", None)
        suffix = f", HTTP {status}" if type(status) is int and 100 <= status <= 599 else ""
        raise RuntimeError(f"Holo request failed ({type(error).__name__}{suffix})") from None
    try:
        message = response.choices[0].message
        content = message.content
        tool_calls = getattr(message, "tool_calls", None) or []
        calls = [{"id": call.id, "type": call.type,
                  "function": {"name": call.function.name, "arguments": call.function.arguments}}
                 for call in tool_calls]
        reasoning = getattr(message, "reasoning_content", None) or ""
        alternate_reasoning = getattr(message, "reasoning", None) or ""
        if reasoning and alternate_reasoning and reasoning != alternate_reasoning:
            raise RuntimeError("Holo response contains conflicting reasoning fields")
        reasoning = reasoning or alternate_reasoning
    except (AttributeError, IndexError, TypeError):
        raise RuntimeError("Holo response is missing its completion message or native calls") from None
    if (content is not None and not isinstance(content, str)) or not isinstance(reasoning, str):
        raise RuntimeError("Holo completion and reasoning content must be text")
    completion = Completion(content or "", calls, reasoning)
    displayed = sanitize_evidence({"content": completion.content, "tool_calls": calls,
                                   "reasoning": reasoning}, configuration)
    print("--- Holo 完整模型回复 ---\n" + json.dumps(displayed, ensure_ascii=False) + "\n------------------------", flush=True)
    return completion

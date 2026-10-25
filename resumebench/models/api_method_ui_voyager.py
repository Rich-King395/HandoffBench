"""Lazy, single-request transport for a self-hosted UI-Voyager service.

The vendored native system prompt is unchanged. History uses the upstream
30-action summaries and absolute step numbers; the output budget remains 2048.
Importing this module reads neither credentials nor the optional SDK.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass, field
import hashlib
import json
import math
import os
import re
from pathlib import Path
from urllib.parse import urlsplit


ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
DEFAULT_MODEL = "UI-Voyager"
DEFAULT_BASE_URL = "http://127.0.0.1:8000/v1"
DEFAULT_TIMEOUT_SECONDS = 120.0
DEFAULT_MAX_TOKENS = 2048
HISTORY_LIMIT = 30
TEMPERATURE = 0.7
TOP_P = 0.8
TOP_K = 20
UPSTREAM_COMMIT = "67b65e2be093753ecaa2964f48739339b870813e"
PROMPT_FILE = Path(__file__).with_name("prompts") / "ui_voyager_qwen3vl_instruct.md"
PROMPT_SHA256 = "74fc9dedc01d091c9ad05b7f1cc13314bc4fd0d6be1b398208868a7e76f41980"
EFFECTIVE_PROMPT_SHA256 = "754170704028aa495a3fc66b262896794447f5f2dbbc51681eb5d90fe0e3fbb0"
PROMPT_LOADING_RULE = "drop_first_line_if_markdown_heading_then_strip"
DRAG_TOOL = {"type": "function", "function": {
    "name": "mobile_drag",
    "description": "ResumeBench local extension: continuously hold a source, move to a destination, then release. Use for dragging/reordering an item, not scrolling. Coordinates use the same integer 0..999 screen as mobile_use. One call is one action.",
    "parameters": {"type": "object", "additionalProperties": False,
                   "required": ["coordinate", "coordinate2"], "properties": {
                       "coordinate": {"type": "array", "items": {"type": "integer", "minimum": 0, "maximum": 999}, "minItems": 2, "maxItems": 2},
                       "coordinate2": {"type": "array", "items": {"type": "integer", "minimum": 0, "maximum": 999}, "minItems": 2, "maxItems": 2},
                       "duration_ms": {"type": "integer", "minimum": 1, "maximum": 60000, "default": 600,
                                       "description": "Movement duration in milliseconds, excluding the hold."},
                       "hold_ms": {"type": "integer", "minimum": 0, "maximum": 60000, "default": 600,
                                   "description": "Hold before moving; use zero for an immediate drag handle."}}}}}


@dataclass(frozen=True)
class UIVoyagerConfiguration:
    api_key: str = field(default="EMPTY", repr=False)
    model: str = DEFAULT_MODEL
    base_url: str = DEFAULT_BASE_URL
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    max_tokens: int = DEFAULT_MAX_TOKENS


def _openai_class():
    try:
        from openai import OpenAI
    except ImportError:
        raise ValueError("UI-Voyager requires the openai package; install requirements.txt") from None
    return OpenAI


def system_prompt() -> str:
    data = PROMPT_FILE.read_bytes()
    if hashlib.sha256(data).hexdigest() != PROMPT_SHA256:
        raise ValueError("UI-Voyager native prompt differs from its pinned source")
    # Match upstream eval/prompts/__init__.py::load_prompt. The first line is
    # an archive title, not part of the model's system message.
    content = data.decode("utf-8")
    lines = content.split("\n")
    if lines and lines[0].startswith("# "):
        content = "\n".join(lines[1:])
    return content.strip()


def runtime_system_prompt() -> str:
    """Append an explicit local tool; the pinned upstream archive stays intact."""
    return (system_prompt() + "\n\n# ResumeBench local tool extension\n"
            "In addition to mobile_use, you may call mobile_drag using the same single <tool_call> response format. "
            "Keep mobile_use swipe for scrolling; use mobile_drag for moving an item.\n<tools>\n"
            + json.dumps(DRAG_TOOL, ensure_ascii=False) + "\n</tools>")


def validate_configuration() -> UIVoyagerConfiguration:
    """Snapshot local settings and dependencies without contacting the server."""
    try:
        from dotenv import load_dotenv
    except ImportError:
        raise ValueError("UI-Voyager requires python-dotenv; install requirements.txt") from None
    load_dotenv(ENV_FILE, override=False)
    api_key = os.environ.get("UI_VOYAGER_API_KEY", "").strip() or "EMPTY"
    model = os.environ.get("UI_VOYAGER_MODEL", DEFAULT_MODEL).strip()
    if not model or any(char.isspace() for char in model):
        raise ValueError("UI_VOYAGER_MODEL must be a nonempty model identifier without whitespace")
    base_url = os.environ.get("UI_VOYAGER_BASE_URL", DEFAULT_BASE_URL).strip().rstrip("/")
    try:
        parsed = urlsplit(base_url)
        valid_url = (parsed.scheme in {"http", "https"} and parsed.hostname
                     and parsed.username is None and parsed.password is None
                     and not parsed.query and not parsed.fragment
                     and not any(char.isspace() for char in base_url))
        parsed.port
    except ValueError:
        valid_url = False
    if not valid_url:
        raise ValueError("UI_VOYAGER_BASE_URL must be an HTTP(S) URL without credentials, query or fragment")
    try:
        timeout = float(os.environ.get("UI_VOYAGER_TIMEOUT_SECONDS", str(DEFAULT_TIMEOUT_SECONDS)))
    except ValueError:
        timeout = float("nan")
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("UI_VOYAGER_TIMEOUT_SECONDS must be a finite positive number")
    try:
        max_tokens = int(os.environ.get("UI_VOYAGER_MAX_TOKENS", str(DEFAULT_MAX_TOKENS)))
    except ValueError:
        max_tokens = 0
    if max_tokens <= 0:
        raise ValueError("UI_VOYAGER_MAX_TOKENS must be a positive integer")
    _openai_class()
    system_prompt()
    return UIVoyagerConfiguration(api_key=api_key, model=model, base_url=base_url,
                                  timeout_seconds=timeout, max_tokens=max_tokens)


def _clean_action_text(text: str) -> str:
    """Match the pinned upstream action-summary cleanup."""
    if not text:
        return text
    text = text.replace('\\n', ' ').replace('\\r', ' ').replace('\\t', ' ')
    text = text.replace('\\', '')
    text = re.sub(r'\s+', ' ', text).strip()
    if ((text.startswith('"') and text.endswith('"'))
            or (text.startswith("'") and text.endswith("'"))):
        text = text[1:-1].strip()
    return text


def _prompt(task_goal, history):
    """Use native Action summaries, retaining their absolute history indices."""
    history = [] if history is None else history
    if not isinstance(history, list) or any(not isinstance(item, str) for item in history):
        raise ValueError("UI-Voyager history must contain native action descriptions")
    recent = history[-HISTORY_LIMIT:]
    parts = [f"The user query: {task_goal}", ""]
    if recent:
        parts.append("Task progress (You have done the following operations on the current device):")
        start_step = len(history) - len(recent) + 1
        for index, item in enumerate(recent, start=start_step):
            parts.append(f"Step{index}: {_clean_action_text(item)}")
    parts.extend(["", "Current Screenshot: <image>", "",
                  "Please analyze the current screenshot and history to generate the next step."])
    return "\n".join(parts)


def request_action(image_path, task_goal, screen_width, screen_height, *,
                   configuration: UIVoyagerConfiguration, history=None,
                   response_format_extension="") -> str | None:
    """Send the original PNG once, without server-side JSON constraints/retries."""
    image_data = base64.b64encode(Path(image_path).read_bytes()).decode("ascii")
    # Upstream inserts the image at this marker, before its closing request.
    # Only replace our final marker: a literal <image> in the user's goal or
    # own action history must remain text and never select a different image.
    prompt_prefix, _, prompt_suffix = _prompt(task_goal, history).rpartition("<image>")
    if not isinstance(response_format_extension, str):
        raise TypeError("response_format_extension must be text")
    messages = [
        {"role": "system", "content": runtime_system_prompt() + response_format_extension},
        {"role": "user", "content": [
            {"type": "text", "text": prompt_prefix},
            {"type": "image_url", "image_url": {"url": "data:image/png;base64," + image_data}},
            {"type": "text", "text": prompt_suffix},
        ]},
    ]
    OpenAI = _openai_class()
    try:
        with OpenAI(api_key=configuration.api_key, base_url=configuration.base_url,
                    timeout=configuration.timeout_seconds, max_retries=0) as client:
            response = client.chat.completions.create(
                model=configuration.model, messages=messages, stream=False,
                max_tokens=configuration.max_tokens, temperature=TEMPERATURE, top_p=TOP_P,
                extra_body={"top_k": TOP_K},
            )
    except Exception as error:
        # Never include raw SDK bodies/URLs/headers: a configured server may
        # echo credentials or image content in its error text.
        status = getattr(error, "status_code", None)
        suffix = f", HTTP {status}" if type(status) is int and 100 <= status <= 599 else ""
        raise RuntimeError(f"UI-Voyager request failed ({type(error).__name__}{suffix})") from None
    try:
        content = response.choices[0].message.content
    except (AttributeError, IndexError, TypeError):
        raise RuntimeError("UI-Voyager response is missing its completion message") from None
    if content is not None and not isinstance(content, str):
        raise RuntimeError("UI-Voyager completion content is not text")
    displayed = content if content is not None else "[空回复]"
    print(f"--- UI-Voyager 完整模型回复 ---\n{displayed}\n----------------------------", flush=True)
    return content

"""Single-request UI-Venus-2 transport; importing it contacts no service."""
from __future__ import annotations

import base64
from dataclasses import dataclass, field
import hashlib
from io import BytesIO
import math
import os
from pathlib import Path
from urllib.parse import urlsplit

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
DEFAULT_MODEL = "UI-Venus-2-9B"
DEFAULT_BASE_URL = "http://127.0.0.1:8012/v1"
DEFAULT_TIMEOUT_SECONDS = 120.0
DEFAULT_MAX_TOKENS = 16384
HISTORY_IMAGES = 2
TEMPERATURE = 1.0
UPSTREAM_COMMIT = "1ffbaf653fb3d5d08e9ea14b013865496d68408e"
PROMPT_FILE = Path(__file__).with_name("prompts") / "ui_venus_2_system.txt"
PROMPT_SHA256 = "627c1f85167d72994d7d3c9da686456d1e9fd0eb3c8438605a1a8596f6e5efa3"


@dataclass(frozen=True)
class UIVenusConfiguration:
    api_key: str = field(default="EMPTY", repr=False)
    model: str = DEFAULT_MODEL
    base_url: str = DEFAULT_BASE_URL
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    max_tokens: int = DEFAULT_MAX_TOKENS

    def __post_init__(self):
        if not isinstance(self.api_key, str) or not self.api_key.strip():
            raise ValueError("UI-Venus api_key must be nonempty text")
        if not isinstance(self.model, str) or not self.model.strip() or any(c.isspace() for c in self.model):
            raise ValueError("UI-Venus model must be an identifier without whitespace")
        if not isinstance(self.base_url, str):
            raise ValueError("UI-Venus base_url must be a plain HTTP(S) URL")
        try:
            parsed = urlsplit(self.base_url)
            valid = (parsed.scheme in {"http", "https"} and parsed.hostname
                     and parsed.username is None and parsed.password is None
                     and not parsed.query and not parsed.fragment
                     and not any(c.isspace() for c in self.base_url))
            parsed.port
        except (ValueError, TypeError):
            valid = False
        if not valid:
            raise ValueError("UI-Venus base_url must be a plain HTTP(S) URL")
        if (type(self.timeout_seconds) not in (int, float)
                or not math.isfinite(self.timeout_seconds) or self.timeout_seconds <= 0):
            raise ValueError("UI-Venus timeout_seconds must be finite and positive")
        if type(self.max_tokens) is not int or self.max_tokens <= 0:
            raise ValueError("UI-Venus max_tokens must be a positive integer")


def _openai_class():
    try:
        from openai import OpenAI
    except ImportError:
        raise ValueError("UI-Venus requires openai; install requirements.txt") from None
    return OpenAI


def system_prompt():
    data = PROMPT_FILE.read_bytes()
    if hashlib.sha256(data).hexdigest() != PROMPT_SHA256:
        raise ValueError("UI-Venus native prompt differs from its pinned source")
    return data.decode("utf-8")


def validate_configuration():
    from dotenv import load_dotenv
    load_dotenv(ENV_FILE, override=False)
    try:
        timeout = float(os.environ.get("UI_VENUS_TIMEOUT_SECONDS", DEFAULT_TIMEOUT_SECONDS))
        tokens = int(os.environ.get("UI_VENUS_MAX_TOKENS", DEFAULT_MAX_TOKENS))
    except ValueError:
        raise ValueError("UI-Venus timeout/tokens must be positive numbers") from None
    configuration = UIVenusConfiguration(
        api_key=os.environ.get("UI_VENUS_API_KEY", "").strip() or "EMPTY",
        model=os.environ.get("UI_VENUS_MODEL", DEFAULT_MODEL).strip(),
        base_url=os.environ.get("UI_VENUS_BASE_URL", DEFAULT_BASE_URL).strip().rstrip("/"),
        timeout_seconds=timeout, max_tokens=tokens)
    system_prompt()
    _openai_class()
    return configuration


def encode_screenshot(png: bytes, width: int, height: int) -> str:
    """Keep original pixels; validate public dimensions before any request."""
    from PIL import Image
    if any(type(value) is not int or value <= 0 for value in (width, height)):
        raise ValueError("UI-Venus screen dimensions must be positive integers")
    with Image.open(BytesIO(png)) as image:
        if image.format != "PNG" or image.size != (width, height):
            raise ValueError("UI-Venus requires the original public PNG and matching dimensions")
        image.verify()
    return base64.b64encode(png).decode("ascii")


def _image_content(image, label):
    return [{"type": "text", "text": label},
            {"type": "image_url", "image_url": {"url": "data:image/png;base64," + image}}]


def build_messages(task_goal, history, current_image):
    """Native full reasoning/action turns; only the last two past PNGs."""
    if not isinstance(task_goal, str) or not task_goal.strip():
        raise ValueError("UI-Venus task must be nonempty text")
    if not isinstance(history, list):
        raise ValueError("UI-Venus history must be a list")
    messages = [{"role": "system", "content": system_prompt().format(user_task=task_goal)}]
    for index, turn in enumerate(history):
        if (not isinstance(turn, dict) or set(turn) != {"image", "raw_response"}
                or any(not isinstance(turn[key], str) for key in ("image", "raw_response"))):
            raise ValueError("UI-Venus history requires native response and encoded PNG")
        content = (_image_content(turn["image"], "History Screenshot:")
                   if index >= len(history) - HISTORY_IMAGES else "")
        messages.extend([{"role": "user", "content": content},
                         {"role": "assistant", "content": turn["raw_response"]}])
    messages.append({"role": "user", "content": _image_content(current_image, "Current Screenshot:\n")})
    return messages


def request_action(image_path, task_goal, screen_width, screen_height, *,
                   configuration: UIVenusConfiguration, history=None):
    image = encode_screenshot(Path(image_path).read_bytes(), screen_width, screen_height)
    messages = build_messages(task_goal, [] if history is None else history, image)
    OpenAI = _openai_class()
    try:
        with OpenAI(api_key=configuration.api_key, base_url=configuration.base_url,
                    timeout=configuration.timeout_seconds, max_retries=0) as client:
            response = client.chat.completions.create(
                model=configuration.model, messages=messages, stream=False,
                temperature=TEMPERATURE, max_tokens=configuration.max_tokens,
                extra_body={"repetition_penalty": 1.05, "frequency_penalty": 0.3})
    except Exception as error:
        status = getattr(error, "status_code", None)
        suffix = f", HTTP {status}" if type(status) is int and 100 <= status <= 599 else ""
        raise RuntimeError(f"UI-Venus request failed ({type(error).__name__}{suffix})") from None
    try:
        message = response.choices[0].message
        content = message.content
    except (AttributeError, IndexError, TypeError):
        raise RuntimeError("UI-Venus response is missing its completion message") from None
    if content is None:
        content = ""
    if not isinstance(content, str):
        raise RuntimeError("UI-Venus completion content is not text")
    reasoning = getattr(message, "reasoning_content", None) or getattr(message, "reasoning", None)
    if reasoning is not None and not isinstance(reasoning, str):
        raise RuntimeError("UI-Venus completion reasoning is not text")
    if reasoning and "<think>" not in content:
        content = f"<think>{reasoning}</think>\n{content}"
    return content

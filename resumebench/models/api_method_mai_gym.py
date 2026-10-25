"""Single-request MAI-Gym transport; importing it contacts no service."""
from __future__ import annotations

import base64
from dataclasses import dataclass, field
import hashlib
from io import BytesIO
import json
import math
import os
from pathlib import Path
from urllib.parse import urlsplit

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
DEFAULT_MODEL = "MAI-Gym-9B"
DEFAULT_BASE_URL = "http://127.0.0.1:8014/v1"
DEFAULT_TIMEOUT_SECONDS = 600.0
DEFAULT_MAX_TOKENS = None
WINDOW_SIZE = 10
OVERLAP = 2
TEMPERATURE = 0.0
UPSTREAM_COMMIT = "dc279a3735f0d59f9b9b9806f1fc8cd99c28e6f9"
PROMPT_FILE = Path(__file__).with_name("prompts") / "mai_gym_mobile_use_windows_wise_system.j2"
AVAILABLE_APPS = ["Clock", "Contacts", "Google Calendar", "Tasks.org", "Markor",
                  "Fossify File Manager", "Fossify Gallery", "VLC", "Wikipedia",
                  "AntennaPod", "ReadEra", "Chrome", "Google Maps", "Amazon Shopping",
                  "YouTube", "Google Translate", "Loop Habit Tracker", "Breezy Weather"]
PROMPT_SHA256 = "42f6199d3d069fe66efa001812ed6f08f27eaca39725beda254619da79499085"


@dataclass(frozen=True)
class MAIGymConfiguration:
    max_tokens: int
    api_key: str = field(default="EMPTY", repr=False)
    model: str = DEFAULT_MODEL
    base_url: str = DEFAULT_BASE_URL
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    temperature: float = TEMPERATURE
    top_p: float = 1.0

    def __post_init__(self):
        if not isinstance(self.api_key, str) or not self.api_key.strip():
            raise ValueError("MAIGym api_key must be nonempty text")
        if not isinstance(self.model, str) or not self.model.strip() or any(c.isspace() for c in self.model):
            raise ValueError("MAIGym model must be an identifier without whitespace")
        if not isinstance(self.base_url, str):
            raise ValueError("MAIGym base_url must be a plain HTTP(S) URL")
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
            raise ValueError("MAIGym base_url must be a plain HTTP(S) URL")
        if (type(self.timeout_seconds) not in (int, float)
                or not math.isfinite(self.timeout_seconds) or self.timeout_seconds <= 0):
            raise ValueError("MAIGym timeout_seconds must be finite and positive")
        if type(self.max_tokens) is not int or self.max_tokens <= 0:
            raise ValueError("MAIGym max_tokens must be a positive integer")

        if type(self.temperature) not in (int, float) or not math.isfinite(self.temperature) or not 0 <= self.temperature <= 2:
            raise ValueError("MAIGym temperature must be finite within [0, 2]")
        if type(self.top_p) not in (int, float) or not math.isfinite(self.top_p) or not 0 < self.top_p <= 1:
            raise ValueError("MAIGym top_p must be finite within (0, 1]")


def _openai_class():
    try:
        from openai import OpenAI
    except ImportError:
        raise ValueError("MAIGym requires openai; install requirements.txt") from None
    return OpenAI


def system_prompt():
    data = PROMPT_FILE.read_bytes()
    if hashlib.sha256(data).hexdigest() != PROMPT_SHA256:
        raise ValueError("MAIGym native prompt differs from its pinned source")
    template = data.decode("utf-8")
    before, rest = template.split("{% if tools -%}", 1)
    _, after = rest.split("{% endif -%}", 1)
    return (before + after).replace("{{ apps }}", json.dumps(AVAILABLE_APPS, ensure_ascii=False)).strip()


def validate_configuration():
    from dotenv import load_dotenv
    load_dotenv(ENV_FILE, override=False)
    if not os.environ.get("MAI_GYM_MAX_TOKENS", "").strip():
        raise ValueError("Set MAI_GYM_MAX_TOKENS explicitly; the upstream client has no fixed output limit")
    try:
        timeout = float(os.environ.get("MAI_GYM_TIMEOUT_SECONDS", DEFAULT_TIMEOUT_SECONDS))
        tokens = int(os.environ["MAI_GYM_MAX_TOKENS"])
    except ValueError:
        raise ValueError("MAIGym timeout/tokens must be positive numbers") from None
    configuration = MAIGymConfiguration(
        api_key=os.environ.get("MAI_GYM_API_KEY", "").strip() or "EMPTY",
        model=os.environ.get("MAI_GYM_MODEL", DEFAULT_MODEL).strip(),
        base_url=os.environ.get("MAI_GYM_BASE_URL", DEFAULT_BASE_URL).strip().rstrip("/"),
        timeout_seconds=timeout, max_tokens=tokens,
        temperature=float(os.environ.get("MAI_GYM_TEMPERATURE", TEMPERATURE)),
        top_p=float(os.environ.get("MAI_GYM_TOP_P", "1.0")))
    system_prompt()
    _openai_class()
    return configuration


def encode_screenshot(png: bytes, width: int, height: int) -> str:
    """Keep original pixels; validate public dimensions before any request."""
    from PIL import Image
    if any(type(value) is not int or value <= 0 for value in (width, height)):
        raise ValueError("MAIGym screen dimensions must be positive integers")
    with Image.open(BytesIO(png)) as image:
        if image.format != "PNG" or image.size != (width, height):
            raise ValueError("MAIGym requires the original public PNG and matching dimensions")
        image.verify()
    return base64.b64encode(png).decode("ascii")


HISTORY_IMAGE_PLACEHOLDER = "<image_collapsed>"


def build_messages(task_goal, history, current_image):
    """Native W=10/overlap=2 image window, including invalid-attempt observations."""
    if not isinstance(task_goal, str) or not task_goal.strip() or not isinstance(history, list):
        raise ValueError("MAIGym requires a task and native history list")
    start = max(0, (WINDOW_SIZE - OVERLAP) * ((len(history) - OVERLAP) // (WINDOW_SIZE - OVERLAP)))
    messages = [{"role": "system", "content": system_prompt()},
                {"role": "user", "content": [{"type": "text", "text": task_goal}]}]
    for index, turn in enumerate([*history, {"image": current_image, "raw_response": None}]):
        if (not isinstance(turn, dict) or set(turn) != {"image", "raw_response"}
                or not isinstance(turn['image'], str)
                or (turn['raw_response'] is not None and not isinstance(turn['raw_response'], str))):
            raise ValueError("MAIGym history requires native responses and screenshots")
        content = (HISTORY_IMAGE_PLACEHOLDER if index < start else
                   [{"type": "image_url", "image_url": {"url": "data:image/png;base64," + turn['image']}}])
        messages.append({"role": "user", "content": content})
        if turn['raw_response'] is not None:
            messages.append({"role": "assistant", "content": turn['raw_response']})
    return messages


def _text(value):
    """Mirror the official HTTP transport's reasoning/content reconstruction."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return ''.join(_text(part) for part in value)
    if isinstance(value, dict):
        return _text(value.get('text', value.get('content')))
    return str(value)


def response_text(data):
    try:
        choice = data['choices'][0]
        message = choice['message']
        if message.get('tool_calls'):
            raise ValueError("Disable server tool-call extraction for MAIGym native text")
        content = _text(message.get('content'))
        candidates = [item.get(key) for item in (message, choice, data)
                      for key in ('reasoning_content', 'reasoning', 'analysis')]
        reasoning = next((text for item in candidates if (text := _text(item)).strip()), '')
        if reasoning and '<think' not in content:
            content = '<think>' + reasoning + '</think>' + content
        return content
    except (KeyError, IndexError, TypeError, AttributeError):
        raise RuntimeError("MAIGym response is missing a valid completion message") from None


def request_action(image_path, task_goal, screen_width, screen_height, *,
                   configuration: MAIGymConfiguration, history=None):
    image = encode_screenshot(Path(image_path).read_bytes(), screen_width, screen_height)
    messages = build_messages(task_goal, [] if history is None else history, image)
    OpenAI = _openai_class()
    try:
        with OpenAI(api_key=configuration.api_key, base_url=configuration.base_url,
                    timeout=configuration.timeout_seconds, max_retries=0) as client:
            response = client.chat.completions.create(
                model=configuration.model, messages=messages, stream=False,
                temperature=configuration.temperature, top_p=configuration.top_p,
                max_tokens=configuration.max_tokens)
    except Exception as error:
        status = getattr(error, 'status_code', None)
        suffix = f", HTTP {status}" if type(status) is int and 100 <= status <= 599 else ""
        raise RuntimeError(f"MAIGym request failed ({type(error).__name__}{suffix})") from None
    return response_text(response.model_dump())

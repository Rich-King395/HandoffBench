"""Single-request OpenMobile-2 transport; importing it contacts no service."""
from __future__ import annotations

import base64
from copy import deepcopy
from dataclasses import dataclass, field
import hashlib
from io import BytesIO
import math
import os
from pathlib import Path
from urllib.parse import urlsplit

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
DEFAULT_MODEL = "OpenMobile-2-9B"
DEFAULT_BASE_URL = "http://127.0.0.1:8013/v1"
DEFAULT_TIMEOUT_SECONDS = 300.0
DEFAULT_MAX_TOKENS = None
HISTORY_IMAGES = 3
TEMPERATURE = 0.0
UPSTREAM_COMMIT = "06e8beda67cc888fd5a47c4d27380ae05fc11db7"
PROMPT_FILE = Path(__file__).with_name("prompts") / "openmobile_2_system.txt"
PROMPT_SHA256 = "340c48f72b0d9a97fbff87cc6b5af52ec75e6d788b8773bb53ec9578d67748c1"


@dataclass(frozen=True)
class OpenMobileConfiguration:
    max_tokens: int
    api_key: str = field(default="EMPTY", repr=False)
    model: str = DEFAULT_MODEL
    base_url: str = DEFAULT_BASE_URL
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS

    def __post_init__(self):
        if not isinstance(self.api_key, str) or not self.api_key.strip():
            raise ValueError("OpenMobile api_key must be nonempty text")
        if not isinstance(self.model, str) or not self.model.strip() or any(c.isspace() for c in self.model):
            raise ValueError("OpenMobile model must be an identifier without whitespace")
        if not isinstance(self.base_url, str):
            raise ValueError("OpenMobile base_url must be a plain HTTP(S) URL")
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
            raise ValueError("OpenMobile base_url must be a plain HTTP(S) URL")
        if (type(self.timeout_seconds) not in (int, float)
                or not math.isfinite(self.timeout_seconds) or self.timeout_seconds <= 0):
            raise ValueError("OpenMobile timeout_seconds must be finite and positive")
        if type(self.max_tokens) is not int or self.max_tokens <= 0:
            raise ValueError("OpenMobile max_tokens must be a positive integer")


def _openai_class():
    try:
        from openai import OpenAI
    except ImportError:
        raise ValueError("OpenMobile requires openai; install requirements.txt") from None
    return OpenAI


def system_prompt():
    data = PROMPT_FILE.read_bytes()
    if hashlib.sha256(data).hexdigest() != PROMPT_SHA256:
        raise ValueError("OpenMobile native prompt differs from its pinned source")
    return data.decode("utf-8")


def validate_configuration():
    from dotenv import load_dotenv
    load_dotenv(ENV_FILE, override=False)
    if not os.environ.get("OPENMOBILE_MAX_TOKENS", "").strip():
        raise ValueError("Set OPENMOBILE_MAX_TOKENS explicitly; the upstream client has no fixed output limit")
    try:
        timeout = float(os.environ.get("OPENMOBILE_TIMEOUT_SECONDS", DEFAULT_TIMEOUT_SECONDS))
        tokens = int(os.environ["OPENMOBILE_MAX_TOKENS"])
    except ValueError:
        raise ValueError("OpenMobile timeout/tokens must be positive numbers") from None
    configuration = OpenMobileConfiguration(
        api_key=os.environ.get("OPENMOBILE_API_KEY", "").strip() or "EMPTY",
        model=os.environ.get("OPENMOBILE_MODEL", DEFAULT_MODEL).strip(),
        base_url=os.environ.get("OPENMOBILE_BASE_URL", DEFAULT_BASE_URL).strip().rstrip("/"),
        timeout_seconds=timeout, max_tokens=tokens)
    system_prompt()
    _openai_class()
    return configuration


def encode_screenshot(png: bytes, width: int, height: int) -> str:
    """Keep original pixels; validate public dimensions before any request."""
    from PIL import Image
    if any(type(value) is not int or value <= 0 for value in (width, height)):
        raise ValueError("OpenMobile screen dimensions must be positive integers")
    with Image.open(BytesIO(png)) as image:
        if image.format != "PNG" or image.size != (width, height):
            raise ValueError("OpenMobile requires the original public PNG and matching dimensions")
        image.verify()
    return base64.b64encode(png).decode("ascii")


COLLAPSED_SCREENSHOT_TEXT = "This screenshot has been collapsed."
USER_PROMPT = "The user query: {instruction}\n"


def _image_part(encoded):
    return {"type": "image_url", "image_url": {"url": "data:image/png;base64," + encoded}}


def build_messages(task_goal, history, current_image):
    """Rebuild the native session; retain three image slots including current."""
    if not isinstance(task_goal, str) or not task_goal.strip():
        raise ValueError("OpenMobile task must be nonempty text")
    if not isinstance(history, list):
        raise ValueError("OpenMobile history must be a list")
    for turn in history:
        if (not isinstance(turn, dict) or set(turn) != {"image", "raw_response"}
                or any(not isinstance(turn[k], str) for k in ("image", "raw_response"))):
            raise ValueError("OpenMobile history requires own native responses and PNGs")
    images = [t["image"] for t in history] + [current_image]
    cutoff = max(0, len(images) - HISTORY_IMAGES)

    def image(index):
        return (_image_part(images[index]) if index >= cutoff
                else {"type": "text", "text": COLLAPSED_SCREENSHOT_TEXT})

    messages = [
        {"role": "system", "content": [{"type": "text", "text": system_prompt()}]},
        {"role": "user", "content": [{"type": "text", "text": USER_PROMPT.format(instruction=task_goal)}, image(0)]},
    ]
    for index, turn in enumerate(history, 1):
        messages.extend([
            {"role": "assistant", "content": turn["raw_response"]},
            {"role": "tool", "tool_call_id": f"mobile_use_{index}",
             "content": [image(index)], "name": "mobile_use"},
        ])
    return messages


def request_action(image_path, task_goal, screen_width, screen_height, *,
                   configuration: OpenMobileConfiguration, history=None):
    image = encode_screenshot(Path(image_path).read_bytes(), screen_width, screen_height)
    messages = build_messages(task_goal, [] if history is None else history, image)
    OpenAI = _openai_class()
    try:
        with OpenAI(api_key=configuration.api_key, base_url=configuration.base_url,
                    timeout=configuration.timeout_seconds, max_retries=0) as client:
            response = client.chat.completions.create(
                model=configuration.model, messages=messages, stream=False,
                temperature=TEMPERATURE, max_tokens=configuration.max_tokens,
                extra_body={"chat_template_kwargs": {"enable_thinking": False}})
    except Exception as error:
        status = getattr(error, "status_code", None)
        suffix = f", HTTP {status}" if type(status) is int and 100 <= status <= 599 else ""
        raise RuntimeError(f"OpenMobile request failed ({type(error).__name__}{suffix})") from None
    try:
        message = response.choices[0].message
        content = message.content
        calls = [{"name": call.function.name, "arguments": deepcopy(call.function.arguments)}
                 for call in (getattr(message, "tool_calls", None) or [])]
    except (AttributeError, IndexError, TypeError):
        raise RuntimeError("OpenMobile response is missing a valid completion message") from None
    if content is not None and not isinstance(content, str):
        raise RuntimeError("OpenMobile completion content is not text")
    reasoning = getattr(message, "reasoning_content", None) or getattr(message, "reasoning", None) or ""
    if not isinstance(reasoning, str):
        raise RuntimeError("OpenMobile completion reasoning is not text")
    return {"content": content or "", "tool_calls": calls, "reasoning": reasoning}

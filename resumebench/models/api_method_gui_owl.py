"""Single-request local transport for the pinned GUI-Owl 1.5 mobile protocol.

The MIT prompt and native message layout are preserved. Importing this module
neither reads credentials nor imports an optional SDK or contacts a service.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass, field
from datetime import date, datetime
import hashlib
import io
import math
import os
from pathlib import Path
import re
from urllib.parse import urlsplit


ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
DEFAULT_MODEL = "GUI-Owl-1.5-4B-Instruct"
DEFAULT_BASE_URL = "http://127.0.0.1:8002/v1"
DEFAULT_TIMEOUT_SECONDS = 180.0
DEFAULT_MAX_TOKENS = 2048
TEMPERATURE = 0.6
TOP_P = 0.95
TOP_K = 40
HISTORY_IMAGES = 4  # Four own prior frames plus the fresh current screenshot.
IMAGE_FACTOR = 28
IMAGE_MIN_PIXELS = 3136
IMAGE_MAX_PIXELS = 10035200
UPSTREAM_COMMIT = "11cea575561fb7800b5fb6b6cafa56f7a91de11f"
MODEL_REVISION = "3f061c2c562cc860c42bf32542a70e07a7ff4840"
PROMPT_FILE = Path(__file__).with_name("prompts") / "gui_owl_mobile_use.txt"
PROMPT_SHA256 = "28235cbaf0bd969239f5cdd3f1fa67a59edf8de4a39c49e96011feac2fbf62fe"


@dataclass(frozen=True)
class GUIOwlConfiguration:
    api_key: str = field(default="EMPTY", repr=False)
    model: str = DEFAULT_MODEL
    base_url: str = DEFAULT_BASE_URL
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    max_tokens: int = DEFAULT_MAX_TOKENS


@dataclass(frozen=True)
class Screenshot:
    """Immutable public image; retain only four of these between decisions."""
    url: str = field(repr=False)
    path: str
    original_size: tuple[int, int]
    request_size: tuple[int, int]
    sha256: str


def _openai_class():
    try:
        from openai import OpenAI
    except ImportError:
        raise ValueError("GUI-Owl requires openai; install requirements.txt") from None
    return OpenAI


def system_prompt():
    try:
        data = PROMPT_FILE.read_bytes()
    except OSError:
        raise ValueError("GUI-Owl pinned native prompt is unavailable") from None
    if hashlib.sha256(data).hexdigest() != PROMPT_SHA256:
        raise ValueError("GUI-Owl prompt differs from its pinned upstream source")
    return data.decode("utf-8")


def validate_configuration():
    try:
        from dotenv import load_dotenv
    except ImportError:
        raise ValueError("GUI-Owl requires python-dotenv; install requirements.txt") from None
    load_dotenv(ENV_FILE, override=False)
    model = os.environ.get("GUI_OWL_MODEL", DEFAULT_MODEL).strip()
    if not model or any(c.isspace() for c in model):
        raise ValueError("GUI_OWL_MODEL must be a nonempty identifier without whitespace")
    base_url = os.environ.get("GUI_OWL_BASE_URL", DEFAULT_BASE_URL).strip().rstrip("/")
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
        raise ValueError("GUI_OWL_BASE_URL must be an HTTP(S) URL without credentials, query or fragment")
    try:
        timeout = float(os.environ.get("GUI_OWL_TIMEOUT_SECONDS", DEFAULT_TIMEOUT_SECONDS))
    except ValueError:
        timeout = float("nan")
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("GUI_OWL_TIMEOUT_SECONDS must be finite and positive")
    try:
        tokens = int(os.environ.get("GUI_OWL_MAX_TOKENS", DEFAULT_MAX_TOKENS))
    except ValueError:
        tokens = 0
    if tokens <= 0:
        raise ValueError("GUI_OWL_MAX_TOKENS must be a positive integer")
    system_prompt()
    _openai_class()
    return GUIOwlConfiguration(
        api_key=os.environ.get("GUI_OWL_API_KEY", "").strip() or "EMPTY",
        model=model, base_url=base_url, timeout_seconds=timeout, max_tokens=tokens)


def model_image_size(width, height):
    """Match pinned mobile_use/utils.py's locally defined smart_resize."""
    if any(type(v) is not int or v <= 0 for v in (width, height)):
        raise ValueError("Image dimensions must be positive integers")
    if max(width, height) / min(width, height) > 200:
        raise ValueError("GUI-Owl image aspect ratio exceeds 200")
    factor = IMAGE_FACTOR
    h = max(factor, round(height / factor) * factor)
    w = max(factor, round(width / factor) * factor)
    if h * w > IMAGE_MAX_PIXELS:
        beta = math.sqrt(height * width / IMAGE_MAX_PIXELS)
        h, w = math.floor(height / beta / factor) * factor, math.floor(width / beta / factor) * factor
    elif h * w < IMAGE_MIN_PIXELS:
        beta = math.sqrt(IMAGE_MIN_PIXELS / (height * width))
        h, w = math.ceil(height * beta / factor) * factor, math.ceil(width * beta / factor) * factor
    return w, h


def encode_screenshot(path, expected_size=None):
    """Snapshot the public PNG so later captures cannot alter own history."""
    from PIL import Image

    path = Path(path)
    with Image.open(path) as image:
        original_size = image.size
        if image.format != "PNG" or (expected_size is not None and original_size != expected_size):
            raise ValueError("GUI-Owl requires the original public PNG at the observation dimensions")
        request_size = model_image_size(*original_size)
        # Exact upstream call: Pillow chooses its default resampling mode.
        resized = image.resize(request_size)
        buffer = io.BytesIO()
        resized.save(buffer, format="PNG")
    encoded = buffer.getvalue()
    return Screenshot("data:image/png;base64," + base64.b64encode(encoded).decode("ascii"),
                      str(path), original_size, request_size, hashlib.sha256(encoded).hexdigest())


def build_messages(current_image, goal, history=None, *, today=None, response_format_extension=""):
    """Pinned mobile history: four own image/output pairs, older Action prose.

    Convert native file-image references to OpenAI image_url blocks. Dates
    come from the public goal, never the host clock: benchmark snapshots can
    use a different day. Explicit today is only for callers supplying a known
    public date (and native-layout verification). No runner metadata is used.
    """
    if not isinstance(goal, str) or not goal.strip():
        raise ValueError("GUI-Owl requires a nonempty task instruction")
    if not isinstance(current_image, Screenshot):
        raise ValueError("GUI-Owl requires a snapshotted public screenshot")
    if history is None:
        history = []
    if not isinstance(history, list):
        raise ValueError("GUI-Owl history must be a list")
    for item in history:
        if (not isinstance(item, dict) or set(item) != {"output", "image"}
                or not isinstance(item["output"], str)
                or (item["image"] is not None and not isinstance(item["image"], Screenshot))):
            raise ValueError("GUI-Owl history requires own native outputs and public image snapshots")
    start = max(0, len(history) - HISTORY_IMAGES)
    previous = []
    for index, item in enumerate(history[:start], 1):
        text = item["output"]
        if "Action:" in text and "<tool_call>" in text:
            text = text.split("Action:")[1].split("<tool_call>")[0].strip()
        previous.append(f"Step {index}: {text}")
    previous_text = "\n".join(previous) if previous else "None"
    instruction_goal = goal
    if today is not None:
        if not isinstance(today, (date, datetime)):
            raise ValueError("GUI-Owl explicit public date must be a date or datetime")
        weekdays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        formatted_date = today.strftime("%Y-%m-%d") + " " + weekdays[today.weekday()]
        instruction_goal = f"Today's date is: {formatted_date}.{goal}"
    instruction = ("Please generate the next move according to the UI screenshot, "
                   "instruction and previous actions.\n\n"
                   f"Instruction: {instruction_goal}\n\n"
                   f"Previous actions:\n{previous_text}")
    if not isinstance(response_format_extension, str):
        raise TypeError("response_format_extension must be text")
    messages = [{"role": "system", "content": [{"type": "text", "text": system_prompt() + response_format_extension}]}]
    for index, item in enumerate(history[start:]):
        if item["image"] is None:
            raise ValueError("GUI-Owl recent own history is missing its screenshot")
        content = [{"type": "text", "text": instruction}] if index == 0 else []
        content.append({"type": "image_url", "image_url": {"url": item["image"].url}})
        messages.append({"role": "user", "content": content})
        messages.append({"role": "assistant", "content": [{"type": "text", "text": item["output"]}]})
    content = [] if history else [{"type": "text", "text": instruction}]
    content.append({"type": "image_url", "image_url": {"url": current_image.url}})
    messages.append({"role": "user", "content": content})
    return messages


def sanitize_evidence(value, configuration):
    """Exclude credentials and image payloads from printed/audit evidence."""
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
    OpenAI = _openai_class()
    try:
        with OpenAI(api_key=configuration.api_key, base_url=configuration.base_url,
                    timeout=configuration.timeout_seconds, max_retries=0) as client:
            response = client.chat.completions.create(
                model=configuration.model, messages=messages, stream=False,
                max_tokens=configuration.max_tokens, temperature=TEMPERATURE, top_p=TOP_P,
                extra_body={"top_k": TOP_K})
    except Exception as error:
        status = getattr(error, "status_code", None)
        suffix = f", HTTP {status}" if type(status) is int and 100 <= status <= 599 else ""
        raise RuntimeError(f"GUI-Owl request failed ({type(error).__name__}{suffix})") from None
    try:
        message = response.choices[0].message
        content = message.content
    except (AttributeError, IndexError, TypeError):
        raise RuntimeError("GUI-Owl response is missing its completion message") from None
    if content is not None and not isinstance(content, str):
        raise RuntimeError("GUI-Owl completion content must be text")
    if getattr(message, "tool_calls", None):
        raise RuntimeError("GUI-Owl requires a native text tool_call, not API tool_calls")
    displayed = sanitize_evidence(content if content is not None else "[空回复]", configuration)
    print(f"--- GUI-Owl 完整模型回复 ---\n{displayed}\n----------------------------", flush=True)
    return content

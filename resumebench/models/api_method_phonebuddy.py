"""One-request transport for the released PhoneBuddy screenshot/history protocol.

The upstream prompt is a pinned, separately downloaded runtime asset. Importing
this module reads neither that asset nor credentials and does not import an SDK.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass, field
import hashlib
import io
import math
import os
from pathlib import Path
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = ROOT / ".env"
DEFAULT_MODEL = "PhoneBuddy-4B"
DEFAULT_BASE_URL = "http://127.0.0.1:8001/v1"
DEFAULT_TIMEOUT_SECONDS = 180.0
DEFAULT_MAX_TOKENS = 8192
DEFAULT_PROMPT_PATH = ROOT / ".runtime/phonebuddy/phonebuddy_system_prompt.txt"
PROMPT_SHA256 = "001c9b1ed845ba3e170f1d388db8ab6687a04a5f651219fc2166bac80f11c2f8"
UPSTREAM_COMMIT = "d0c2d37dde812388d52d925e441773ebc28a2113"
MODEL_REVISION = "33da1a86caa29ccd56f660c03e85c89d9c751b3d"
TEMPERATURE = 0.0
TOP_P = 1.0
TOP_K = -1


@dataclass(frozen=True)
class PhoneBuddyConfiguration:
    api_key: str = field(default="EMPTY", repr=False)
    model: str = DEFAULT_MODEL
    base_url: str = DEFAULT_BASE_URL
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    max_tokens: int = DEFAULT_MAX_TOKENS
    prompt_path: Path = DEFAULT_PROMPT_PATH


def _openai_class():
    try:
        from openai import OpenAI
    except ImportError:
        raise ValueError("PhoneBuddy requires openai; install requirements.txt") from None
    return OpenAI


def system_prompt(path=DEFAULT_PROMPT_PATH):
    """Verify the exact UTF-8 upstream literal, including its whitespace."""
    try:
        data = Path(path).read_bytes()
    except OSError:
        raise ValueError("PhoneBuddy prompt is unavailable; run scripts/download_phonebuddy.py") from None
    if hashlib.sha256(data).hexdigest() != PROMPT_SHA256:
        raise ValueError("PhoneBuddy prompt differs from its pinned upstream source")
    return data.decode("utf-8")


def validate_configuration():
    try:
        from dotenv import load_dotenv
    except ImportError:
        raise ValueError("PhoneBuddy requires python-dotenv; install requirements.txt") from None
    load_dotenv(ENV_FILE, override=False)
    model = os.environ.get("PHONEBUDDY_MODEL", DEFAULT_MODEL).strip()
    if not model or any(c.isspace() for c in model):
        raise ValueError("PHONEBUDDY_MODEL must be a nonempty identifier without whitespace")
    base_url = os.environ.get("PHONEBUDDY_BASE_URL", DEFAULT_BASE_URL).strip().rstrip("/")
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
        raise ValueError("PHONEBUDDY_BASE_URL must be an HTTP(S) URL without credentials, query or fragment")
    try:
        timeout = float(os.environ.get("PHONEBUDDY_TIMEOUT_SECONDS", DEFAULT_TIMEOUT_SECONDS))
    except ValueError:
        timeout = float("nan")
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("PHONEBUDDY_TIMEOUT_SECONDS must be finite and positive")
    try:
        tokens = int(os.environ.get("PHONEBUDDY_MAX_TOKENS", DEFAULT_MAX_TOKENS))
    except ValueError:
        tokens = 0
    if tokens <= 0:
        raise ValueError("PHONEBUDDY_MAX_TOKENS must be a positive integer")
    path = Path(os.environ.get("PHONEBUDDY_PROMPT_PATH", str(DEFAULT_PROMPT_PATH))).expanduser()
    if not path.is_absolute():
        path = ROOT / path
    system_prompt(path)
    _openai_class()
    return PhoneBuddyConfiguration(
        api_key=os.environ.get("PHONEBUDDY_API_KEY", "").strip() or "EMPTY",
        model=model, base_url=base_url, timeout_seconds=timeout,
        max_tokens=tokens, prompt_path=path.resolve())


def build_messages(image_path, goal, history, *, prompt_path=DEFAULT_PROMPT_PATH,
                   response_format_extension=""):
    """Released layout: empty system; tool prompt, one JPEG, instruction/history.

    ``history`` consists solely of the adapter's own validated native outputs;
    neither the runner's XML nor its richer history dictionaries enter here.
    """
    from PIL import Image

    if not isinstance(goal, str) or not goal.strip():
        raise ValueError("PhoneBuddy requires a nonempty task instruction")
    instruction = "# Instruction\n" + goal
    entries = []
    for index, item in enumerate(history or [], 1):
        if (not isinstance(item, dict) or set(item) != {"thought", "action_str"}
                or any(not isinstance(value, str) for value in item.values())):
            raise ValueError("PhoneBuddy history requires native thought/action strings")
        entries.append(f"- Step {index}:\nThought: {item['thought']}\nAction: {item['action_str']}")
    if entries:
        instruction += "\n\n# History of Previous Actions\n" + "\n".join(entries)
    with Image.open(image_path) as image:
        buffer = io.BytesIO()
        image.convert("RGB").save(buffer, format="JPEG", quality=90)
    url = "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")
    if not isinstance(response_format_extension, str):
        raise TypeError("response_format_extension must be text")
    return [{"role": "system", "content": ""}, {"role": "user", "content": [
        {"type": "text", "text": system_prompt(prompt_path) + response_format_extension},
        {"type": "image_url", "image_url": {"url": url}},
        {"type": "text", "text": instruction},
    ]}]


def _response_text(message):
    """Handle raw text and servers that split Qwen reasoning from final content."""
    content = getattr(message, "content", None)
    reasoning = getattr(message, "reasoning_content", None)
    alternate = getattr(message, "reasoning", None)
    for part in (content, reasoning, alternate):
        if part is not None and not isinstance(part, str):
            raise RuntimeError("PhoneBuddy completion content/reasoning must be text")
    if reasoning and alternate and reasoning != alternate:
        raise RuntimeError("PhoneBuddy response contains conflicting reasoning fields")
    reasoning = reasoning or alternate
    if not content:
        # The released runner also permits a full raw completion in reasoning.
        return reasoning or content
    if reasoning and reasoning != content:
        # A server's separate reasoning field is never executable. It may
        # discuss an example tool call; the parser ignores the completed block
        # and still requires exactly one executable call in final content.
        return "<think>" + reasoning + "</think>\n" + content
    return content


def request_action(image_path, goal, *, configuration, history=None, response_format_extension=""):
    messages = build_messages(image_path, goal, history, prompt_path=configuration.prompt_path,
                              response_format_extension=response_format_extension)
    OpenAI = _openai_class()
    try:
        with OpenAI(api_key=configuration.api_key, base_url=configuration.base_url,
                    timeout=configuration.timeout_seconds, max_retries=0) as client:
            response = client.chat.completions.create(
                model=configuration.model, messages=messages, stream=False,
                max_completion_tokens=configuration.max_tokens,
                temperature=TEMPERATURE, top_p=TOP_P,
                extra_body={"top_k": TOP_K, "repetition_penalty": 1.0,
                            "skip_special_tokens": False,
                            "chat_template_kwargs": {"enable_thinking": True}},
            )
    except Exception as error:
        status = getattr(error, "status_code", None)
        suffix = f", HTTP {status}" if type(status) is int and 100 <= status <= 599 else ""
        raise RuntimeError(f"PhoneBuddy request failed ({type(error).__name__}{suffix})") from None
    try:
        message = response.choices[0].message
    except (AttributeError, IndexError, TypeError):
        raise RuntimeError("PhoneBuddy response is missing its completion message") from None
    content = _response_text(message)
    displayed = content if content is not None else "[空回复]"
    print(f"--- PhoneBuddy 完整模型回复 ---\n{displayed}\n----------------------------", flush=True)
    return content

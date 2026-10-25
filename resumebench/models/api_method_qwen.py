"""Qwen screenshot adapter; configuration and provider SDKs are loaded lazily."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
import os
from pathlib import Path
import time

from .cloud_common import (
    CloudModelOutputError, DEFAULT_PROXY_MODE, DEFAULT_TIMEOUT_SECONDS,
    safe_error, screenshot_base64, validate_values,
)
from .qwen_model import ENABLE_THINKING, MODEL_ID, action_prompt
from .qwen_transport import QwenAPIError, request_text

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
DEFAULT_MODEL = MODEL_ID
DEFAULT_MAX_OUTPUT_TOKENS = 4096
DEFAULT_BASE_URL = ""
NATIVE_BASE_URL = "https://dashscope.aliyuncs.com/api/v1"
DEFAULT_TOTAL_TIMEOUT_SECONDS = None
MAX_CONNECTION_RETRIES = 0
TRANSPORT_POLICY_VERSION = 2
TOTAL_DEADLINE_ENFORCED = False
NATIVE_TIMEOUT_ENFORCED = False


@dataclass(frozen=True)
class QwenConfiguration:
    api_key: str = field(repr=False)
    model: str = DEFAULT_MODEL
    base_url: str = DEFAULT_BASE_URL
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    total_timeout_seconds: float | None = DEFAULT_TOTAL_TIMEOUT_SECONDS
    proxy_mode: str = DEFAULT_PROXY_MODE
    max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS


def _validate_values(configuration):
    if not isinstance(configuration.base_url, str):
        raise ValueError("QWEN_BASE_URL must be an HTTP(S) URL or empty for DashScope native")
    # The empty URL intentionally selects the existing native DashScope route.
    validate_values(replace(configuration, base_url=configuration.base_url or NATIVE_BASE_URL,
                            total_timeout_seconds=configuration.timeout_seconds), "QWEN")
    if configuration.total_timeout_seconds is not None:
        raise ValueError("Qwen SDK transport does not support an adapter total timeout")
    if configuration.proxy_mode != "environment":
        raise ValueError("QWEN_PROXY_MODE currently supports only environment")


def validate_configuration() -> QwenConfiguration:
    """Read configuration once when requested; never perform an API request."""
    from dotenv import load_dotenv

    load_dotenv(ENV_FILE, override=False)
    api_key = os.environ.get("DASHSCOPE_API_KEY", "").strip()
    if not api_key:
        raise ValueError("Qwen API key is not configured; set DASHSCOPE_API_KEY in .env or the environment")
    defaults = QwenConfiguration(api_key=api_key)
    values = {"api_key": api_key}
    for name in ("model", "base_url"):
        values[name] = os.environ.get(f"QWEN_{name.upper()}", getattr(defaults, name)).strip()
    values["base_url"] = values["base_url"].rstrip("/")
    try:
        values["timeout_seconds"] = float(os.environ.get("QWEN_TIMEOUT_SECONDS", str(defaults.timeout_seconds)))
    except ValueError:
        values["timeout_seconds"] = float("nan")
    try:
        values["max_output_tokens"] = int(os.environ.get("QWEN_MAX_OUTPUT_TOKENS", str(defaults.max_output_tokens)))
    except ValueError:
        values["max_output_tokens"] = None
    configuration = QwenConfiguration(**values)
    _validate_values(configuration)
    return configuration


def request_action(image_path, task_goal, screen_width, screen_height, *, configuration: QwenConfiguration,
                   history=None, allow_long_press=True, allow_drag=True, transport_stats=None,
                   completion_conditions=None, constraints=None, recovery_scope=None) -> str | None:
    """Send the shared task/history with Qwen's normalized coordinate contract.

    Qwen retains its existing single SDK request. The compatible SDK accepts a
    request timeout; the native route has no adapter-enforced timeout. Neither
    route implements the shared HTTP adapters' total deadline or retries.
    """
    _validate_values(configuration)
    encoded = screenshot_base64(image_path, screen_width, screen_height)
    prompt = action_prompt(task_goal, screen_width, screen_height, history,
                           allow_long_press=allow_long_press, allow_drag=allow_drag,
                           coordinate_space="normalized_1000",
                           completion_conditions=completion_conditions, constraints=constraints,
                           recovery_scope=recovery_scope)
    messages = [{"role": "user", "content": [
        {"image": "data:image/png;base64," + encoded,
         "min_pixels": screen_width * screen_height,
         "max_pixels": screen_width * screen_height},
        {"text": prompt},
    ]}]
    stats = transport_stats if transport_stats is not None else {}
    stats.clear()
    stats.update(attempts=1, retries=0, elapsed_seconds=0.0, deadline_exhausted=False,
                 total_deadline_enforced=TOTAL_DEADLINE_ENFORCED,
                 request_timeout_enforced=bool(configuration.base_url) or NATIVE_TIMEOUT_ENFORCED,
                 api_protocol="openai_compatible" if configuration.base_url else "dashscope_native",
                 proxy_mode="environment", errors=[], usage={})
    started = time.monotonic()
    try:
        raw_text = request_text(
            messages, api_key=configuration.api_key, base_url=configuration.base_url,
            model=configuration.model, enable_thinking=ENABLE_THINKING,
            timeout_seconds=configuration.timeout_seconds, max_tokens=configuration.max_output_tokens,
        )
        public_text = raw_text.replace(configuration.api_key, "[REDACTED]")
        print(f"--- Qwen 完整模型回复 ---\n{public_text}\n--------------------------", flush=True)
        return raw_text
    except CloudModelOutputError as error:
        stats["model_output_status"] = error.error_kind
        print(f"[Qwen API] model output not executable: {error.error_kind}", flush=True)
        return None
    except Exception as error:
        stats["errors"].append(safe_error(error))
        raise
    finally:
        stats["elapsed_seconds"] = round(time.monotonic() - started, 6)


def get_action_and_coordinates(image_path, task_goal, screen_width, screen_height,
                               normalized_elements=None, history=None, *, image_coordinate_contract=False,
                               coordinate_space=None, allow_long_press=True, allow_drag=True):
    """Return device pixels from Qwen's explicit normalized wire coordinates.

    The supplied dimensions describe the public image and output display.
    Legacy element metadata is ignored; pixel-coordinate requests are rejected
    so normalized model output can never silently be interpreted as image pixels.
    """
    if image_coordinate_contract or coordinate_space not in (None, "normalized_1000"):
        raise ValueError("Qwen requires normalized_1000 coordinates; image_pixels is not supported")
    from resumebench.agents.cloud import map_image_pixel_action, parse_action

    raw_text = request_action(
        image_path, task_goal, screen_width, screen_height,
        configuration=validate_configuration(), history=history,
        allow_long_press=allow_long_press, allow_drag=allow_drag,
    )
    try:
        size = (screen_width, screen_height)
        return map_image_pixel_action(parse_action(raw_text), (1000, 1000), size)
    except (ValueError, OverflowError):
        return None

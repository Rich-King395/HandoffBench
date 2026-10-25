"""DeepSeek screenshot requests with explicit, lazy local configuration.

Importing this module does not read .env, import an SDK, or contact a service.
Only the public screenshot, task goal and bounded Agent history enter requests.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import math
import os
import ssl
import time
from pathlib import Path
from urllib.parse import urlsplit


from .cloud_common import CloudAPIError, action_prompt, screenshot_base64, numeric_usage

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
DEFAULT_MODEL = "deepseek-flash"
DEFAULT_MAX_OUTPUT_TOKENS = 4096
DEFAULT_BASE_URL = "https://api.deepseek.com"
DEFAULT_TIMEOUT_SECONDS = 120.0
DEFAULT_TOTAL_TIMEOUT_SECONDS = 120.0
MAX_CONNECTION_RETRIES = 2
RETRY_BACKOFF_SECONDS = (1.0, 2.0)
TRANSPORT_POLICY_VERSION = 2
DEFAULT_PROXY_MODE = "direct"
ENABLE_THINKING = False


@dataclass(frozen=True)
class DeepSeekConfiguration:
    api_key: str = field(repr=False)
    model: str = DEFAULT_MODEL
    base_url: str = DEFAULT_BASE_URL
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    total_timeout_seconds: float = DEFAULT_TOTAL_TIMEOUT_SECONDS
    proxy_mode: str = DEFAULT_PROXY_MODE
    max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS


def _openai_class():
    try:
        from openai import AsyncOpenAI
    except ImportError:
        raise ValueError("DeepSeek requires the openai package; install requirements.txt") from None
    return AsyncOpenAI


def validate_configuration() -> DeepSeekConfiguration:
    """Load and validate credentials locally, without making an API request."""
    try:
        from dotenv import load_dotenv
    except ImportError:
        raise ValueError("DeepSeek requires python-dotenv; install requirements.txt") from None
    load_dotenv(ENV_FILE, override=False)
    api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        raise ValueError("DeepSeek API key is not configured. Set DEEPSEEK_API_KEY in .env or the environment.")
    model = os.environ.get("DEEPSEEK_MODEL", DEFAULT_MODEL).strip()
    if not model or any(char.isspace() for char in model):
        raise ValueError("DEEPSEEK_MODEL must be a nonempty model identifier without whitespace")
    if model == "deepseek-v4-pro":
        raise ValueError("DEEPSEEK_MODEL must support images; deepseek-v4-pro is text-only")
    base_url = os.environ.get("DEEPSEEK_BASE_URL", DEFAULT_BASE_URL).strip().rstrip("/")
    try:
        parsed = urlsplit(base_url)
        valid_url = (parsed.scheme in {"http", "https"} and parsed.hostname
                     and parsed.username is None and parsed.password is None
                     and not parsed.query and not parsed.fragment
                     and not any(char.isspace() for char in base_url))
        parsed.port  # Reject malformed port numbers before any request.
    except ValueError:
        valid_url = False
    if not valid_url:
        raise ValueError("DEEPSEEK_BASE_URL must be an HTTP(S) URL without credentials, query or fragment")
    try:
        timeout = float(os.environ.get("DEEPSEEK_TIMEOUT_SECONDS", str(DEFAULT_TIMEOUT_SECONDS)))
    except ValueError:
        timeout = float("nan")
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("DEEPSEEK_TIMEOUT_SECONDS must be a finite positive number")
    try:
        total_timeout = float(os.environ.get("DEEPSEEK_TOTAL_TIMEOUT_SECONDS", str(DEFAULT_TOTAL_TIMEOUT_SECONDS)))
    except ValueError:
        total_timeout = float("nan")
    if not math.isfinite(total_timeout) or total_timeout <= 0:
        raise ValueError("DEEPSEEK_TOTAL_TIMEOUT_SECONDS must be a finite positive number")
    proxy_mode = os.environ.get("DEEPSEEK_PROXY_MODE", DEFAULT_PROXY_MODE).strip().lower()
    if proxy_mode not in {"direct", "environment"}:
        raise ValueError("DEEPSEEK_PROXY_MODE must be direct or environment")
    _openai_class()  # Fail before device setup if the optional SDK is missing.
    return DeepSeekConfiguration(api_key=api_key, model=model, base_url=base_url,
                                 timeout_seconds=timeout, total_timeout_seconds=total_timeout, proxy_mode=proxy_mode)


_prompt = action_prompt


def _exception_chain(error):
    """Bound inspection without retaining request bodies, headers or error text."""
    chain, seen = [], set()
    while error is not None and id(error) not in seen and len(chain) < 8:
        seen.add(id(error))
        chain.append(error)
        error = error.__cause__ if error.__cause__ is not None else error.__context__
    return chain


def _safe_error(error):
    chain = _exception_chain(error)
    result = {"type": type(error).__name__, "cause_types": [type(item).__name__ for item in chain[1:]]}
    status = getattr(error, "status_code", None)
    if type(status) is int and 100 <= status <= 599:
        result["http_status"] = status
    return result


def _retryable_connection(error):
    # The SDK also wraps local errors in APIConnectionError. Inspect the cause;
    # an SDK label alone must not turn malformed configuration into retries.
    import httpx
    from openai import APIConnectionError

    if not isinstance(error, APIConnectionError):
        return False
    chain = _exception_chain(error)
    if any(isinstance(item, (ssl.SSLCertVerificationError, httpx.LocalProtocolError,
                             httpx.UnsupportedProtocol, ValueError, TypeError)) for item in chain):
        return False
    temporary = (httpx.ConnectError, httpx.ReadError, httpx.WriteError,
                 httpx.TimeoutException, httpx.RemoteProtocolError, httpx.ProxyError)
    return any(isinstance(item, temporary) for item in chain[1:]) or len(chain) == 1


class _DeadlineExceeded(Exception):
    pass


def _http_client(configuration):
    """Choose routing for this client only; never edit process-wide proxy env."""
    from openai import DefaultAsyncHttpxClient

    if configuration.proxy_mode not in {"direct", "environment"}:
        raise ValueError("DEEPSEEK_PROXY_MODE must be direct or environment")
    return DefaultAsyncHttpxClient(trust_env=configuration.proxy_mode == "environment")


async def _request_with_retries(configuration, messages, stats, started):
    AsyncOpenAI = _openai_class()
    deadline = started + configuration.total_timeout_seconds
    async with _http_client(configuration) as http:
        async with AsyncOpenAI(api_key=configuration.api_key, base_url=configuration.base_url,
                               timeout=configuration.timeout_seconds, max_retries=0, http_client=http) as client:
            for attempt in range(1, MAX_CONNECTION_RETRIES + 2):
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise _DeadlineExceeded()
                stats["attempts"] = attempt
                stats["retries"] = attempt - 1
                try:
                    # Both the SDK timeout and the outer cancellable deadline apply.
                    # SDK retries remain disabled, so they cannot multiply attempts.
                    return await client.chat.completions.create(
                        model=configuration.model, messages=messages,
                        stream=False, max_tokens=configuration.max_output_tokens,
                        response_format={"type": "json_object"},
                        extra_body={"thinking": {"type": "disabled"}},
                        timeout=min(configuration.timeout_seconds, remaining),
                    )
                except Exception as error:
                    safe = _safe_error(error)
                    stats["errors"].append(safe)
                    if not _retryable_connection(error) or attempt > MAX_CONNECTION_RETRIES:
                        raise
                    delay = RETRY_BACKOFF_SECONDS[attempt - 1]
                    remaining = deadline - time.monotonic()
                    if remaining <= delay:
                        # Do not spend the rest of the budget sleeping if there is
                        # no room even to start the next attempt after backoff.
                        raise _DeadlineExceeded() from None
                    print(f"[DeepSeek API] {safe['type']}; retry {attempt}/{MAX_CONNECTION_RETRIES} "
                          f"in {delay:g}s; remaining {remaining:.1f}s", flush=True)
                    await asyncio.sleep(delay)


async def _bounded_request(configuration, messages, stats, started):
    # A timeout on individual socket operations alone is not a total limit:
    # streamed/slow body chunks could keep resetting it. Cancelling the async
    # request also closes its client; no background request thread survives.
    try:
        return await asyncio.wait_for(
            _request_with_retries(configuration, messages, stats, started),
            timeout=max(0.0, configuration.total_timeout_seconds - (time.monotonic() - started)),
        )
    except asyncio.TimeoutError:
        raise _DeadlineExceeded() from None


def request_action(image_path, task_goal, screen_width, screen_height, *,
                   configuration: DeepSeekConfiguration, history=None, allow_long_press=True,
                   allow_drag=True, transport_stats=None, completion_conditions=None,
                   constraints=None, recovery_scope=None) -> str | None:
    """One decision, at most three transport attempts; never retry a GUI action."""
    for value in (configuration.timeout_seconds, configuration.total_timeout_seconds):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError("DeepSeek timeouts must be finite positive numbers")
    if type(configuration.max_output_tokens) is not int or configuration.max_output_tokens <= 0:
        raise ValueError("DeepSeek max_output_tokens must be a positive integer")
    png_data = screenshot_base64(image_path, screen_width, screen_height)
    messages = [{"role": "user", "content": [
        {"type": "text", "text": action_prompt(task_goal, screen_width, screen_height, history,
                                        allow_long_press=allow_long_press, allow_drag=allow_drag,
                                        completion_conditions=completion_conditions,
                                        constraints=constraints, recovery_scope=recovery_scope)},
        {"type": "image_url", "image_url": {
            "url": "data:image/png;base64," + png_data, "detail": "high"}},
    ]}]
    stats = transport_stats if transport_stats is not None else {}
    stats.clear()
    stats.update(attempts=0, retries=0, elapsed_seconds=0.0, deadline_exhausted=False, errors=[])
    started = time.monotonic()
    try:
        response = asyncio.run(_bounded_request(configuration, messages, stats, started))
    except Exception as error:
        safe = _safe_error(error)
        if isinstance(error, _DeadlineExceeded):
            stats["deadline_exhausted"] = True
            label = "TotalDeadlineExceeded"
        else:
            label = safe["type"]
        status = safe.get("http_status")
        raise CloudAPIError("DeepSeek", label, status_code=status, attempts=stats["attempts"]) from None
    finally:
        stats["elapsed_seconds"] = round(time.monotonic() - started, 6)
    # Valid HTTP responses, malformed completions, JSON and coordinate errors
    # are outside the retry loop. They never cause another model sample.
    try:
        choice = response.choices[0]
        message = choice.message
        content = message.content
    except (AttributeError, IndexError, TypeError):
        raise RuntimeError("DeepSeek response is missing its completion message") from None
    if content is not None and not isinstance(content, str):
        raise RuntimeError("DeepSeek completion content is not text")
    if hasattr(response, "model_dump"):
        stats["usage"] = numeric_usage(response.model_dump())
    finish_reason = getattr(choice, "finish_reason", None)
    refusal = getattr(message, "refusal", None)
    status = None
    if finish_reason == "length":
        status = "OutputTokenLimit"
    elif finish_reason == "content_filter":
        status = "ContentFiltered"
    elif isinstance(refusal, str) and refusal:
        status = "ModelRefusal"
    elif content is None or not content.strip():
        status = "EmptyCompletion"
    if status:
        stats["model_output_status"] = status
        print(f"[DeepSeek API] model output not executable: {status}", flush=True)
        return None
    displayed_content = content.replace(configuration.api_key, "[REDACTED]") if content is not None else "[空回复]"
    print(f"--- DeepSeek 完整模型回复 ---\n{displayed_content}\n--------------------------",
          flush=True)
    return content

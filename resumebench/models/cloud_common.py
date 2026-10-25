"""Shared screenshot validation and OpenAI/Claude HTTP transport.

No credentials, SDKs, network calls, or dotenv loading occur at import time.
Only transient transport failures may repeat an HTTP request, never GUI actions.
"""
from __future__ import annotations

import asyncio
import base64
import json
import math
import os
from pathlib import Path
import ssl
import time
from urllib.parse import urlsplit

from .gui_policy import action_prompt

DEFAULT_TIMEOUT_SECONDS = 120.0
DEFAULT_TOTAL_TIMEOUT_SECONDS = 120.0
DEFAULT_PROXY_MODE = "environment"
MAX_CONNECTION_RETRIES = 2
RETRY_BACKOFF_SECONDS = (1.0, 2.0)
TRANSPORT_POLICY_VERSION = 1


class CloudAPIError(RuntimeError):
    """Safe public failure: never includes a response body or request headers."""

    def __init__(self, provider, error_kind, *, status_code=None, attempts=None):
        self.error_kind = error_kind
        self.status_code = status_code
        message = f"{provider} request failed ({error_kind})"
        if status_code is not None:
            message += f"; HTTP {status_code}"
        if attempts is not None:
            message += f"; attempts={attempts}"
        super().__init__(message)


class CloudModelOutputError(RuntimeError):
    """A valid API completion has no executable model action, not an outage."""

    def __init__(self, error_kind):
        self.error_kind = error_kind
        super().__init__(error_kind)


def validate_environment(configuration_class, prefix, key_name, env_file):
    from dotenv import load_dotenv

    load_dotenv(env_file, override=False)
    api_key = os.environ.get(key_name, "").strip()
    if not api_key:
        raise ValueError(f"{key_name} is not configured; set it in .env or the environment")
    defaults = configuration_class(api_key=api_key)
    values = {"api_key": api_key}
    for name in ("model", "base_url", "proxy_mode"):
        values[name] = os.environ.get(f"{prefix}_{name.upper()}", getattr(defaults, name)).strip()
    values["base_url"] = values["base_url"].rstrip("/")
    values["proxy_mode"] = values["proxy_mode"].lower()
    for name in ("timeout_seconds", "total_timeout_seconds"):
        try:
            values[name] = float(os.environ.get(f"{prefix}_{name.upper()}", str(getattr(defaults, name))))
        except ValueError:
            values[name] = float("nan")
    try:
        values["max_output_tokens"] = int(os.environ.get(f"{prefix}_MAX_OUTPUT_TOKENS", str(defaults.max_output_tokens)))
    except ValueError:
        values["max_output_tokens"] = None
    configuration = configuration_class(**values)
    validate_values(configuration, prefix)
    # Ensure the existing dependency is available before device initialization.
    import httpx  # noqa: F401
    return configuration


def validate_values(configuration, prefix):
    if not isinstance(configuration.api_key, str) or not configuration.api_key.strip():
        raise ValueError(f"{prefix} API key is not configured")
    if any(ord(char) < 33 or ord(char) > 126 for char in configuration.api_key):
        raise ValueError(f"{prefix} API key must contain only printable non-space ASCII characters")
    if not isinstance(configuration.model, str) or not configuration.model or any(
            char.isspace() for char in configuration.model):
        raise ValueError(f"{prefix}_MODEL must be a nonempty identifier without whitespace")
    try:
        base_url = configuration.base_url
        parsed = urlsplit(base_url)
        valid_url = (parsed.scheme in {"http", "https"} and parsed.hostname
                     and parsed.username is None and parsed.password is None
                     and not parsed.query and not parsed.fragment
                     and not any(char.isspace() for char in base_url))
        parsed.port
    except (ValueError, TypeError, AttributeError):
        valid_url = False
    if not valid_url:
        raise ValueError(f"{prefix}_BASE_URL must be an HTTP(S) URL without credentials, query or fragment")
    for name in ("timeout_seconds", "total_timeout_seconds"):
        value = getattr(configuration, name)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError(f"{prefix}_{name.upper()} must be a finite positive number")
    if configuration.proxy_mode not in {"direct", "environment"}:
        raise ValueError(f"{prefix}_PROXY_MODE must be direct or environment")
    if type(configuration.max_output_tokens) is not int or configuration.max_output_tokens <= 0:
        raise ValueError(f"{prefix} max_output_tokens must be a positive integer")


def screenshot_base64(image_path, screen_width, screen_height):
    """Verify the public input image and its stated coordinate dimensions."""
    from PIL import Image

    if any(type(value) is not int or value <= 0 for value in (screen_width, screen_height)):
        raise ValueError("Screenshot dimensions must be positive integers")
    try:
        with Image.open(image_path) as image:
            if image.format != "PNG" or image.size != (screen_width, screen_height):
                raise ValueError("Screenshot must be a PNG matching the declared dimensions")
            image.verify()
        return base64.b64encode(Path(image_path).read_bytes()).decode("ascii")
    except (OSError, SyntaxError):
        raise ValueError("Screenshot could not be read as a valid PNG") from None



def _exception_chain(error):
    chain, seen = [], set()
    while error is not None and id(error) not in seen and len(chain) < 8:
        chain.append(error)
        seen.add(id(error))
        error = error.__cause__ if error.__cause__ is not None else error.__context__
    return chain


def safe_error(error):
    result = {"type": type(error).__name__,
              "cause_types": [type(item).__name__ for item in _exception_chain(error)[1:]]}
    status = getattr(error, "status_code", None)
    if status is None:
        status = getattr(getattr(error, "response", None), "status_code", None)
    if type(status) is int and 100 <= status <= 599:
        result["http_status"] = status
    if isinstance(error, CloudAPIError):
        result["kind"] = error.error_kind
    return result


def _retryable_connection(error):
    import httpx

    chain = _exception_chain(error)
    if any(isinstance(item, (ssl.SSLCertVerificationError, httpx.LocalProtocolError,
                            httpx.UnsupportedProtocol, ValueError, TypeError)) for item in chain):
        return False
    return isinstance(error, (httpx.ConnectError, httpx.ReadError, httpx.WriteError,
                              httpx.TimeoutException, httpx.RemoteProtocolError, httpx.ProxyError))


def _http_client(configuration):
    import httpx
    return httpx.AsyncClient(trust_env=configuration.proxy_mode == "environment", follow_redirects=False)


async def _request_with_retries(provider, configuration, endpoint, headers, payload, stats, started):
    deadline = started + configuration.total_timeout_seconds
    retry_limit = getattr(configuration, "max_connection_retries", MAX_CONNECTION_RETRIES)
    async with _http_client(configuration) as client:
        for attempt in range(1, retry_limit + 2):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise asyncio.TimeoutError()
            stats.update(attempts=attempt, retries=attempt - 1)
            try:
                response = await client.post(configuration.base_url.rstrip("/") + endpoint,
                    headers=headers, json=payload, timeout=min(configuration.timeout_seconds, remaining))
                response.raise_for_status()
                return response
            except Exception as error:
                safe = safe_error(error)
                stats["errors"].append(safe)
                if not _retryable_connection(error) or attempt > retry_limit:
                    raise
                delay = RETRY_BACKOFF_SECONDS[attempt - 1]
                if deadline - time.monotonic() <= delay:
                    raise asyncio.TimeoutError() from None
                print(f"[{provider} API] {safe['type']}; retry {attempt}/{retry_limit} in {delay:g}s",
                      flush=True)
                await asyncio.sleep(delay)


async def _bounded_request(provider, configuration, endpoint, headers, payload, stats, started):
    return await asyncio.wait_for(
        _request_with_retries(provider, configuration, endpoint, headers, payload, stats, started),
        timeout=max(0.0, configuration.total_timeout_seconds - (time.monotonic() - started)))


def numeric_usage(response):
    """Only known nonnegative integer token counts; never arbitrary metadata."""
    usage = response.get("usage")
    if not isinstance(usage, dict):
        return {}
    keys = ("input_tokens", "output_tokens", "total_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
    result = {key: usage[key] for key in keys if type(usage.get(key)) is int and usage[key] >= 0}
    nested = {"input_tokens_details": ("cached_tokens", "cache_write_tokens"),
              "output_tokens_details": ("reasoning_tokens",),
              "cache_creation": ("ephemeral_5m_input_tokens", "ephemeral_1h_input_tokens")}
    for field, allowed in nested.items():
        details = usage.get(field)
        if isinstance(details, dict):
            safe = {key: details[key] for key in allowed if type(details.get(key)) is int and details[key] >= 0}
            if safe:
                result[field] = safe
    return result


def request_text(provider, configuration, endpoint, headers, payload, extract_text, transport_stats=None):
    stats = transport_stats if transport_stats is not None else {}
    stats.clear()
    stats.update(attempts=0, retries=0, elapsed_seconds=0.0, deadline_exhausted=False, errors=[], usage={})
    started = time.monotonic()
    try:
        response = asyncio.run(_bounded_request(provider, configuration, endpoint, headers, payload, stats, started))
        try:
            body = response.json()
        except (ValueError, UnicodeError):
            raise CloudAPIError(provider, "InvalidJSONResponse") from None
        if not isinstance(body, dict):
            raise CloudAPIError(provider, "InvalidResponseShape")
        stats["usage"] = numeric_usage(body)
        content = extract_text(body)
        if not isinstance(content, str):
            raise CloudAPIError(provider, "InvalidResponseShape")
        if not content.strip():
            raise CloudModelOutputError("EmptyCompletion")
        # The prompt contains no key. Redact even an accidental server echo.
        redaction_key = getattr(configuration, "redaction_key", configuration.api_key)
        if redaction_key:
            content = content.replace(redaction_key, "[REDACTED]")
        print(f"--- {provider} 完整模型回复 ---\n{content}\n--------------------------", flush=True)
        return content
    except CloudModelOutputError as error:
        # These valid responses consume one invalid decision; they must not
        # inflate scores by being excluded as API outages. Never execute or
        # repair partial text, or resample within the same decision.
        stats["model_output_status"] = error.error_kind
        print(f"[{provider} API] model output not executable: {error.error_kind}", flush=True)
        return None
    except Exception as error:
        safe = safe_error(error)
        if isinstance(error, asyncio.TimeoutError):
            stats["deadline_exhausted"] = True
            kind = "TotalDeadlineExceeded"
        else:
            kind = error.error_kind if isinstance(error, CloudAPIError) else safe["type"]
        if not stats["errors"] or stats["errors"][-1] != safe:
            stats["errors"].append(safe)
        raise CloudAPIError(provider, kind, status_code=safe.get("http_status"), attempts=stats["attempts"]) from None
    finally:
        stats["elapsed_seconds"] = round(time.monotonic() - started, 6)

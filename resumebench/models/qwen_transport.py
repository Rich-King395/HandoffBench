"""Qwen transports; importing this module reads no credentials and loads no SDK.

An explicit base URL selects OpenAI-compatible chat completions. Without one,
existing DashScope native deployments remain supported.
"""
from __future__ import annotations

import base64
import mimetypes
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

from resumebench.models.cloud_common import CloudAPIError, CloudModelOutputError
from resumebench.models.qwen_model import MODEL_ID, ENABLE_THINKING


class QwenAPIError(CloudAPIError):
    """A provider failure with safe categories and a compatible public message."""

    def __init__(self, message, *, error_kind="ProviderFailure", status_code=None):
        if type(status_code) is not int or not 100 <= status_code <= 599:
            status_code = None
        super().__init__("Qwen", error_kind, status_code=status_code)
        # Preserve the existing sanitized error messages for direct callers.
        self.args = (message,)


def validate_base_url(base_url):
    if not base_url:
        return
    try:
        parsed = urlsplit(base_url)
        valid = (parsed.scheme in {"https", "http"} and parsed.hostname
                 and parsed.username is None and parsed.password is None
                 and not parsed.query and not parsed.fragment
                 and not any(c.isspace() for c in base_url))
        parsed.port
    except ValueError:
        valid = False
    if not valid:
        raise ValueError("QWEN_BASE_URL must be an HTTP(S) URL without credentials, query or fragment")


def _compatible_messages(messages):
    converted = []
    for message in messages:
        content = []
        for part in message["content"]:
            if "text" in part:
                content.append({"type": "text", "text": part["text"]})
            elif "image" in part:
                url = part["image"]
                if url.startswith("file://"):
                    parsed = urlsplit(url)
                    if parsed.netloc not in ("", "localhost"):
                        raise ValueError("Qwen local images must use a local file URI")
                    path = Path(unquote(parsed.path))
                    mime = mimetypes.guess_type(path.name)[0]
                    if not mime or not mime.startswith("image/"):
                        raise ValueError("Unsupported Qwen image file type")
                    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
                    url = f"data:{mime};base64,{encoded}"
                item = {"type": "image_url", "image_url": {"url": url, "detail": "high"}}
                for name in ("min_pixels", "max_pixels"):
                    if name in part:
                        item[name] = part[name]
                content.append(item)
            else:
                raise ValueError("Unsupported Qwen content item")
        converted.append({"role": message["role"], "content": content})
    return converted


def _safe_error(error, api_key):
    text = str(error)
    if api_key:
        text = text.replace(api_key, "[REDACTED]")
    text = re.sub(r"sk-[A-Za-z0-9_-]+", "[REDACTED]", text)
    text = re.sub(r"data:image/[^;]+;base64,[A-Za-z0-9+/=]+", "[IMAGE]", text)
    return text[:2000]


def _api_error(prefix, error, api_key):
    status = getattr(error, "status_code", None)
    if status is None:
        status = getattr(getattr(error, "response", None), "status_code", None)
    kind = error.error_kind if isinstance(error, QwenAPIError) else type(error).__name__
    return QwenAPIError(prefix + _safe_error(error, api_key), error_kind=kind, status_code=status)


def _check_completion_status(choice, message):
    finish_reason = getattr(choice, "finish_reason", None)
    if finish_reason == "length":
        raise CloudModelOutputError("OutputTokenLimit")
    if finish_reason == "content_filter":
        raise CloudModelOutputError("ContentFiltered")
    refusal = getattr(message, "refusal", None)
    if isinstance(refusal, str) and refusal:
        raise CloudModelOutputError("ModelRefusal")
    if refusal is not None and not isinstance(refusal, str):
        raise QwenAPIError("Qwen API returned an invalid refusal block")


def request_text(messages, *, api_key, base_url=None, model=MODEL_ID,
                 enable_thinking=ENABLE_THINKING, timeout_seconds=120,
                 max_tokens=2048):
    """Send public text/images and return content; API failures always raise."""
    validate_base_url(base_url)
    options = {"max_tokens": max_tokens} if max_tokens is not None else {}
    if base_url:
        from openai import OpenAI
        payload = _compatible_messages(messages)
        try:
            client = OpenAI(api_key=api_key, base_url=base_url.rstrip("/"),
                            timeout=timeout_seconds, max_retries=0)
            try:
                request_options = {
                    "model": model,
                    "messages": payload,
                    "extra_body": {"enable_thinking": enable_thinking},
                    **options,
                }
                # The configured OpenAI-compatible Qwen endpoint supports
                # strict JSON-object responses. The native DashScope route
                # below keeps its existing request shape because support is
                # not assumed there.
                request_options["response_format"] = {"type": "json_object"}
                response = client.chat.completions.create(
                    **request_options)
                choice = response.choices[0]
                message = choice.message
                _check_completion_status(choice, message)
                raw_text = message.content
            finally:
                client.close()
        except CloudModelOutputError:
            raise
        except Exception as error:
            raise _api_error("Qwen compatible API failed: ", error, api_key) from None
    else:
        from dashscope import MultiModalConversation
        try:
            response = MultiModalConversation.call(
                model=model, messages=messages, api_key=api_key,
                enable_thinking=enable_thinking, **options)
            if response.status_code != 200:
                raise QwenAPIError(f"HTTP {response.status_code}: {response.message}",
                                   error_kind="HTTPStatusError", status_code=response.status_code)
            choice = response.output.choices[0]
            message = choice.message
            _check_completion_status(choice, message)
            content = message.content
            if content is None or content == []:
                raw_text = None
            elif isinstance(content, list):
                texts = []
                for block in content:
                    if not isinstance(block, dict):
                        raise QwenAPIError("Qwen API returned an invalid content shape")
                    if isinstance(block.get("refusal"), str) and block["refusal"]:
                        raise CloudModelOutputError("ModelRefusal")
                    text = block["text"]
                    if text is None and len(content) == 1:
                        raw_text = None
                        break
                    if not isinstance(text, str):
                        raise QwenAPIError("Qwen API returned an invalid content shape")
                    texts.append(text)
                else:
                    raw_text = "\n".join(texts)
            else:
                raise QwenAPIError("Qwen API returned an invalid content shape")
        except CloudModelOutputError:
            raise
        except Exception as error:
            raise _api_error("Qwen DashScope API failed: ", error, api_key) from None
    if raw_text is None or (isinstance(raw_text, str) and not raw_text.strip()):
        raise CloudModelOutputError("EmptyCompletion")
    if not isinstance(raw_text, str):
        raise QwenAPIError("Qwen API returned an invalid content shape")
    return raw_text

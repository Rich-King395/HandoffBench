"""General local VLMs: native server preprocessing and a Benchmark GUI policy.

These models have no fixed GUI action schema. Chat templates and image tiling
belong to the model server; the public GUI JSON policy belongs to Benchmark.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
import os
from typing import ClassVar

from .cloud_common import (
    CloudAPIError, CloudModelOutputError, request_text, screenshot_base64, validate_values,
)
from .gui_policy import action_prompt


@dataclass(frozen=True)
class LocalVLMConfiguration:
    api_key: str = field(default="EMPTY", repr=False)
    model: str = ""
    base_url: str = ""
    timeout_seconds: float = 120.0
    total_timeout_seconds: float = 120.0
    proxy_mode: str = "direct"
    max_output_tokens: int = 2048
    max_connection_retries: ClassVar[int] = 0

    @property
    def redaction_key(self):
        return "" if self.api_key == "EMPTY" else self.api_key


def load_configuration(configuration_class, prefix, env_file):
    from dotenv import load_dotenv

    load_dotenv(env_file, override=False)
    defaults = configuration_class()
    values = {name: os.environ.get(prefix + "_" + name.upper(), getattr(defaults, name)).strip()
              for name in ("api_key", "model", "base_url", "proxy_mode")}
    values["base_url"] = values["base_url"].rstrip("/")
    values["proxy_mode"] = values["proxy_mode"].lower()
    try:
        for name in ("timeout_seconds", "total_timeout_seconds"):
            values[name] = float(os.environ.get(prefix + "_" + name.upper(), getattr(defaults, name)))
        values["max_output_tokens"] = int(os.environ.get(prefix + "_MAX_OUTPUT_TOKENS", defaults.max_output_tokens))
    except ValueError:
        raise ValueError(f"{prefix} timeouts and output token limit must be numeric") from None
    configuration = configuration_class(**values)
    validate_values(configuration, prefix)
    import httpx  # noqa: F401 -- validate the existing transport before device setup
    return configuration


def _extract_text(body, stats):
    usage = body.get("usage")
    if isinstance(usage, dict):
        for source, target in (("prompt_tokens", "input_tokens"), ("completion_tokens", "output_tokens")):
            if type(usage.get(source)) is int and usage[source] >= 0:
                stats["usage"][target] = usage[source]
    choices = body.get("choices")
    if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
        raise CloudAPIError("LocalVLM", "InvalidResponseShape")
    choice = choices[0]
    if choice.get("finish_reason") == "length":
        raise CloudModelOutputError("OutputTokenLimit")
    if choice.get("finish_reason") == "content_filter":
        raise CloudModelOutputError("ContentFiltered")
    message = choice.get("message")
    if not isinstance(message, dict) or message.get("role") != "assistant":
        raise CloudAPIError("LocalVLM", "InvalidResponseShape")
    if message.get("refusal"):
        raise CloudModelOutputError("ModelRefusal")
    if message.get("tool_calls"):
        raise CloudModelOutputError("UnexpectedToolCalls")
    if choice.get("finish_reason") != "stop":
        raise CloudAPIError("LocalVLM", "IncompleteCompletion")
    content = message.get("content")
    if content is None:
        raise CloudModelOutputError("EmptyCompletion")
    if not isinstance(content, str):
        raise CloudAPIError("LocalVLM", "InvalidResponseShape")
    # reasoning_content is deliberately not merged into the executable answer.
    return content


def request_action(image_path, task_goal, screen_width, screen_height, *, configuration,
                   provider, sampling, history=None, allow_long_press=True, allow_drag=True,
                   transport_stats=None, completion_conditions=None, constraints=None,
                   recovery_scope=None):
    validate_values(configuration, provider.upper())
    encoded = screenshot_base64(image_path, screen_width, screen_height)
    prompt = action_prompt(task_goal, screen_width, screen_height, history,
                           allow_long_press=allow_long_press, allow_drag=allow_drag,
                           completion_conditions=completion_conditions, constraints=constraints,
                           recovery_scope=recovery_scope)
    payload = {"model": configuration.model, "stream": False,
               "max_tokens": configuration.max_output_tokens,
               "messages": [{"role": "user", "content": [
                   {"type": "image_url", "image_url": {"url": "data:image/png;base64," + encoded}},
                   {"type": "text", "text": prompt},
               ]}], **deepcopy(sampling)}
    stats = transport_stats if transport_stats is not None else {}
    return request_text(provider, configuration, "/chat/completions",
                        {"Authorization": "Bearer " + configuration.api_key,
                         "Content-Type": "application/json"},
                        payload, lambda body: _extract_text(body, stats), stats)

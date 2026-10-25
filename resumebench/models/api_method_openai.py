"""OpenAI Responses API adapter; credentials are loaded only on validation."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .cloud_common import (CloudAPIError, CloudModelOutputError, DEFAULT_PROXY_MODE, DEFAULT_TIMEOUT_SECONDS,
    DEFAULT_TOTAL_TIMEOUT_SECONDS, MAX_CONNECTION_RETRIES, TRANSPORT_POLICY_VERSION,
    request_text, screenshot_base64, validate_environment, validate_values)
from .openai_model import action_prompt

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
DEFAULT_MODEL = "gpt-5.6-luna"
DEFAULT_BASE_URL = "https://api.openai.com/v1"


@dataclass(frozen=True)
class OpenAIConfiguration:
    api_key: str = field(repr=False)
    model: str = DEFAULT_MODEL
    base_url: str = DEFAULT_BASE_URL
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    total_timeout_seconds: float = DEFAULT_TOTAL_TIMEOUT_SECONDS
    proxy_mode: str = DEFAULT_PROXY_MODE
    max_output_tokens: int = 4096


def validate_configuration() -> OpenAIConfiguration:
    return validate_environment(OpenAIConfiguration, "OPENAI", "OPENAI_API_KEY", ENV_FILE)


def _extract_text(body):
    status = body.get("status")
    if status not in {"completed", "incomplete"} or body.get("error"):
        raise CloudAPIError("OpenAI", "IncompleteCompletion")
    output = body.get("output")
    if not isinstance(output, list):
        raise CloudAPIError("OpenAI", "MissingCompletion")
    texts = []
    refused = False
    for item in output:
        if not isinstance(item, dict):
            raise CloudAPIError("OpenAI", "InvalidResponseShape")
        if item.get("type") == "reasoning":
            continue
        allowed_status = {"completed", "incomplete"} if status == "incomplete" else {"completed"}
        if item.get("type") != "message" or item.get("role") != "assistant" or item.get("status") not in allowed_status:
            raise CloudAPIError("OpenAI", "UnexpectedCompletionBlock")
        blocks = item.get("content")
        if not isinstance(blocks, list):
            raise CloudAPIError("OpenAI", "InvalidResponseShape")
        for block in blocks:
            if not isinstance(block, dict):
                raise CloudAPIError("OpenAI", "InvalidResponseShape")
            if block.get("type") == "refusal":
                if not isinstance(block.get("refusal"), str):
                    raise CloudAPIError("OpenAI", "InvalidResponseShape")
                refused = True
                continue
            if block.get("type") != "output_text" or not isinstance(block.get("text"), str):
                raise CloudAPIError("OpenAI", "UnexpectedCompletionBlock")
            texts.append(block["text"])
    if status == "incomplete":
        details = body.get("incomplete_details")
        reason = details.get("reason") if isinstance(details, dict) else None
        if reason == "max_output_tokens":
            raise CloudModelOutputError("OutputTokenLimit")
        if reason == "content_filter":
            raise CloudModelOutputError("ContentFiltered")
        raise CloudAPIError("OpenAI", "IncompleteCompletion")
    if refused:
        raise CloudModelOutputError("ModelRefusal")
    return "\n".join(texts)


def request_action(image_path, task_goal, screen_width, screen_height, *, configuration: OpenAIConfiguration,
                   history=None, allow_long_press=True, allow_drag=True, transport_stats=None,
                   completion_conditions=None, constraints=None, recovery_scope=None) -> str | None:
    validate_values(configuration, "OPENAI")
    encoded = screenshot_base64(image_path, screen_width, screen_height)
    prompt = action_prompt(task_goal, screen_width, screen_height, history,
                           allow_long_press=allow_long_press, allow_drag=allow_drag,
                           completion_conditions=completion_conditions, constraints=constraints,
                           recovery_scope=recovery_scope)
    payload = {"model": configuration.model, "store": False, "stream": False,
        "reasoning": {"effort": "none"}, "max_output_tokens": configuration.max_output_tokens,
        "input": [{"role": "user", "content": [
            {"type": "input_image", "image_url": "data:image/png;base64," + encoded, "detail": "high"},
            {"type": "input_text", "text": prompt}]}]}
    return request_text("OpenAI", configuration, "/responses",
        {"Authorization": "Bearer " + configuration.api_key, "Content-Type": "application/json"},
        payload, _extract_text, transport_stats)

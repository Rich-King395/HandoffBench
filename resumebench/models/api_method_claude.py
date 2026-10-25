"""Claude Messages API adapter; no SDK installation or eager configuration."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .cloud_common import (CloudAPIError, CloudModelOutputError, DEFAULT_PROXY_MODE, DEFAULT_TIMEOUT_SECONDS,
    DEFAULT_TOTAL_TIMEOUT_SECONDS, MAX_CONNECTION_RETRIES, TRANSPORT_POLICY_VERSION,
    request_text, screenshot_base64, validate_environment, validate_values)
from .claude_model import action_prompt

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
DEFAULT_MODEL = "claude-haiku-4-5-20251001"
DEFAULT_BASE_URL = "https://api.anthropic.com/v1/messages"


@dataclass(frozen=True)
class ClaudeConfiguration:
    """base_url is the complete Messages endpoint, with no suffix appended."""

    api_key: str = field(repr=False)
    model: str = DEFAULT_MODEL
    base_url: str = DEFAULT_BASE_URL
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    total_timeout_seconds: float = DEFAULT_TOTAL_TIMEOUT_SECONDS
    proxy_mode: str = DEFAULT_PROXY_MODE
    max_output_tokens: int = 4096


def validate_configuration() -> ClaudeConfiguration:
    return validate_environment(ClaudeConfiguration, "CLAUDE", "ANTHROPIC_API_KEY", ENV_FILE)


def _extract_text(body):
    if body.get("type") != "message" or body.get("role") != "assistant":
        raise CloudAPIError("Claude", "InvalidResponseShape")
    blocks = body.get("content")
    if not isinstance(blocks, list):
        raise CloudAPIError("Claude", "MissingCompletion")
    texts = []
    for block in blocks:
        if not isinstance(block, dict) or block.get("type") != "text" or not isinstance(block.get("text"), str):
            raise CloudAPIError("Claude", "UnexpectedCompletionBlock")
        texts.append(block["text"])
    if body.get("stop_reason") == "refusal":
        raise CloudModelOutputError("ModelRefusal")
    if body.get("stop_reason") == "max_tokens":
        raise CloudModelOutputError("OutputTokenLimit")
    if body.get("stop_reason") != "end_turn":
        raise CloudAPIError("Claude", "IncompleteCompletion")
    return "\n".join(texts)


def request_action(image_path, task_goal, screen_width, screen_height, *, configuration: ClaudeConfiguration,
                   history=None, allow_long_press=True, allow_drag=True, transport_stats=None,
                   completion_conditions=None, constraints=None, recovery_scope=None) -> str | None:
    validate_values(configuration, "CLAUDE")
    encoded = screenshot_base64(image_path, screen_width, screen_height)
    prompt = action_prompt(task_goal, screen_width, screen_height, history,
                           allow_long_press=allow_long_press, allow_drag=allow_drag,
                           completion_conditions=completion_conditions, constraints=constraints,
                           recovery_scope=recovery_scope)
    payload = {"model": configuration.model, "stream": False,
        "max_tokens": configuration.max_output_tokens, "thinking": {"type": "disabled"},
        "messages": [{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": encoded}},
            {"type": "text", "text": prompt}]}]}
    return request_text("Claude", configuration, "",
        {"x-api-key": configuration.api_key, "anthropic-version": "2023-06-01", "Content-Type": "application/json"},
        payload, _extract_text, transport_stats)

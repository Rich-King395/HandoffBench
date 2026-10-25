"""OpenAI screenshot GUI policy with the shared strict pixel-action contract."""
from __future__ import annotations

import json
import re

from resumebench.agents.cloud import (
    CloudScreenshotAgent, normalize_json_transport_output, parse_action,
)
from resumebench.models.openai_model import action_prompt


def normalize_model_output(raw_text: str, *, diagnostics=None) -> str:
    """Retain one complete action object after explicit transport cleanup."""
    if not isinstance(raw_text, str):
        raise ValueError("Completion did not contain JSON text")
    text = raw_text.strip()
    match = re.match(r"^<think>.*?</think>\s*", text, flags=re.DOTALL)
    if match is not None:
        text = text[match.end():]
        if diagnostics is not None:
            diagnostics["openai_thinking_block_removed"] = True
    text = normalize_json_transport_output(text, diagnostics=diagnostics)
    value = parse_action(text, diagnostics=diagnostics)
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


class OpenAIAgent(CloudScreenshotAgent):
    name = "openai"
    api_module = "resumebench.models.api_method_openai"
    thinking_strategy = "reasoning_effort_none"
    adapter_version = 4
    output_constraint = "compact_json_prompt_and_normalized_response"
    output_normalization = "openai_single_action_json_v1"
    normalize_model_output = staticmethod(normalize_model_output)
    parse_model_output = staticmethod(parse_action)
    prompt_builder = staticmethod(action_prompt)
    strict_json_output = True

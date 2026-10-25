"""Claude screenshot GUI policy with the shared strict pixel-action contract."""
import json
import re

from resumebench.agents.cloud import CloudScreenshotAgent, normalize_json_transport_output, parse_action
from resumebench.models.claude_model import action_prompt


def normalize_model_output(raw_text: str, *, diagnostics=None) -> str:
    """Keep only one complete action object after explicit thinking removal.

    Claude may surround its action with explanatory text despite the prompt.
    The shared parser accepts that presentation form only when it contains
    exactly one complete JSON object; it never selects the last object or
    repairs truncated output.
    """
    if not isinstance(raw_text, str):
        raise ValueError("Completion did not contain JSON text")
    text = raw_text.strip()
    match = re.match(r"^<think>.*?</think>\s*", text, flags=re.DOTALL)
    if match is not None:
        text = text[match.end():]
        if diagnostics is not None:
            diagnostics["claude_thinking_block_removed"] = True
    value = parse_action(text, diagnostics=diagnostics)
    return normalize_json_transport_output(
        json.dumps(value, ensure_ascii=False, separators=(",", ":")), diagnostics=diagnostics)


parse_claude_action = parse_action


class ClaudeAgent(CloudScreenshotAgent):
    name = "claude"
    api_module = "resumebench.models.api_method_claude"
    thinking_strategy = "thinking_disabled"
    adapter_version = 5
    output_constraint = "compact_json_prompt_and_normalized_response"
    output_normalization = "claude_single_action_json_v2"
    normalize_model_output = staticmethod(normalize_model_output)
    parse_model_output = staticmethod(parse_claude_action)
    prompt_builder = staticmethod(action_prompt)
    strict_json_output = True

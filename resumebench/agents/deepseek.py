"""Shared English task/history with DeepSeek's image-pixel/JSON adapter."""
from __future__ import annotations

import json
import re

from resumebench.agents.cloud import CloudScreenshotAgent, map_image_pixel_action
from resumebench.agents.qwen import model_image_size, IMAGE_FACTOR, IMAGE_PIXEL_BUDGET


_THINK_END = "<｜end▁of▁thinking｜>"


def normalize_model_output(raw_text: str, *, diagnostics=None) -> str:
    """Remove only DeepSeek transport markers, never repair an action.

    Some compatible endpoints serialize the JSON response mode as a top-level
    ``type`` field and may leave a thinking delimiter before the action. The
    wrapper is accepted only when it is exactly ``json_object``; unknown
    fields, control characters and multiple action objects remain invalid.
    """
    if not isinstance(raw_text, str):
        raise ValueError("Completion did not contain JSON text")
    text = raw_text.strip()
    if _THINK_END in text:
        text = text.rsplit(_THINK_END, 1)[1].strip()
        if diagnostics is not None:
            diagnostics["deepseek_thinking_marker_removed"] = True
    # Remove a complete, explicitly delimited thinking block. Do not strip
    # arbitrary prose because the shared parser intentionally rejects ambiguity.
    text = re.sub(r"^<think>.*?</think>\s*", "", text, count=1, flags=re.DOTALL)
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        return text
    if (isinstance(value, dict) and value.get("type") == "json_object"
            and "action" in value):
        value = dict(value)
        value.pop("type", None)
        if diagnostics is not None:
            diagnostics["deepseek_transport_wrapper_removed"] = True
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return text


class DeepSeekAgent(CloudScreenshotAgent):
    name = "deepseek"
    api_module = "resumebench.models.api_method_deepseek"
    thinking_strategy = "thinking_disabled"
    adapter_version = 4
    coordinate_space = "image_pixels"
    image_size = staticmethod(model_image_size)
    image_resize = "factor32_pixel_budget"
    image_factor = IMAGE_FACTOR
    image_pixel_budget = IMAGE_PIXEL_BUDGET
    image_max_edge = None
    message_order = "text_then_image"
    output_constraint = "json_object"
    output_normalization = "deepseek_transport_wrapper_v1"
    normalize_model_output = staticmethod(normalize_model_output)

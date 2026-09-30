"""Public-observation adapter for the existing Qwen deployment.

Importing this module has no credential, model, or device side effects. The
runner owns history and passes only the observations the agent is allowed to
see. Script identifiers, private screenshots and checks are not adapter inputs.
"""
from __future__ import annotations

import math

from resumebench.devices.android import validate_action
from resumebench.agents.cloud import CloudScreenshotAgent


IMAGE_PIXEL_BUDGET = 1_310_720
IMAGE_FACTOR = 32
COORDINATE_DENOMINATOR = 1000


def model_image_size(width: int, height: int) -> tuple[int, int]:
    """Choose explicit model input dimensions without relying on API resizing.

    The adapter explicitly chooses multiples of 32 and a fixed pixel budget;
    these are experiment settings, not a claim about a model alias's defaults.
    The small
    aspect-ratio adjustment from rounding is accounted for independently on
    each coordinate axis when returning an action to the device.
    """
    for value in (width, height):
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValueError("Image dimensions must be positive integers")
    if max(width, height) / min(width, height) > 200:
        raise ValueError("Image aspect ratio exceeds the Qwen limit of 200")
    resized_width = max(IMAGE_FACTOR, round(width / IMAGE_FACTOR) * IMAGE_FACTOR)
    resized_height = max(IMAGE_FACTOR, round(height / IMAGE_FACTOR) * IMAGE_FACTOR)
    if resized_width * resized_height > IMAGE_PIXEL_BUDGET:
        scale = math.sqrt(width * height / IMAGE_PIXEL_BUDGET)
        resized_width = max(IMAGE_FACTOR, math.floor(width / scale / IMAGE_FACTOR) * IMAGE_FACTOR)
        resized_height = max(IMAGE_FACTOR, math.floor(height / scale / IMAGE_FACTOR) * IMAGE_FACTOR)
    if resized_width * resized_height > IMAGE_PIXEL_BUDGET:
        raise ValueError("Cannot fit image dimensions within the Qwen pixel budget")
    return resized_width, resized_height


def map_model_action(result, model_size, original_size) -> dict:
    """Retain the v3 pixel mapping for callers using the previous protocol.

    Integer division selects the device pixel containing the transformed
    position. It preserves the half-open image bounds even when a small image
    was upscaled. No out-of-bounds prediction is clamped or otherwise repaired.
    Validation's default timing fields are deliberately not copied: the runner
    must retain its own action settling defaults.
    """
    if isinstance(result, dict):
        result = dict(result)
        if (isinstance(result.get("action"), str)
                and result["action"].strip().lower() in {"back", "home", "wait", "done"}
                and "coords" in result):
            result["coords"] = []
    validate_action(result, *model_size, allow_done=True)
    if "coords" in result:
        result["coords"] = [
            coordinate * original_size[index % 2] // model_size[index % 2]
            for index, coordinate in enumerate(result["coords"])
        ]
    validate_action(result, *original_size, allow_done=True)
    return result


def map_normalized_action(result, original_size) -> dict:
    """Validate v4's [0,999] coordinates and map directly to device pixels.

    Both axes always use denominator 1000. There is no coordinate-space
    inference, clipping, intermediate image-pixel rounding or UI correction.
    Work on a copy so raw model evidence remains unchanged, including for
    nonspatial actions whose coordinates are deliberately not executed.
    """
    if isinstance(result, dict):
        result = dict(result)
        if (isinstance(result.get("action"), str)
                and result["action"].strip().lower() in {"back", "home", "wait", "done"}
                and "coords" in result):
            result["coords"] = []
        if "coords" in result and not isinstance(result["coords"], list):
            raise ValueError("Normalized coordinates must be a JSON list")
    validate_action(result, COORDINATE_DENOMINATOR, COORDINATE_DENOMINATOR, allow_done=True)
    if "coords" in result:
        result["coords"] = [
            coordinate * original_size[index % 2] // COORDINATE_DENOMINATOR
            for index, coordinate in enumerate(result["coords"])
        ]
    validate_action(result, *original_size, allow_done=True)
    return result


def _audit_json(value):
    """Keep invalid non-finite predictions inspectable in standards-valid JSON."""
    if isinstance(value, float) and not math.isfinite(value):
        return {"non_finite_number": repr(value)}
    if isinstance(value, dict):
        return {key: _audit_json(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_audit_json(item) for item in value]
    return value


class QwenAgent(CloudScreenshotAgent):
    """Shared English task/history with Qwen's normalized coordinate adapter."""
    name = "qwen"
    api_module = "resumebench.models.api_method_qwen"
    thinking_strategy = "enable_thinking_false"
    adapter_version = 6
    coordinate_space = "normalized_1000"
    image_size = staticmethod(model_image_size)
    image_resize = "factor32_pixel_budget"
    image_factor = IMAGE_FACTOR
    image_pixel_budget = IMAGE_PIXEL_BUDGET
    image_max_edge = None

    @property
    def descriptor(self):
        descriptor = super().descriptor
        compatible = bool(descriptor["base_url"])
        descriptor["api_protocol"] = "openai_compatible" if compatible else "dashscope_native"
        descriptor["request_timeout_enforced"] = compatible
        return descriptor

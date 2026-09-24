"""DeepSeek Agent with explicit model-image pixels and public screenshots."""
from __future__ import annotations

import json
from pathlib import Path

from resumebench.models.api_method_deepseek import (
    DEFAULT_BASE_URL, DEFAULT_MODEL, DEFAULT_TIMEOUT_SECONDS, ENABLE_THINKING,
)
from resumebench.agents.qwen import (
    IMAGE_FACTOR, IMAGE_PIXEL_BUDGET, _audit_json, model_image_size,
)
from resumebench.devices.android import validate_action


def map_image_pixel_action(result, model_size, original_size) -> dict:
    """Validate DeepSeek v2 image pixels, then floor each axis onto the device.

    Coordinates are never inferred from their values: [500,500] means image
    pixels whenever valid for this image, even if it resembles normalized
    output. Do not clip predictions, clear invalid nonspatial coordinates, or
    repair actions using private UI evidence. Keep the source object intact.
    """
    if not isinstance(result, dict):
        raise ValueError("Action must be a JSON object")
    if "coords" in result and not isinstance(result["coords"], list):
        raise ValueError("Image pixel coordinates must be a JSON list")
    # Validate dimensions as well as the action before doing any arithmetic.
    validate_action({"action": "done"}, *original_size, allow_done=True)
    validate_action(result, *model_size, allow_done=True)
    mapped = dict(result)
    if "coords" in mapped:
        mapped["coords"] = [
            value * original_size[index % 2] // model_size[index % 2]
            for index, value in enumerate(mapped["coords"])
        ]
    validate_action(mapped, *original_size, allow_done=True)
    # Do not copy validate_action's timing defaults; the runner owns settling.
    return mapped


class DeepSeekAgent:
    def __init__(self):
        self._configuration = None

    @property
    def descriptor(self):
        configuration = self._configuration
        return {
            "name": "deepseek", "adapter_version": 2, "action_protocol_version": 3,
            "long_press_enabled": True,
            "drag_enabled": True, "drag_backend": "appium_w3c_touch",
            "model": configuration.model if configuration else DEFAULT_MODEL,
            "base_url": configuration.base_url if configuration else DEFAULT_BASE_URL,
            "timeout_seconds": configuration.timeout_seconds if configuration else DEFAULT_TIMEOUT_SECONDS,
            "configuration_validated": configuration is not None,
            "enable_thinking": ENABLE_THINKING, "max_retries": 0,
            "observation": "screenshot", "history_limit": 5,
            "image_pixel_budget": IMAGE_PIXEL_BUDGET, "image_factor": IMAGE_FACTOR,
            "coordinate_space": "image_pixels",
            "coordinate_bounds": "0 <= x < model_width; 0 <= y < model_height",
            "coordinate_mapping": "floor_per_axis", "image_overlay": "none",
        }

    def validate_configuration(self):
        if self._configuration is None:
            from resumebench.models.api_method_deepseek import validate_configuration
            self._configuration = validate_configuration()

    def validate(self):
        self.validate_configuration()

    def decide(self, observation: dict, goal: str, history: list) -> dict | None:
        from resumebench.models.api_method_deepseek import request_action
        from PIL import Image

        self.validate_configuration()
        # The dictionary may contain private evidence in future runners;
        # explicitly select only the same public image inputs as QwenAgent.
        screenshot = Path(observation["screenshot"])
        original_size = (observation["width"], observation["height"])
        model_size = model_image_size(*original_size)
        model_image = screenshot.with_name(screenshot.stem + "_model.png")
        with Image.open(screenshot) as image:
            if image.size != original_size:
                raise ValueError("Public screenshot dimensions differ from the observation")
            image.convert("RGB").resize(model_size, Image.Resampling.LANCZOS).save(model_image, "PNG")
        raw_text = request_action(str(model_image), goal, *model_size,
                                  configuration=self._configuration, history=history, allow_long_press=True, allow_drag=True)
        raw_response = None
        try:
            if not isinstance(raw_text, str):
                raise ValueError("Completion did not contain JSON text")
            # json.loads deliberately rejects prose/code fences. Invalid output
            # consumes one decision; it is neither repaired nor retried.
            raw_response = json.loads(raw_text)
            result = map_image_pixel_action(raw_response, model_size, original_size)
            validation = {"valid": True, "reason": None}
        except ValueError as error:
            result = None
            validation = {"valid": False, "reason": str(error)}
        audit = {
            "adapter": self.descriptor,
            "original_size": list(original_size), "model_size": list(model_size),
            "coordinate_bounds": {"x": [0, model_size[0] - 1], "y": [0, model_size[1] - 1]},
            "axis_scale": {
                axis: {"numerator": original_size[index], "denominator": model_size[index],
                       "factor": original_size[index] / model_size[index]}
                for index, axis in enumerate(("x", "y"))
            },
            "model_input_file": str(model_image), "raw_text": raw_text,
            "raw_response": raw_response, "mapped_decision": result, "validation": validation,
        }
        (screenshot.parent / "deepseek_coordinates.json").write_text(
            json.dumps(_audit_json(audit), ensure_ascii=False, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )
        return result

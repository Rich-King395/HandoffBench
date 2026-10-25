"""Common GUI policy for general local VLMs, without a model-specific GUI schema."""
from copy import deepcopy

from .cloud import CloudScreenshotAgent, normalize_model_output


def native_image_size(width, height):
    if any(type(value) is not int or value <= 0 for value in (width, height)):
        raise ValueError("Image dimensions must be positive integers")
    return width, height


class LocalVLMAgent(CloudScreenshotAgent):
    adapter_version = 1
    thinking_strategy = "non_thinking"
    image_size = staticmethod(native_image_size)
    image_resize = "none_server_native_processor"
    image_max_edge = None
    image_pixel_budget = None

    @property
    def descriptor(self):
        result = super().descriptor
        result.update({
            "model_category": "general_local_vlm",
            "inference_location": "external_model_server",
            "chat_template_owner": "model_server_native",
            "vision_processor_owner": "model_server_native",
            "gui_action_schema_owner": "benchmark_generic_gui",
            "generation_parameters": deepcopy(self._api.SAMPLING),
        })
        return result

"""Shared English task/history with DeepSeek's image-pixel/JSON adapter."""
from resumebench.agents.cloud import CloudScreenshotAgent, map_image_pixel_action
from resumebench.agents.qwen import model_image_size, IMAGE_FACTOR, IMAGE_PIXEL_BUDGET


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

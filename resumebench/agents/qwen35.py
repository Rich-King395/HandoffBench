"""General Qwen3.5 VLM with the Benchmark GUI decision policy."""
from .local_vlm import LocalVLMAgent, native_image_size, normalize_model_output


class Qwen35Agent(LocalVLMAgent):
    name = "qwen35"
    api_module = "resumebench.models.api_method_qwen35"

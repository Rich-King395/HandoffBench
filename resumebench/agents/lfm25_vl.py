"""General LFM2.5-VL with the Benchmark GUI decision policy."""
from .local_vlm import LocalVLMAgent, native_image_size, normalize_model_output


class LFM25VLAgent(LocalVLMAgent):
    name = "lfm25_vl"
    api_module = "resumebench.models.api_method_lfm25_vl"

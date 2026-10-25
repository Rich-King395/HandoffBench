"""LFM2.5-VL-3B via its native OpenAI-compatible model server."""
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from .local_vlm import LocalVLMConfiguration, load_configuration, request_action as _request_action

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
DEFAULT_MODEL = "LiquidAI/LFM2.5-VL-3B"
DEFAULT_BASE_URL = "http://127.0.0.1:8008/v1"
DEFAULT_TIMEOUT_SECONDS = 120.0
DEFAULT_TOTAL_TIMEOUT_SECONDS = 120.0
DEFAULT_PROXY_MODE = "direct"
MAX_CONNECTION_RETRIES = 0
TRANSPORT_POLICY_VERSION = 1
# Official generation_config.json, distinct from the 1.6B checkpoint settings.
SAMPLING = {"temperature": 0.2, "top_k": 50, "repetition_penalty": 1.0}


@dataclass(frozen=True)
class LFM25VLConfiguration(LocalVLMConfiguration):
    model: str = DEFAULT_MODEL
    base_url: str = DEFAULT_BASE_URL


def validate_configuration():
    return load_configuration(LFM25VLConfiguration, "LFM25_VL", ENV_FILE)


request_action = partial(_request_action, provider="lfm25_vl", sampling=SAMPLING)

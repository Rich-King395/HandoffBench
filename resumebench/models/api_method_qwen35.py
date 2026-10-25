"""Qwen3.5-2B via its native OpenAI-compatible model server."""
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from .local_vlm import LocalVLMConfiguration, load_configuration, request_action as _request_action

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
DEFAULT_MODEL = "Qwen/Qwen3.5-2B"
DEFAULT_BASE_URL = "http://127.0.0.1:8007/v1"
DEFAULT_TIMEOUT_SECONDS = 120.0
DEFAULT_TOTAL_TIMEOUT_SECONDS = 120.0
DEFAULT_PROXY_MODE = "direct"
MAX_CONNECTION_RETRIES = 0
TRANSPORT_POLICY_VERSION = 1
SAMPLING = {"temperature": 0.7, "top_p": 0.8, "top_k": 20, "min_p": 0.0,
            "presence_penalty": 1.5, "repetition_penalty": 1.0,
            "chat_template_kwargs": {"enable_thinking": False}}


@dataclass(frozen=True)
class Qwen35Configuration(LocalVLMConfiguration):
    model: str = DEFAULT_MODEL
    base_url: str = DEFAULT_BASE_URL


def validate_configuration():
    return load_configuration(Qwen35Configuration, "QWEN35", ENV_FILE)


request_action = partial(_request_action, provider="qwen35", sampling=SAMPLING)

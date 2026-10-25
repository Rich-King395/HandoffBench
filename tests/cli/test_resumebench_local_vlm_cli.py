"""Reuse the existing two-mode dispatch and frozen-source checks for local VLMs."""
from unittest.mock import patch

from tests.cli import test_resumebench_cloud_cli as shared_cases


class LocalVLMCliTests(shared_cases.CloudCliTests):
    def setUp(self):
        providers = (("qwen35", "Qwen35Agent", "Qwen/Qwen3.5-2B"),
                     ("lfm25_vl", "LFM25VLAgent", "LiquidAI/LFM2.5-VL-3B"))
        patcher = patch.object(shared_cases, "PROVIDERS", providers)
        patcher.start()
        self.addCleanup(patcher.stop)

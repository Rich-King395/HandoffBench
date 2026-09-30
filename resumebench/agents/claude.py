"""Claude screenshot GUI policy with the shared strict pixel-action contract."""
from resumebench.agents.cloud import CloudScreenshotAgent


class ClaudeAgent(CloudScreenshotAgent):
    name = "claude"
    api_module = "resumebench.models.api_method_claude"
    thinking_strategy = "thinking_disabled"

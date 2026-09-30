"""OpenAI screenshot GUI policy with the shared strict pixel-action contract."""
from resumebench.agents.cloud import CloudScreenshotAgent


class OpenAIAgent(CloudScreenshotAgent):
    name = "openai"
    api_module = "resumebench.models.api_method_openai"
    thinking_strategy = "reasoning_effort_none"

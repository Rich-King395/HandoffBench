"""Public model settings shared by the deployment and benchmark metadata.

Importing these settings never reads credentials or contacts a service.
Official native-vision model ID: https://help.aliyun.com/zh/model-studio/vision-model
"""

MODEL_ID = "qwen3.8-flash"
ENABLE_THINKING = False

# Qwen GUI calls use the shared task/action policy with a provider-specific
# final instruction that keeps optional rationale isolated from
# the executable action fields.
QWEN_OUTPUT_CONSTRAINT = (
    "\n\nFinal output constraint: return exactly one compact JSON object and nothing else. "
    "Do not output explanations, plans, coordinate calculations, Markdown, or code fences "
    "outside the JSON object. The optional thought field, when present, must be a string; "
    "it is metadata only and is not an action."
)


def action_prompt(*args, **kwargs):
    """Build Qwen's prompt without changing the shared policy template."""
    from .gui_policy import action_prompt as shared_action_prompt

    return shared_action_prompt(*args, **kwargs) + QWEN_OUTPUT_CONSTRAINT

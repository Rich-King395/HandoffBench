"""Claude-specific GUI output policy."""

from .gui_policy import action_prompt as shared_action_prompt


CLAUDE_OUTPUT_CONSTRAINT = (
    "\n\nFinal output constraint: return exactly one complete JSON object and nothing else. "
    "Do not output analysis, plans, explanations, coordinate calculations, Markdown, or "
    "code fences outside the JSON object. The optional thought field, when present, must "
    "be a string and is metadata only; it is not an action."
)


def action_prompt(*args, **kwargs):
    return shared_action_prompt(*args, **kwargs) + CLAUDE_OUTPUT_CONSTRAINT

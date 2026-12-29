"""Why this file exists: it stops a placeholder text from showing in chat replies.

When the model calls a tool without saying anything, Agno sends that turn back
with content "". Our LiteLLM gateway replaces "" with "[System: Empty message
content sanitised to satisfy protocol]", and the model sometimes repeats it to
the visitor. Sending null instead avoids this.

This can be removed if the gateway or Agno stops causing it.
"""

from typing import Any

from agno.models.litellm import LiteLLMOpenAI
from agno.models.message import Message


class GatewayModel(LiteLLMOpenAI):
    def _format_message(
        self, message: Message, compress_tool_results: bool = False
    ) -> dict[str, Any]:
        """One message, as it is sent to the gateway."""
        formatted = super()._format_message(message, compress_tool_results)
        if formatted.get("tool_calls") and formatted.get("content") == "":
            formatted["content"] = None
        return formatted

from agno.agent import Agent
from agno.models.litellm import LiteLLMOpenAI

from app.config import settings


def create_model() -> LiteLLMOpenAI:
    """Create the baseline LiteLLMOpenAI model preserving PRD Section 4 settings."""
    return LiteLLMOpenAI(
        id="anthropic/claude-haiku-4-5-20251001",
        base_url="https://llm.keyvalue.systems",
        api_key=settings.litellm_api_key,
    )


simple_agent = Agent(
    name="Travel Assistant",
    model=create_model(),
    add_datetime_to_context=True,
    markdown=True,
)

# running this file directly will print a sample response from the agent
# if __name__ == "__main__":
#     simple_agent.print_response(
#         "Hi how are you",
#         stream=True,
#     )

from agno.agent import Agent
from agno.db.postgres import PostgresDb
from agno.models.litellm import LiteLLMOpenAI

from app.config import settings

## db setup
db_url = settings.database_url
db = PostgresDb(db_url=db_url)


def create_model() -> LiteLLMOpenAI:
    """Create the baseline LiteLLMOpenAI model preserving PRD Section 4 settings."""
    return LiteLLMOpenAI(
        id="anthropic/claude-haiku-4-5-20251001",
        base_url="https://llm.keyvalue.systems",
        api_key=settings.litellm_api_key,
    )


agent_with_db = Agent(
    name="Travel Assistant",
    model=create_model(),
    db=db,
    add_datetime_to_context=True,
    add_history_to_context=True,
    markdown=True,
    num_history_runs=5,
)

# running this file directly will print a sample response from the agent
# if __name__ == "__main__":
#     simple_agent.print_response(
#         "Hi how are you",
#         stream=True,
#     )

##run agent in a loop
if __name__ == "__main__":
    agent_with_db.cli_app(session_id="travel_agent_session", stream=True)

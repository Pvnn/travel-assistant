from datetime import date, timedelta
from pathlib import Path

from agno.agent import Agent
from agno.db.postgres import PostgresDb
from agno.models.litellm import LiteLLMOpenAI

from app.config import settings
from app.schemas.trip import TripState
from app.tools.search_properties import search_properties
from app.tools.update_trip_request import (
    save_inferred_fact,
    save_stated_fact,
    update_trip_request,
)

PROMPT = Path(__file__).parent / "prompts" / "travel_agent.md"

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


def build_instructions() -> str:
    """The prompt plus a calendar, rebuilt each run. Models get weekdays wrong."""
    days = (date.today() + timedelta(days=n) for n in range(15))
    calendar = "\n".join(f"- {day:%A %Y-%m-%d}" for day in days)
    return f"{PROMPT.read_text()}\n## Calendar, starting today\n\n{calendar}\n"


agent_with_db = Agent(
    name="Travel Assistant",
    model=create_model(),
    db=db,
    add_datetime_to_context=True,
    datetime_format="%A, %d %B %Y, %H:%M",  # the weekday, for "this weekend"
    add_history_to_context=True,
    markdown=True,
    num_history_runs=5,
    instructions=build_instructions,
    session_state=TripState().model_dump(mode="json"),
    add_session_state_to_context=True,
    tools=[
        update_trip_request,
        save_stated_fact,
        save_inferred_fact,
        search_properties,
    ],
)

# running this file directly will print a sample response from the agent
# if __name__ == "__main__":
#     simple_agent.print_response(
#         "Hi how are you",
#         stream=True,
#     )

# ##run agent in a loop
# if __name__ == "__main__":
#     agent_with_db.cli_app(session_id="test-2", stream=True)

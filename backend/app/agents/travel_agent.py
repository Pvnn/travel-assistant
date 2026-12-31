from collections.abc import Callable
from datetime import date, timedelta
import logging
from pathlib import Path

from agno.db.postgres import PostgresDb
from sqlalchemy.exc import SQLAlchemyError

from app.agents.gateway_model import GatewayModel
from app.config import settings
from app.schemas.trip import TripState
from app.tools.query_data import get_schema, run_query
from app.tools.search_place_info import search_place_info
from app.tools.search_properties import search_properties
from app.tools.search_text import search_text
from app.tools.update_trip_request import (
    save_inferred_fact,
    save_stated_fact,
    update_trip_request,
)
from app.tracing import TracedAgent

logger = logging.getLogger(__name__)

PROMPT = Path(__file__).parent / "prompts" / "travel_agent.md"

## db setup
db_url = settings.database_url
db = PostgresDb(db_url=db_url)


def create_model() -> GatewayModel:
    """The chat model, reached through our LiteLLM gateway."""
    return GatewayModel(
        id=settings.llm_model,
        base_url=settings.litellm_base_url,
        api_key=settings.litellm_api_key,
        timeout=settings.llm_timeout,
    )


def build_instructions() -> str:
    """The prompt plus a calendar, rebuilt each run. Models get weekdays wrong."""
    days = (date.today() + timedelta(days=n) for n in range(15))
    calendar = "\n".join(f"- {day:%A %Y-%m-%d}" for day in days)
    return f"{PROMPT.read_text()}\n## Calendar, starting today\n\n{calendar}\n"


def hide_database_errors(func: Callable, args: dict) -> str:
    """Runs around every tool. A failed query must not show the model our SQL."""
    try:
        return func(**args)
    except SQLAlchemyError:
        logger.exception("A tool could not use the database")
        return "This did not work. Tell the visitor to try again in a moment."


travel_agent = TracedAgent(
    name="Travel Assistant",
    model=create_model(),
    db=db,
    add_datetime_to_context=True,
    datetime_format="%A, %d %B %Y, %H:%M",  # the weekday, for "this weekend"
    add_history_to_context=True,
    markdown=True,
    num_history_runs=settings.history_runs,
    instructions=build_instructions,
    session_state=TripState().model_dump(mode="json"),
    add_session_state_to_context=True,
    tools=[
        update_trip_request,
        save_stated_fact,
        save_inferred_fact,
        search_properties,
        search_text,
        search_place_info,
        get_schema,
        run_query,
    ],
    tool_hooks=[hide_database_errors],
)

# running this file directly will print a sample response from the agent
# if __name__ == "__main__":
#     simple_agent.print_response(
#         "Hi how are you",
#         stream=True,
#     )

# ##run agent in a loop
# if __name__ == "__main__":
#     travel_agent.cli_app(session_id="test-2", stream=True)

from agno.os import AgentOS, QueueConfig
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.agents.travel_agent import db, travel_agent
from app.config import settings
from app.hide_errors import hide_errors
from app.public_api import PublicApiOnly
from app.tracing import start_tracing

app = FastAPI(title="Travel Assistant")

origins = [origin.strip() for origin in settings.cors_origins.split(",")]

app.middleware("http")(hide_errors)

# Added before CORS, so blocked requests still get CORS headers.
app.add_middleware(PublicApiOnly)

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

agent_os = AgentOS(
    agents=[travel_agent],
    base_app=app,
    on_route_conflict="error",
    # Saves each background run in Postgres before it starts. This is what makes
    # AgentOS honour the Idempotency-Key header. A failed run is not tried again.
    queue=QueueConfig(durable=True, db=db),
)

app = agent_os.get_app()

start_tracing()

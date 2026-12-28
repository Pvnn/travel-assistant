# Travel Assistant

A chatbot that helps people find a place to stay in Himachal Pradesh, India. A visitor describes a trip in their own words, such as "2 people, Manali, 10 to 12 January, with parking". The agent asks for anything missing, searches for hotels, explains the results, and answers questions about hotels, policies and places.

Hotel details come from the public website of [HPTDC](https://hptdc.hp.gov.in), the state tourism corporation. **Prices and availability are made up for the demo.** Place coordinates are © OpenStreetMap contributors.

## Stack

- **Backend:** Python 3.12, FastAPI, [Agno](https://docs.agno.com) (agent and API), SQLAlchemy, Alembic
- **Database:** PostgreSQL 17 with pgvector
- **Models:** reached through a LiteLLM gateway
- **Frontend:** React and Vite

## Setup

You need [Docker](https://docs.docker.com/get-docker/), [uv](https://docs.astral.sh/uv/), [Node.js](https://nodejs.org) 20.19 or newer and a LiteLLM key.

**1. Create `.env`** in the project root by copying `.env.example`. Choose a `POSTGRES_PASSWORD`, and fill in `LITELLM_API_KEY` and `LITELLM_BASE_URL`.

**2. Start the database** from the project root:

```shell
docker compose up -d --wait
```

**3. Create the tables and load the data:**

```shell
cd backend
uv sync
uv run alembic upgrade head
uv run python -m ingestion.load_domain
uv run python -m ingestion.synthetic_availability
uv run python -m ingestion.load_knowledge
```

All of these are safe to run again. The last one calls the embedding model, which costs a little.

**4. Start the API** from `backend/`:

```shell
uv run uvicorn app.main:app --reload
```

Open <http://localhost:8000/health> to check that it is running.

**5. Start the chat page** in a second terminal:

```shell
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>.

The page calls the API at `http://127.0.0.1:8000`. To use another address, copy `frontend/.env.example` to `frontend/.env.local` and set `VITE_API_URL`. It is read when the page is built or the dev server starts. Add the page's own address to `CORS_ORIGINS` as well.

## Using the API

| Need | Endpoint |
|---|---|
| Send a message | `POST /agents/travel-assistant/runs` with form fields `message`, `session_id` and `stream` |
| Chat history | `GET /sessions/{session_id}/runs?type=agent` |
| Saved trip | `GET /sessions/{session_id}?type=agent` |

There is no sign-in, so the `session_id` is what keeps a chat private. Create it with `crypto.randomUUID()`. All other AgentOS endpoints are blocked in `backend/app/public_api.py`.

## Tests

From `backend/`, with the database running and loaded:

```shell
uv run pytest
uv run ruff check .
```

The tests do not call the model. After changing the prompt or a tool, try a few real chats as well.

To run the code checks on every commit, run `uv run pre-commit install` once.

## How it works

1. The agent saves what the visitor says as a trip: destination, dates, guests, needs and budget.
2. Once destination, dates and guests are known, it searches with SQL. The model never writes SQL.
3. A party too big for one room, or made of several groups, gets the cheapest set of rooms in one hotel that are all free together. Groups never share a room.
4. If nothing matches, the search drops one needed amenity, then looks within 50 km. A place we do not know is looked up on OpenStreetMap first. Dates and guests are never relaxed. If nothing fits the budget, it shows hotels up to 20% over it, marked as over budget.
5. Each result says how it falls short, such as `not confirmed: heater`. Code writes this, not the model.
6. Questions about hotels, policies and places are answered from the scraped text.

```
backend/
  app/
    agents/       the agent and its prompt
    tools/        what the agent can call
    services/     search, relaxation and trip rules, with no Agno code
    schemas/      the shapes of trips, searches and results
    db/           tables and connection
    public_api.py which endpoints visitors can reach
  ingestion/      scripts that extract and load the data
  data/           seed data and extracted hotels
  tests/
frontend/         the chat page
utilities/hptdc/  the scraper and its output
docs/             the original database design
```

## Settings

These are optional in `.env`. The defaults are in `backend/app/config.py`.

| Setting | Default | Meaning |
|---|---|---|
| `POSTGRES_PORT` | 5432 | Port for the database on your computer |
| `CORS_ORIGINS` | `http://localhost:5173` | Sites allowed to call the API, comma-separated |
| `LLM_MODEL` | Claude Haiku 4.5 | The chat model |
| `NEARBY_KM` | 50 | How far to look when a destination has no match |
| `NEAR_MISS_PERCENT` | 20 | How far over budget a hotel can be and still be shown when nothing fits |
| `MAX_NEAR_MISSES` | 3 | The most over-budget hotels shown |
| `GEOCODER_USER_AGENT` | `hotel-search-demo/1.0` | How we identify ourselves to OpenStreetMap |
| `MAX_PLACES` | 5 | The most hotels one search shows |
| `TEXT_RESULTS` | 3 | How many pieces of text a question gets back |
| `HISTORY_RUNS` | 5 | How many past turns the agent is shown |

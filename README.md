# Travel Assistant

A chatbot that helps people find a place to stay in Himachal Pradesh, India. A visitor describes a trip in their own words, such as "2 people, Manali, 10 to 12 January, with parking". The agent asks for anything missing, searches for hotels, explains the results, and answers questions about hotels, policies and places.

Hotel details come from the public website of [HPTDC](https://hptdc.hp.gov.in), the state tourism corporation. **Prices and availability are made up for the demo.** Place coordinates are © OpenStreetMap contributors.

## Stack

- **Backend:** Python 3.12, FastAPI, [Agno](https://docs.agno.com) (agent and API), SQLAlchemy, Alembic
- **Database:** PostgreSQL 17 with pgvector
- **Models:** reached through a LiteLLM gateway
- **Frontend:** React and Vite

## Setup

You need [Docker](https://docs.docker.com/get-docker/), [uv](https://docs.astral.sh/uv/) and a LiteLLM key. To run the chat page without Docker, you also need [Node.js](https://nodejs.org) 22.12 or newer.

**1. Create `.env`** in the project root by copying `.env.example`. Choose a `POSTGRES_PASSWORD` and a `READONLY_PASSWORD`, and fill in `LITELLM_API_KEY` and `LITELLM_BASE_URL`.

**2. Start the database** from the project root:

```shell
docker compose up -d --wait db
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

`alembic upgrade head` also creates a database user that can only read the hotel tables, using `READONLY_PASSWORD`. If you change that password later, run `uv run alembic downgrade b9f717acd7a2` and upgrade again.

All of these are safe to run again. The last one calls the embedding model, which costs a little.

**4. Start the app** in one of the two ways below, then open <http://localhost:5173>. Use `localhost`, not `127.0.0.1`, or the API will refuse the page.

### With Docker

From the project root:

```shell
docker compose up -d --build
docker compose ps
```

The API takes about 20 seconds to start. It is ready when `backend` shows as healthy.

- Run the first command again after changing code or `.env`.
- `docker compose logs -f backend` shows the API's log.
- `docker compose down` stops everything and keeps the data. Adding `-v` deletes the database.

### Without Docker, for development

Both reload when you save a file. They use the same ports as the containers, so run `docker compose stop backend frontend` first if those are running.

The API, from `backend/`:

```shell
uv run uvicorn app.main:app --reload
```

The chat page, from `frontend/` in a second terminal:

```shell
npm ci
npm run dev
```

Open <http://localhost:8000/health> to check the API on its own.

### Using another address

The page calls the API at `http://127.0.0.1:8000`. To change that, set `VITE_API_URL`:

- **With Docker:** under `args` in `docker-compose.yml`, then run `docker compose up -d --build` again.
- **Without Docker:** copy `frontend/.env.example` to `frontend/.env.local`, set it there and restart `npm run dev`.

If the page itself moves, add its new address to `CORS_ORIGINS` in `.env`.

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

## Evals

`backend/evals/queries.yaml` holds sample chats and what the agent should do in
each. From `backend/`, with the database running:

```
uv run python -m evals.run_evals
```

It prints pass or fail for each. It calls the real model, so it costs money. With
a Netra key, the run also appears there under Evaluation, Test Runs. Run it
before and after changing the prompt.

## Tracing

Optional. With a [Netra](https://docs.getnetra.ai) key, each chat reply is sent to Netra as one trace: the message, every model call with its tokens, every tool call and the reply. Traces from one chat share its session ID.

1. In Netra, create a key under Settings, Project, API Keys.
2. Set `NETRA_API_KEY` in `.env`. EU accounts also change `NETRA_OTLP_ENDPOINT`.
3. Restart the backend. With Docker, run `docker compose up -d` again.

Without a key, nothing is sent. Traces include what visitors type. Tests never send any.

FastAPI stays at 0.141.1 because newer versions need a newer OpenTelemetry than the Netra SDK allows.

## How it works

1. The agent saves what the visitor says as a trip: destination, dates, guests, needs and budget.
2. Once destination, dates and guests are known, it searches with SQL written in code.
3. A party too big for one room, or made of several groups, gets the cheapest set of rooms in one hotel that are all free together. Groups never share a room.
4. If nothing matches, the search drops one needed amenity, then looks within 50 km. A place we do not know is looked up on OpenStreetMap first. Dates and guests are never relaxed. If nothing fits the budget, it shows hotels up to 20% over it, marked as over budget.
5. Each result says how it falls short, such as `not confirmed: heater`. Code writes this, not the model.
6. Questions about hotels, policies and places are answered from the scraped text.
7. For other questions, such as which town has the most hotels, the model writes its own `SELECT`. It runs as the read-only user, with a time limit and a row limit, so it cannot change data or read chats.
8. If they name places they want to see, each hotel shows its straight-line distance to them. Code works out which hotel is cheapest, has the most facilities or is nearest. We have no ratings, so it never gives a score.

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
docker-compose.yml  the database, API and chat page
```

## Settings

These are optional in `.env`. The defaults are in `backend/app/config.py`.

| Setting | Default | Meaning |
|---|---|---|
| `POSTGRES_PORT` | 5432 | Port for the database on your computer. Containers always use 5432 |
| `CORS_ORIGINS` | `http://localhost:5173` | Sites allowed to call the API, comma-separated |
| `LLM_MODEL` | Claude Haiku 4.5 | The chat model |
| `NEARBY_KM` | 50 | How far to look when a destination has no match |
| `NEAR_MISS_PERCENT` | 20 | How far over budget a hotel can be and still be shown when nothing fits |
| `MAX_NEAR_MISSES` | 3 | The most over-budget hotels shown |
| `GEOCODER_USER_AGENT` | `hotel-search-demo/1.0` | How we identify ourselves to OpenStreetMap |
| `MAX_PLACES` | 5 | The most hotels one search shows |
| `MAX_SIGHTS` | 5 | The most places to see that one trip can hold |
| `LLM_TIMEOUT` | 60 | Seconds to wait without a word from the model |
| `TEXT_RESULTS` | 3 | How many pieces of text a question gets back |
| `HISTORY_RUNS` | 5 | How many past turns the agent is shown |
| `READONLY_USER` | `travel_readonly` | The database user for the model's queries |
| `NETRA_ENV` | `development` | The environment name shown on each trace |
| `QUERY_TIMEOUT_MS` | 3000 | A slower query is stopped |
| `QUERY_MAX_ROWS` | 50 | The most rows one query returns |

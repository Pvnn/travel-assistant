import json

import pytest

from app.config import settings
from app.services.readonly_query import query_reply, schema_reply

pytestmark = pytest.mark.skipif(
    not settings.readonly_password, reason="READONLY_PASSWORD is not set"
)


def rows(query: str) -> list:
    return json.loads(query_reply(query))["rows"]


def test_select_works_with_a_final_semicolon_and_percent():
    assert rows("SELECT 'a%b' LIKE 'a%';") == [[True]]


def test_hotel_tables_can_be_read():
    assert rows("SELECT count(*) FROM properties")[0][0] >= 0


@pytest.mark.parametrize(
    "query",
    [
        "DELETE FROM properties",
        "DROP TABLE properties",
        "",
        "SELECT 1; DELETE FROM properties",
    ],
)
def test_only_one_select_is_accepted(query):
    assert not query_reply(query).startswith("{")


def test_the_database_refuses_a_write_hidden_in_a_select():
    reply = query_reply(
        "WITH gone AS (DELETE FROM properties RETURNING id) SELECT * FROM gone"
    )
    assert not reply.startswith("{")


@pytest.mark.parametrize(
    "table", ["ai.agno_runs", "ai.agno_sessions", "public.alembic_version"]
)
def test_chats_and_other_tables_are_refused(table):
    assert "permission denied" in query_reply(f"SELECT * FROM {table}")


def test_a_slow_query_is_stopped(monkeypatch):
    monkeypatch.setattr(settings, "query_timeout_ms", 100)
    assert "timeout" in query_reply("SELECT pg_sleep(2)")


def test_a_large_result_is_cut(monkeypatch):
    monkeypatch.setattr(settings, "query_max_rows", 3)
    reply = json.loads(query_reply("SELECT generate_series(1, 10)"))
    assert len(reply["rows"]) == 3
    assert reply["more_rows_left_out"] is True


def test_schema_lists_only_hotel_tables():
    schema = schema_reply()
    assert "properties(" in schema
    assert "FOREIGN KEY" in schema
    assert "agno" not in schema
    assert "alembic_version" not in schema

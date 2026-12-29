"""Read-only SQL over the hotel tables.

The database is the real guard: the user logging in here can only read the
tables it was granted. The checks below give a clear reply and set limits.
"""

import json

from sqlalchemy import create_engine
from sqlalchemy.exc import DBAPIError

from app.config import settings

MAX_REPLY_CHARS = 20_000

engine = create_engine(settings.readonly_database_url)


class QueryRefused(Exception):
    """Why a query was not run, in words the agent can act on."""


def check_is_select(query: str) -> str:
    """The query without its final semicolon, if it is one SELECT."""
    query = query.strip().removesuffix(";").strip()
    first_word = query.split(maxsplit=1)[0].lower() if query else ""
    if first_word not in ("select", "with"):
        raise QueryRefused("No permission: only SELECT queries are allowed.")
    if ";" in query:
        raise QueryRefused("Send one statement at a time, with no semicolons.")
    return query


def run_select(query: str, params: tuple | None = None) -> tuple[list, list, bool]:
    """Column names, rows, and whether rows were left out."""
    if not settings.readonly_password:
        raise QueryRefused("The SQL tool is not set up.")
    try:
        with engine.connect() as connection:
            # Both limits last for this transaction only.
            connection.exec_driver_sql("SET TRANSACTION READ ONLY")
            connection.exec_driver_sql(
                f"SET LOCAL statement_timeout = {int(settings.query_timeout_ms)}"
            )
            if params is None:  # leave any % in the query alone
                connection = connection.execution_options(no_parameters=True)
            result = connection.exec_driver_sql(query, params)
            rows = result.fetchmany(settings.query_max_rows + 1)
            columns = list(result.keys())
    except DBAPIError as error:
        # Only the database's one-line message: nothing about the connection.
        diagnostic = getattr(error.orig, "diag", None)
        message = diagnostic and diagnostic.message_primary
        raise QueryRefused(message or "The database could not run that.") from None
    cut = len(rows) > settings.query_max_rows
    return columns, [list(row) for row in rows[: settings.query_max_rows]], cut


def query_reply(query: str) -> str:
    """Run the agent's query. Returns JSON, or why it was refused."""
    try:
        columns, rows, cut = run_select(check_is_select(query))
    except QueryRefused as refused:
        return str(refused)
    reply = json.dumps(
        {"columns": columns, "rows": rows, "more_rows_left_out": cut}, default=str
    )
    if len(reply) > MAX_REPLY_CHARS:
        return "The result is too large. Select fewer columns or rows."
    return reply


def schema_reply() -> str:
    """The tables this user can read, their columns and how they join."""
    try:
        # information_schema only lists what the current user may read.
        columns = run_all(
            "SELECT table_name, column_name, data_type "
            "FROM information_schema.columns WHERE table_schema = 'public' "
            "ORDER BY table_name, ordinal_position"
        )
        rules = run_all(
            "SELECT c.relname, pg_get_constraintdef(k.oid) "
            "FROM pg_constraint k JOIN pg_class c ON c.oid = k.conrelid "
            "WHERE c.relnamespace = 'public'::regnamespace "
            "AND has_table_privilege(c.oid, 'SELECT') "
            "AND k.contype IN ('p', 'f', 'c') ORDER BY c.relname, k.conname"
        )
    except QueryRefused as refused:
        return str(refused)

    tables: dict[str, list[str]] = {}
    for table, column, kind in columns:
        tables.setdefault(table, []).append(f"{column} {kind}")
    lines = [f"{table}({', '.join(found)})" for table, found in tables.items()]
    lines.append("\nKeys and allowed values:")
    lines += [f"{table}: {rule}" for table, rule in rules]
    return "\n".join(lines)


def run_all(query: str) -> list:
    """Every row of one of our own queries, with no row limit."""
    if not settings.readonly_password:
        raise QueryRefused("The SQL tool is not set up.")
    try:
        with engine.connect() as connection:
            return connection.exec_driver_sql(query).fetchall()
    except DBAPIError:
        raise QueryRefused("The database could not be read.") from None

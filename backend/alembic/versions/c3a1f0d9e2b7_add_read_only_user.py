"""add a read-only database user for the SQL tool

Revision ID: c3a1f0d9e2b7
Revises: b9f717acd7a2
"""

from typing import Sequence, Union

from alembic import op
from psycopg import sql

from app.config import settings

revision: str = "c3a1f0d9e2b7"
down_revision: Union[str, Sequence[str], None] = "b9f717acd7a2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Hotel data only. A new table stays hidden until a migration grants it.
TABLES = (
    "amenities",
    "attractions",
    "availability",
    "cafes_restaurants",
    "destinations",
    "properties",
    "property_amenities",
    "property_attractions",
    "property_cafes",
    "property_tags",
    "room_types",
)


def run(statement: str, **parts: sql.Composable) -> None:
    """Run SQL with names and values quoted safely."""
    connection = op.get_bind().connection.driver_connection
    query = sql.SQL(statement).format(**parts).as_string(connection)
    op.get_bind().exec_driver_sql(query, execution_options={"no_parameters": True})


def names() -> dict[str, sql.Composable]:
    return {
        "user": sql.Identifier(settings.readonly_user),
        "tables": sql.SQL(", ").join(sql.Identifier("public", t) for t in TABLES),
    }


def upgrade() -> None:
    if not settings.readonly_password:
        raise RuntimeError("Set READONLY_PASSWORD in .env, then migrate again.")

    # Roles belong to the whole server, so another database may have made it.
    exists = (
        op.get_bind()
        .exec_driver_sql(
            "SELECT 1 FROM pg_roles WHERE rolname = %s", (settings.readonly_user,)
        )
        .first()
    )
    if not exists:
        run("CREATE ROLE {user} LOGIN", **names())
    run(
        "ALTER ROLE {user} PASSWORD {password}",
        password=sql.Literal(settings.readonly_password),
        **names(),
    )
    run("ALTER ROLE {user} SET default_transaction_read_only = on", **names())
    run("GRANT SELECT ON {tables} TO {user}", **names())


def downgrade() -> None:
    run("REVOKE SELECT ON {tables} FROM {user}", **names())
    run("DROP ROLE {user}", **names())

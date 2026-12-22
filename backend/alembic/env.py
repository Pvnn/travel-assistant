from logging.config import fileConfig

from alembic import context

from app.db.models import Base
from app.db.session import engine

if context.config.config_file_name is not None:
    fileConfig(context.config.config_file_name)

target_metadata = Base.metadata


def include_object(object, name, type_, reflected, compare_to):
    """Skip tables that aren't ours (Agno's), so Alembic never drops them."""
    return type_ != "table" or name in target_metadata.tables


# Online mode only: we always migrate against a running database.
with engine.connect() as connection:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        include_object=include_object,
    )
    with context.begin_transaction():
        context.run_migrations()

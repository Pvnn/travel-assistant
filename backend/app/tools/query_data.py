"""Tools for read-only SQL over the hotel data. The model reads the docstrings."""

from app.services.readonly_query import query_reply, schema_reply


def get_schema() -> str:
    """The hotel tables, their columns and how they join.

    Call this before writing a query for `run_query`, so you use real names.
    """
    return schema_reply()


def run_query(query: str) -> str:
    """Run one read-only SELECT over the hotel tables (PostgreSQL).

    Only for questions the other tools cannot answer, such as counting hotels,
    finding which have a facility across towns, or listing attractions and cafes
    by town. Hotels already shown carry their `facilities`, so compare those
    without a query. Never use this for a trip's prices or availability: that is
    `search_properties`.

    Call `get_schema` first. Select only the columns you need. An amenity with no
    row for a hotel is not known, which is not the same as "no".

    Args:
        query: One SELECT statement, without semicolons.
    """
    return query_reply(query)

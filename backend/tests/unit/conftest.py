"""Fixtures shared by the unit tests."""

import pytest
from sqlalchemy.orm import Session

from app.db.models import Destination
from app.db.session import engine


@pytest.fixture
def session():
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection) as session:
            session.add(
                Destination(id=9000, name="Testville", state="HP", lat=31, lng=77)
            )
            session.flush()
            yield session
        transaction.rollback()

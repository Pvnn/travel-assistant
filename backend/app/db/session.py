from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import settings

# The engine owns the connection pool: create it once per process.
engine = create_engine(settings.database_url)

# A session is one unit of work: `with SessionLocal.begin() as session:`
SessionLocal = sessionmaker(engine)

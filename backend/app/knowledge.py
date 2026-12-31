from agno.knowledge.embedder.openai import OpenAIEmbedder
from agno.knowledge.knowledge import Knowledge
from agno.vectordb.pgvector import PgVector, SearchType

from app.config import settings
from app.db.session import engine

embedder = OpenAIEmbedder(
    id=settings.embedding_model,
    api_key=settings.litellm_api_key,
    base_url=settings.litellm_base_url,
    client_params={"timeout": settings.llm_timeout},
)

vector_db = PgVector(
    table_name="travel_knowledge",
    db_engine=engine,
    embedder=embedder,
    search_type=SearchType.hybrid,
)


knowledge = Knowledge(vector_db=vector_db)

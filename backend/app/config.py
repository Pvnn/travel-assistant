from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    postgres_user: str
    postgres_password: str
    postgres_db: str
    postgres_host: str = "127.0.0.1"
    postgres_port: int = 5432

    # The SQL tool logs in as this user, which can only read the hotel tables.
    readonly_user: str = "travel_readonly"
    readonly_password: str = ""
    query_timeout_ms: int = 3000  # a slower query is stopped
    query_max_rows: int = 50  # the most rows one query returns

    litellm_api_key: str = ""
    litellm_base_url: str = ""
    llm_model: str = "anthropic/claude-haiku-4-5-20251001"
    embedding_model: str = "openai/text-embedding-3-small"

    llm_timeout: int = 60  # seconds without a word from the model

    history_runs: int = 5  # how many past turns the agent is shown
    max_places: int = 5  # the most hotels one search shows
    max_sights: int = 5  # the most places to see that one trip can hold
    text_results: int = 3  # how many pieces of text a question gets back
    nearby_km: int = 50  # how far to look when a destination has no match
    near_miss_percent: int = 20  # how far over budget is still worth showing
    max_near_misses: int = 3  # the most over-budget hotels shown when nothing fits

    # Looks up places that are not in our destinations table (OpenStreetMap).
    geocoder_url: str = "https://nominatim.openstreetmap.org/search"
    geocoder_user_agent: str = "hotel-search-demo/1.0"  # they require one

    # Tracing with Netra. No key means no tracing.
    netra_api_key: str = ""
    netra_otlp_endpoint: str = "https://api.getnetra.ai/telemetry"  # US region
    netra_env: str = "development"

    cors_origins: str = "http://localhost:5173"  # comma-separated

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password,
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )

    @property
    def readonly_database_url(self) -> URL:
        return self.database_url.set(
            username=self.readonly_user, password=self.readonly_password
        )


settings = Settings()

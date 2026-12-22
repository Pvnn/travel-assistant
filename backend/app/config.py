from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    # TODO(you): model_config, so that .env is read

    CORS_ORIGINS: str = "http://localhost:3000" #comma separted list of allowed origin


settings = Settings()

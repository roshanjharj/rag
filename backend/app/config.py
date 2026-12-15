from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://kestrel:kestrel@localhost:5432/kestrel"

    chroma_host: str = "localhost"
    chroma_port: int = 8000

    # Default for the Ollama provider if no base URL is saved in Settings.
    ollama_base_url: str = "http://localhost:11434"

    upload_dir: str = "./data/uploads"
    max_upload_mb: int = 25

    # Used to encrypt provider API keys at rest. Change it before deploying anywhere real.
    secret_key: str = "change-me"

    cors_origins: list[str] = ["http://localhost:5173"]


@lru_cache
def get_settings() -> Settings:
    return Settings()

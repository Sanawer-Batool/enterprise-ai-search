"""Central settings loaded from environment (.env) and configs/settings.yaml."""

from pathlib import Path

import yaml
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    postgres_user: str = "search"
    postgres_password: str = ""
    postgres_db: str = "search"
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    minio_endpoint: str = "localhost:9000"
    minio_root_user: str = "minio"
    minio_root_password: str = ""
    minio_bucket: str = "raw-documents"
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "chunks"
    embedding_model: str = "BAAI/bge-m3"
    reranker_model: str = "BAAI/bge-reranker-v2-m3"
    llm_model: str = ""
    llm_api_key: str = ""
    jwt_secret: str = "change_me"

    @property
    def postgres_dsn(self) -> str:
        return (
            f"postgresql://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


settings = Settings()


def load_yaml_config(path: str = "configs/settings.yaml") -> dict:
    """Tuning values (chunk size, top-k, ...). Secrets stay in .env, never here."""
    config_path = Path(path)
    return (yaml.safe_load(config_path.read_text()) or {}) if config_path.exists() else {}

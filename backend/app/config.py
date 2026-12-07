"""Application settings, read from environment variables (and `.env` when present)."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/config.py -> project root is two levels above backend/
_PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(_PROJECT_ROOT / ".env"), extra="ignore")

    database_url: str = "postgresql+psycopg://schemesense:schemesense@localhost:5433/schemesense"
    database_url_readonly: str = ""

    # Folder holding schema.sql, import.sql, schema_pgvector.sql and data/*.csv
    data_dir: Path = _PROJECT_ROOT / "SchemeSense_app_data"

    embedding_model: str = "intfloat/multilingual-e5-base"
    embedding_dim: int = 768

    llm_provider: str = "none"          # none | anthropic | gemini | openai_compatible
    llm_model: str = ""
    llm_api_key: str = ""
    llm_base_url: str = ""
    llm_timeout_s: float = 30.0
    translator: str = "auto"            # auto | bhashini | llm | none (app.i18n.translator)
    bhashini_user_id: str = ""
    bhashini_api_key: str = ""
    bhashini_pipeline_id: str = ""

    cors_origins: str = "http://localhost:5173"
    log_level: str = "INFO"

    @property
    def csv_dir(self) -> Path:
        return self.data_dir / "data"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()

"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Typed, environment-driven settings for Sentinel AI."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = Field(default="Sentinel AI")
    app_env: str = Field(default="development")
    app_version: str = Field(default="0.1.0")
    log_level: str = Field(default="INFO")

    # API & CORS
    backend_host: str = Field(default="0.0.0.0")
    backend_port: int = Field(default=8000, ge=1, le=65535)
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://localhost:3000"]
    )

    # PostgreSQL
    postgres_host: str = Field(default="localhost")
    postgres_port: int = Field(default=5432, ge=1, le=65535)
    postgres_db: str = Field(default="sentinel_ai")
    postgres_user: str = Field(default="sentinel")
    postgres_password: str = Field(default="sentinel_dev_password_change_me", repr=False)
    database_url: str | None = Field(default=None, repr=False)

    # Qdrant & RAG
    qdrant_host: str = Field(default="localhost")
    qdrant_port: int = Field(default=6333, ge=1, le=65535)
    qdrant_collection_name: str = Field(default="sentinel_knowledge_base")
    qdrant_api_key: str | None = Field(default=None, repr=False)
    embedding_model_name: str = Field(default="sentence-transformers/all-MiniLM-L6-v2")
    embedding_dimension: int = Field(default=384, ge=64, le=4096)
    rag_chunk_size_tokens: int = Field(default=500, ge=50, le=2000)
    rag_chunk_overlap_tokens: int = Field(default=75, ge=0, le=500)
    rag_default_top_k: int = Field(default=5, ge=1, le=50)
    rag_similarity_threshold: float = Field(default=0.2, ge=0.0, le=1.0)

    # Ollama
    ollama_base_url: str = Field(default="http://localhost:11434")
    ollama_default_model: str = Field(default="llama3.2:3b")
    ollama_timeout_seconds: float = Field(default=120.0, gt=0.0)

    # Uploads & Validation
    upload_dir: Path = Field(default=Path("./uploads"))
    max_upload_size_mb: int = Field(default=25, ge=1, le=500)
    allowed_log_extensions: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [".log", ".txt", ".json", ".jsonl"]
    )
    allowed_kb_extensions: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [".md", ".txt", ".pdf"]
    )

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> list[str]:
        """Parse comma-separated or list-formatted CORS origins."""
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        if isinstance(value, list):
            return [str(origin).strip() for origin in value if str(origin).strip()]
        raise ValueError("CORS_ORIGINS must be a comma-separated string or list of URLs.")

    @field_validator("allowed_log_extensions", "allowed_kb_extensions", mode="before")
    @classmethod
    def parse_extensions(cls, value: object) -> list[str]:
        """Normalize allowed file extensions to lowercase with a leading dot."""
        if isinstance(value, str):
            items = [item.strip() for item in value.split(",") if item.strip()]
        elif isinstance(value, list):
            items = [str(item).strip() for item in value if str(item).strip()]
        else:
            raise ValueError("Allowed extensions must be a comma-separated string or list.")

        normalized: list[str] = []
        for ext in items:
            cleaned = ext.lower()
            if not cleaned.startswith("."):
                cleaned = f".{cleaned}"
            normalized.append(cleaned)
        return normalized

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        """Validate standard Python logging level names."""
        normalized = value.upper().strip()
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if normalized not in allowed:
            raise ValueError(f"LOG_LEVEL must be one of {sorted(allowed)}")
        return normalized

    @field_validator("ollama_base_url")
    @classmethod
    def normalize_ollama_url(cls, value: str) -> str:
        """Strip trailing slash and validate HTTP(S) URL scheme."""
        cleaned = value.strip().rstrip("/")
        if not cleaned.startswith(("http://", "https://")):
            raise ValueError("OLLAMA_BASE_URL must start with http:// or https://")
        return cleaned

    @property
    def sqlalchemy_database_uri(self) -> str:
        """Return explicit DATABASE_URL or build a PostgreSQL psycopg URI."""
        if self.database_url:
            return self.database_url
        return (
            f"postgresql+psycopg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def max_upload_size_bytes(self) -> int:
        """Maximum allowed upload payload size in bytes."""
        return self.max_upload_size_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()

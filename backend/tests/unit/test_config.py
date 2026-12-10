"""Unit tests for configuration parsing and validation."""

from pydantic import ValidationError
import pytest

from app.core.config import Settings


def test_settings_defaults_and_database_uri() -> None:
    """Verify default values and PostgreSQL URI construction."""
    settings = Settings(
        _env_file=None,
        postgres_user="sentinel",
        postgres_password="secret",
        postgres_host="postgres",
        postgres_port=5432,
        postgres_db="sentinel_ai",
    )
    assert settings.ollama_default_model == "llama3.2:3b"
    assert settings.sqlalchemy_database_uri == (
        "postgresql+psycopg://sentinel:secret@postgres:5432/sentinel_ai"
    )
    assert "secret" not in repr(settings)


def test_settings_parses_cors_and_extensions() -> None:
    """Verify comma-separated CORS origins and extension normalization."""
    settings = Settings(
        _env_file=None,
        cors_origins="http://localhost:5173, https://sentinel.local ",
        allowed_log_extensions="LOG, .Json",
    )
    assert settings.cors_origins == ["http://localhost:5173", "https://sentinel.local"]
    assert settings.allowed_log_extensions == [".log", ".json"]


def test_settings_rejects_invalid_log_level_and_ollama_url() -> None:
    """Verify invalid LOG_LEVEL and OLLAMA_BASE_URL values raise ValidationError."""
    with pytest.raises(ValidationError):
        Settings(_env_file=None, log_level="VERBOSE")

    with pytest.raises(ValidationError):
        Settings(_env_file=None, ollama_base_url="ftp://ollama:11434")

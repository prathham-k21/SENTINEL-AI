"""SQLAlchemy engine, session factory, and database health check helpers."""

from collections.abc import Generator
from functools import lru_cache
import logging
import time

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

logger = logging.getLogger(__name__)


def build_engine(database_uri: str | None = None) -> Engine:
    """Create a configured SQLAlchemy Engine for PostgreSQL or SQLite."""
    uri = database_uri or get_settings().sqlalchemy_database_uri
    if uri.startswith("sqlite"):
        return create_engine(uri, connect_args={"check_same_thread": False}, future=True)
    return create_engine(uri, pool_pre_ping=True, pool_size=5, max_overflow=10, future=True)


@lru_cache
def get_engine() -> Engine:
    """Return the lazily initialized application SQLAlchemy Engine."""
    return build_engine()


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    """Return the lazily initialized SQLAlchemy session factory."""
    return sessionmaker(
        bind=get_engine(),
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )


def get_db() -> Generator[Session, None, None]:
    """Yield a scoped SQLAlchemy database session per request."""
    session_factory = get_session_factory()
    db = session_factory()
    try:
        yield db
    finally:
        db.close()


def check_database_connection(db: Session) -> tuple[bool, float | None, str]:
    """Execute a lightweight SELECT 1 probe and return (ok, latency_ms, detail)."""
    start = time.perf_counter()
    try:
        db.execute(text("SELECT 1"))
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return True, latency_ms, "Connected"
    except SQLAlchemyError as exc:
        logger.warning("PostgreSQL readiness check failed: %s", type(exc).__name__)
        return False, None, f"Database unavailable ({type(exc).__name__})"

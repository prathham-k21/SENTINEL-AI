"""Shared health, system status, pagination, and error response schemas."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

ComponentState = Literal["healthy", "degraded", "unreachable"]


class ComponentHealth(BaseModel):
    """Connectivity and latency summary for an infrastructure dependency."""

    status: ComponentState
    latency_ms: float | None = None
    detail: str


class HealthLiveResponse(BaseModel):
    """Liveness probe response."""

    status: Literal["alive"] = "alive"
    service: str
    version: str
    timestamp: datetime


class HealthReadyResponse(BaseModel):
    """Readiness probe response reflecting database and optional dependency health."""

    status: Literal["ready", "not_ready"]
    database: ComponentHealth
    qdrant: ComponentHealth
    ollama: ComponentHealth
    timestamp: datetime


class ApplicationInfo(BaseModel):
    """Basic application metadata exposed in system status."""

    name: str
    version: str
    environment: str


class LLMStatusInfo(BaseModel):
    """Configured Ollama runtime status."""

    base_url: str
    default_model: str
    configured_model_available: bool
    available_models: list[str] = Field(default_factory=list)


class VectorStoreStatusInfo(BaseModel):
    """Configured Qdrant vector store status."""

    host: str
    port: int
    collection_name: str
    collection_exists: bool


class SystemStatusResponse(BaseModel):
    """Comprehensive system health and configuration overview."""

    application: ApplicationInfo
    overall_status: ComponentState
    dependencies: dict[str, ComponentHealth]
    llm: LLMStatusInfo
    vector_store: VectorStoreStatusInfo
    timestamp: datetime


class PaginationMeta(BaseModel):
    """Pagination metadata for collection endpoints."""

    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)


class ErrorDetail(BaseModel):
    """Structured error body."""

    code: str
    message: str
    details: dict[str, Any] | list[Any] = Field(default_factory=dict)
    timestamp: datetime


class ErrorResponse(BaseModel):
    """Envelope returned on all handled HTTP errors."""

    error: ErrorDetail

"""Pydantic schemas for Incident API contracts."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import PaginationMeta


class IncidentRead(BaseModel):
    """Serialized Incident summary and evidence."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    description: str | None = None
    severity: str
    status: str
    category: str | None = None
    source_service: str | None = None
    first_detected_at: datetime
    last_detected_at: datetime
    occurrence_count: int
    confidence_score: float | None = None
    evidence: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class IncidentStatusUpdateRequest(BaseModel):
    """Optional note when transitioning incident status."""

    note: str | None = Field(default=None, max_length=500)


class IncidentListResponse(BaseModel):
    """Paginated list of incidents with severity breakdown."""

    items: list[IncidentRead]
    pagination: PaginationMeta
    severity_counts: dict[str, int] = Field(default_factory=dict)

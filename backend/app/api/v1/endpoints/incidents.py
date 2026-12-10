"""Incident retrieval, filtering, and lifecycle transition endpoints."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.repositories.incident_repository import IncidentRepository
from app.schemas.common import ErrorResponse
from app.schemas.incident import (
    IncidentListResponse,
    IncidentRead,
    IncidentStatusUpdateRequest,
)
from app.services.incident_service import IncidentService

router = APIRouter(prefix="/incidents", tags=["Incidents"])

SeverityParam = Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]
IncidentStatusParam = Literal["open", "investigating", "resolved", "dismissed"]


def get_incident_service(db: Session = Depends(get_db)) -> IncidentService:
    """Dependency injector for IncidentService."""
    return IncidentService(repository=IncidentRepository(db), db=db)


@router.get(
    "",
    response_model=IncidentListResponse,
    summary="List detected incidents",
)
async def list_incidents(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    severity: SeverityParam | None = Query(default=None),
    incident_status: IncidentStatusParam | None = Query(default=None, alias="status"),
    source_service: str | None = Query(default=None, min_length=1, max_length=128),
    service: IncidentService = Depends(get_incident_service),
) -> IncidentListResponse:
    """Return a paginated, filterable list of detected operational incidents."""
    return service.list_incidents(
        limit=limit,
        offset=offset,
        severity=severity,
        status_filter=incident_status,
        source_service=source_service,
    )


@router.get(
    "/{incident_id}",
    response_model=IncidentRead,
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
    summary="Get incident details",
)
async def get_incident(
    incident_id: UUID,
    service: IncidentService = Depends(get_incident_service),
) -> IncidentRead:
    """Retrieve details and supporting log evidence for a specific incident."""
    return service.get_incident(incident_id=incident_id)


@router.patch(
    "/{incident_id}/resolve",
    response_model=IncidentRead,
    responses={
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
        status.HTTP_409_CONFLICT: {"model": ErrorResponse},
    },
    summary="Resolve an open or investigating incident",
)
async def resolve_incident(
    incident_id: UUID,
    payload: IncidentStatusUpdateRequest = Body(default_factory=IncidentStatusUpdateRequest),
    service: IncidentService = Depends(get_incident_service),
) -> IncidentRead:
    """Transition an open or investigating incident to 'resolved'."""
    return service.transition_status(incident_id, "resolved", note=payload.note)


@router.patch(
    "/{incident_id}/dismiss",
    response_model=IncidentRead,
    responses={
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
        status.HTTP_409_CONFLICT: {"model": ErrorResponse},
    },
    summary="Dismiss an open or investigating incident",
)
async def dismiss_incident(
    incident_id: UUID,
    payload: IncidentStatusUpdateRequest = Body(default_factory=IncidentStatusUpdateRequest),
    service: IncidentService = Depends(get_incident_service),
) -> IncidentRead:
    """Transition an open or investigating incident to 'dismissed'."""
    return service.transition_status(incident_id, "dismissed", note=payload.note)


@router.patch(
    "/{incident_id}/reopen",
    response_model=IncidentRead,
    responses={
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
        status.HTTP_409_CONFLICT: {"model": ErrorResponse},
    },
    summary="Reopen a resolved or dismissed incident",
)
async def reopen_incident(
    incident_id: UUID,
    payload: IncidentStatusUpdateRequest = Body(default_factory=IncidentStatusUpdateRequest),
    service: IncidentService = Depends(get_incident_service),
) -> IncidentRead:
    """Transition a resolved or dismissed incident back to 'open'."""
    return service.transition_status(incident_id, "open", note=payload.note)

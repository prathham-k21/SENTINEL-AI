"""AI investigation execution, listing, and report retrieval endpoints."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.schemas.common import ErrorResponse
from app.schemas.investigation import (
    InvestigationListResponse,
    InvestigationRead,
    InvestigationRunRequest,
)
from app.services.investigation_service import InvestigationService

router = APIRouter(prefix="/investigations", tags=["Investigations"])


def get_investigation_service(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> InvestigationService:
    """Dependency injector for InvestigationService."""
    return InvestigationService(db=db, settings=settings)


@router.post(
    "/{incident_id}/run",
    response_model=InvestigationRead,
    status_code=status.HTTP_200_OK,
    responses={
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
        status.HTTP_422_UNPROCESSABLE_CONTENT: {"model": ErrorResponse},
        status.HTTP_502_BAD_GATEWAY: {"model": ErrorResponse},
    },
    summary="Run AI root-cause investigation",
)
async def run_investigation(
    incident_id: UUID,
    payload: InvestigationRunRequest = Body(default_factory=InvestigationRunRequest),
    service: InvestigationService = Depends(get_investigation_service),
) -> InvestigationRead:
    """Execute the LangGraph root-cause investigation workflow for an incident."""
    return await service.run_investigation(incident_id=incident_id, request=payload)


@router.get(
    "",
    response_model=InvestigationListResponse,
    summary="List investigations",
)
async def list_investigations(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    incident_id: UUID | None = Query(default=None),
    service: InvestigationService = Depends(get_investigation_service),
) -> InvestigationListResponse:
    """Return paginated investigation runs optionally filtered by incident ID."""
    return service.list_investigations(limit=limit, offset=offset, incident_id=incident_id)


@router.get(
    "/{investigation_id}",
    response_model=InvestigationRead,
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
    summary="Get investigation report",
)
async def get_investigation(
    investigation_id: UUID,
    service: InvestigationService = Depends(get_investigation_service),
) -> InvestigationRead:
    """Retrieve status, evidence citations, and root-cause explanation for an investigation."""
    return service.get_investigation(investigation_id=investigation_id)


@router.get(
    "/{investigation_id}/export",
    responses={
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
        status.HTTP_409_CONFLICT: {"model": ErrorResponse},
    },
    summary="Export a completed investigation report",
)
async def export_investigation(
    investigation_id: UUID,
    export_format: Literal["markdown", "json"] = Query(default="markdown", alias="format"),
    service: InvestigationService = Depends(get_investigation_service),
) -> Response:
    """Download a completed investigation report as Markdown or JSON."""
    content, media_type, filename = service.export_investigation(
        investigation_id=investigation_id, export_format=export_format
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

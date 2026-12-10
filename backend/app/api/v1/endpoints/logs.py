"""Log ingestion and inspection endpoints."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.schemas.common import ErrorResponse
from app.schemas.log import LogFileDetailResponse, LogFileListResponse, LogUploadResponse
from app.services.log_service import LogService

router = APIRouter(prefix="/logs", tags=["Logs"])

CanonicalLevelParam = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL", "UNKNOWN"]
ProcessingStatusParam = Literal["pending", "processing", "completed", "completed_with_errors", "failed"]


def get_log_service(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> LogService:
    """Dependency injector for LogService."""
    return LogService(db=db, settings=settings)


@router.post(
    "/upload",
    response_model=LogUploadResponse,
    status_code=status.HTTP_201_CREATED,
    responses={status.HTTP_400_BAD_REQUEST: {"model": ErrorResponse}},
    summary="Upload and process an application log file",
)
async def upload_log_file(
    file: UploadFile = File(...),
    service: LogService = Depends(get_log_service),
) -> LogUploadResponse:
    """Validate, ingest, parse, normalize, and run anomaly detection on an uploaded log file."""
    return await service.upload_log_file(file)


@router.get(
    "",
    response_model=LogFileListResponse,
    summary="List uploaded log files",
)
async def list_log_files(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    processing_status: ProcessingStatusParam | None = Query(default=None, alias="status"),
    service: LogService = Depends(get_log_service),
) -> LogFileListResponse:
    """Return a paginated list of uploaded log files."""
    return service.list_log_files(limit=limit, offset=offset, status_filter=processing_status)


@router.get(
    "/{log_file_id}",
    response_model=LogFileDetailResponse,
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
    summary="Inspect a log file and its normalized entries",
)
async def get_log_file_detail(
    log_file_id: UUID,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    log_level: CanonicalLevelParam | None = Query(default=None),
    service_name: str | None = Query(default=None, min_length=1, max_length=128),
    service: LogService = Depends(get_log_service),
) -> LogFileDetailResponse:
    """Retrieve metadata and filtered normalized entries for a specific log file."""
    return service.get_log_file_detail(
        log_file_id=log_file_id,
        limit=limit,
        offset=offset,
        log_level=log_level,
        service_name=service_name,
    )

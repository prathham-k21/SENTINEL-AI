"""Liveness and readiness health probe endpoints."""

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.schemas.common import HealthLiveResponse, HealthReadyResponse
from app.services.system_service import SystemService
from app.utils.timestamps import utc_now

router = APIRouter(prefix="/health", tags=["Health"])


@router.get("/live", response_model=HealthLiveResponse, summary="Liveness probe")
async def get_liveness(settings: Settings = Depends(get_settings)) -> HealthLiveResponse:
    """Confirm the FastAPI process is alive and responding to HTTP requests."""
    return HealthLiveResponse(
        status="alive",
        service=settings.app_name,
        version=settings.app_version,
        timestamp=utc_now(),
    )


@router.get(
    "/ready",
    response_model=HealthReadyResponse,
    summary="Readiness probe",
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": HealthReadyResponse,
            "description": "Critical database dependency is unavailable.",
        }
    },
)
async def get_readiness(
    response: Response,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> HealthReadyResponse:
    """Check PostgreSQL readiness and probe optional Qdrant and Ollama services."""
    service = SystemService(settings=settings, db=db)
    readiness = await service.get_readiness()
    if readiness.status != "ready":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return readiness

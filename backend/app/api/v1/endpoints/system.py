"""System diagnostics and dependency configuration status endpoint."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.schemas.common import SystemStatusResponse
from app.services.system_service import SystemService

router = APIRouter(prefix="/system", tags=["System"])


@router.get("/status", response_model=SystemStatusResponse, summary="System status")
async def get_system_status(
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> SystemStatusResponse:
    """Return live dependency health and non-secret runtime configuration metadata."""
    service = SystemService(settings=settings, db=db)
    return await service.get_system_status()

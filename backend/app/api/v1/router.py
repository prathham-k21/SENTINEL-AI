"""Central API v1 router registering all versioned endpoint modules."""

from fastapi import APIRouter

from app.api.v1.endpoints import (
    incidents,
    investigations,
    knowledge_base,
    logs,
    system,
)

api_v1_router = APIRouter(prefix="/api/v1")

api_v1_router.include_router(system.router)
api_v1_router.include_router(logs.router)
api_v1_router.include_router(incidents.router)
api_v1_router.include_router(investigations.router)
api_v1_router.include_router(knowledge_base.router)

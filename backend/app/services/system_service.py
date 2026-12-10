"""System readiness and dependency diagnostics service."""

from sqlalchemy.orm import Session

from app.ai.llm.ollama_client import OllamaClient
from app.ai.rag.qdrant_client import QdrantStoreClient
from app.core.config import Settings
from app.db.session import check_database_connection
from app.schemas.common import (
    ApplicationInfo,
    ComponentHealth,
    ComponentState,
    HealthReadyResponse,
    LLMStatusInfo,
    SystemStatusResponse,
    VectorStoreStatusInfo,
)
from app.utils.timestamps import utc_now


class SystemService:
    """Aggregates live health and configuration telemetry across backing services."""

    def __init__(self, settings: Settings, db: Session) -> None:
        self._settings = settings
        self._db = db
        self._qdrant = QdrantStoreClient(settings)
        self._ollama = OllamaClient(settings)

    async def get_readiness(self) -> HealthReadyResponse:
        """Evaluate readiness across PostgreSQL (critical) and Qdrant/Ollama (optional)."""
        db_ok, db_latency, db_detail = check_database_connection(self._db)
        qdrant_res = self._qdrant.check_health()
        ollama_res = await self._ollama.check_health()

        db_health = ComponentHealth(
            status="healthy" if db_ok else "unreachable",
            latency_ms=db_latency,
            detail=db_detail,
        )
        qdrant_health = ComponentHealth(
            status="healthy" if qdrant_res.reachable else "unreachable",
            latency_ms=qdrant_res.latency_ms,
            detail=qdrant_res.detail,
        )
        if not ollama_res.reachable:
            ollama_status: ComponentState = "unreachable"
        elif not ollama_res.configured_model_available:
            ollama_status = "degraded"
        else:
            ollama_status = "healthy"

        ollama_health = ComponentHealth(
            status=ollama_status,
            latency_ms=ollama_res.latency_ms,
            detail=ollama_res.detail,
        )

        return HealthReadyResponse(
            status="ready" if db_ok else "not_ready",
            database=db_health,
            qdrant=qdrant_health,
            ollama=ollama_health,
            timestamp=utc_now(),
        )

    async def get_system_status(self) -> SystemStatusResponse:
        """Return detailed runtime status for the Sentinel AI dashboard."""
        db_ok, db_latency, db_detail = check_database_connection(self._db)
        qdrant_res = self._qdrant.check_health()
        ollama_res = await self._ollama.check_health()

        db_health = ComponentHealth(
            status="healthy" if db_ok else "unreachable",
            latency_ms=db_latency,
            detail=db_detail,
        )
        qdrant_health = ComponentHealth(
            status="healthy" if qdrant_res.reachable else "unreachable",
            latency_ms=qdrant_res.latency_ms,
            detail=qdrant_res.detail,
        )
        if not ollama_res.reachable:
            ollama_status: ComponentState = "unreachable"
        elif not ollama_res.configured_model_available:
            ollama_status = "degraded"
        else:
            ollama_status = "healthy"

        ollama_health = ComponentHealth(
            status=ollama_status,
            latency_ms=ollama_res.latency_ms,
            detail=ollama_res.detail,
        )

        if not db_ok:
            overall_status: ComponentState = "unreachable"
        elif qdrant_health.status != "healthy" or ollama_health.status != "healthy":
            overall_status = "degraded"
        else:
            overall_status = "healthy"

        return SystemStatusResponse(
            application=ApplicationInfo(
                name=self._settings.app_name,
                version=self._settings.app_version,
                environment=self._settings.app_env,
            ),
            overall_status=overall_status,
            dependencies={
                "postgres": db_health,
                "qdrant": qdrant_health,
                "ollama": ollama_health,
            },
            llm=LLMStatusInfo(
                base_url=self._ollama.base_url,
                default_model=self._ollama.default_model,
                configured_model_available=ollama_res.configured_model_available,
                available_models=ollama_res.available_models,
            ),
            vector_store=VectorStoreStatusInfo(
                host=self._settings.qdrant_host,
                port=self._settings.qdrant_port,
                collection_name=qdrant_res.collection_name,
                collection_exists=qdrant_res.collection_exists,
            ),
            timestamp=utc_now(),
        )

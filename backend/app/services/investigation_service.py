"""AI investigation orchestration service executing the LangGraph workflow."""

import json
import logging
from typing import Any, Literal
from uuid import UUID

from fastapi import status
from sqlalchemy.orm import Session

from app.ai.agents.investigation_graph import build_investigation_graph
from app.ai.llm.ollama_client import OllamaClient
from app.ai.rag.retriever import SemanticRetriever
from app.core.config import Settings
from app.core.exceptions import ConflictStateError, ResourceNotFoundError, SentinelBaseError
from app.repositories.incident_repository import IncidentRepository
from app.repositories.investigation_repository import InvestigationRepository
from app.schemas.common import PaginationMeta
from app.schemas.investigation import (
    InvestigationListResponse,
    InvestigationRead,
    InvestigationRunRequest,
)
from app.utils.timestamps import utc_now

logger = logging.getLogger(__name__)


class InvestigationService:
    """Coordinates LangGraph root-cause investigations against detected incidents."""

    def __init__(
        self,
        db: Session,
        settings: Settings,
        repository: InvestigationRepository | None = None,
        incident_repository: IncidentRepository | None = None,
        ollama_client: OllamaClient | None = None,
        retriever: SemanticRetriever | None = None,
    ) -> None:
        self._db = db
        self._settings = settings
        self._repository = repository or InvestigationRepository(db)
        self._incident_repo = incident_repository or IncidentRepository(db)
        self._ollama_client = ollama_client or OllamaClient(settings)
        self._retriever = retriever or SemanticRetriever(settings)

    async def run_investigation(
        self, incident_id: UUID, request: InvestigationRunRequest
    ) -> InvestigationRead:
        """Create a persisted investigation, execute the LangGraph workflow, and store results."""
        incident = self._incident_repo.get_by_id(incident_id)
        if incident is None:
            raise ResourceNotFoundError("Incident", str(incident_id))

        target_model = (request.model_name or self._settings.ollama_default_model).strip()
        investigation = self._repository.create_pending(
            incident_id=incident_id,
            model_name=target_model,
        )
        self._db.commit()
        self._db.refresh(investigation)

        self._repository.mark_running(investigation)
        self._db.commit()

        graph = build_investigation_graph(
            db=self._db,
            settings=self._settings,
            ollama_client=self._ollama_client,
            retriever=self._retriever,
        )

        try:
            await graph.ainvoke(
                {
                    "investigation_id": investigation.id,
                    "incident_id": incident_id,
                    "model_name": target_model,
                    "include_rag": request.include_rag,
                    "retry_count": 0,
                    "node_timings_ms": {},
                }
            )
        except Exception as exc:
            logger.exception("Investigation graph execution error for %s", investigation.id)
            self._db.rollback()
            refreshed = self._repository.get_by_id(investigation.id)
            if refreshed is not None and refreshed.status != "failed":
                self._repository.mark_failed(
                    investigation=refreshed,
                    evidence=refreshed.evidence or {},
                    execution_metadata={"error": f"Workflow execution failed ({type(exc).__name__})."},
                    completed_at=utc_now(),
                )
                self._db.commit()
            raise SentinelBaseError(
                message="Investigation execution failed unexpectedly.",
                code="INVESTIGATION_FAILED",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                details={"investigation_id": str(investigation.id)},
            ) from exc

        self._db.refresh(investigation)
        if investigation.status != "completed":
            error_message = str(
                (investigation.execution_metadata or {}).get(
                    "error", "Investigation failed validation or LLM inference."
                )
            )
            http_status = (
                status.HTTP_502_BAD_GATEWAY
                if "Ollama" in error_message or "model" in error_message.lower()
                else status.HTTP_422_UNPROCESSABLE_CONTENT
            )
            raise SentinelBaseError(
                message=error_message,
                code="INVESTIGATION_FAILED",
                status_code=http_status,
                details={"investigation_id": str(investigation.id)},
            )

        return InvestigationRead.model_validate(investigation)

    def get_investigation(self, investigation_id: UUID) -> InvestigationRead:
        """Fetch a persisted investigation report or failure record."""
        investigation = self._repository.get_by_id(investigation_id)
        if investigation is None:
            raise ResourceNotFoundError("Investigation", str(investigation_id))
        return InvestigationRead.model_validate(investigation)

    def list_investigations(
        self, limit: int = 50, offset: int = 0, incident_id: UUID | None = None
    ) -> InvestigationListResponse:
        """Return paginated historical investigations optionally filtered by incident."""
        items, total = self._repository.list_investigations(
            limit=limit, offset=offset, incident_id=incident_id
        )
        return InvestigationListResponse(
            items=[InvestigationRead.model_validate(item) for item in items],
            pagination=PaginationMeta(total=total, limit=limit, offset=offset),
        )

    def export_investigation(
        self, investigation_id: UUID, export_format: Literal["markdown", "json"]
    ) -> tuple[str, str, str]:
        """Render a completed investigation as downloadable Markdown or JSON."""
        investigation = self._repository.get_by_id(investigation_id)
        if investigation is None:
            raise ResourceNotFoundError("Investigation", str(investigation_id))

        if investigation.status != "completed":
            raise ConflictStateError(
                code="INVESTIGATION_NOT_COMPLETED",
                message=f"Only completed investigations can be exported (current status: '{investigation.status}').",
                details={"status": investigation.status},
            )

        incident = self._incident_repo.get_by_id(investigation.incident_id)
        evidence = investigation.evidence or {}
        incident_info: dict[str, Any] = {
            "id": str(investigation.incident_id),
            "title": incident.title if incident else "Unknown",
            "severity": incident.severity if incident else "UNKNOWN",
            "status": incident.status if incident else "unknown",
            "category": incident.category if incident else None,
            "source_service": incident.source_service if incident else None,
            "occurrence_count": incident.occurrence_count if incident else None,
            "first_detected_at": incident.first_detected_at.isoformat() if incident else None,
            "last_detected_at": incident.last_detected_at.isoformat() if incident else None,
        }

        if export_format == "json":
            payload = {
                "investigation_id": str(investigation.id),
                "status": investigation.status,
                "model_name": investigation.model_name,
                "confidence_score": evidence.get("confidence_score"),
                "created_at": investigation.created_at.isoformat(),
                "completed_at": investigation.completed_at.isoformat()
                if investigation.completed_at
                else None,
                "incident": incident_info,
                "incident_summary": evidence.get("incident_summary"),
                "probable_root_cause": investigation.probable_root_cause,
                "explanation": investigation.explanation,
                "impact_assessment": evidence.get("impact_assessment"),
                "recommendations": investigation.recommendations,
                "supporting_log_evidence": evidence.get("observed_log_evidence", []),
                "cited_supporting_evidence": evidence.get("cited_supporting_evidence", []),
                "retrieved_knowledge_sources": evidence.get("retrieved_knowledge_chunks", []),
                "knowledge_sources_used": evidence.get("knowledge_sources_used", []),
                "execution_metadata": investigation.execution_metadata,
            }
            return (
                json.dumps(payload, indent=2, ensure_ascii=False),
                "application/json",
                f"investigation-{investigation.id}.json",
            )

        lines = [
            f"# Sentinel AI Investigation Report",
            "",
            f"- **Investigation ID**: `{investigation.id}`",
            f"- **Status**: `{investigation.status}`",
            f"- **Model**: `{investigation.model_name or 'N/A'}`",
            f"- **Confidence Score**: {evidence.get('confidence_score', 'N/A')}",
            f"- **Created At**: {investigation.created_at.isoformat()}",
            f"- **Completed At**: {investigation.completed_at.isoformat() if investigation.completed_at else 'N/A'}",
            "",
            "## Incident Information",
            f"- **Incident ID**: `{incident_info['id']}`",
            f"- **Title**: {incident_info['title']}",
            f"- **Severity**: `{incident_info['severity']}` | **Status**: `{incident_info['status']}`",
            f"- **Service**: `{incident_info['source_service'] or 'platform'}` | **Category**: `{incident_info['category'] or 'N/A'}`",
            f"- **Occurrences**: {incident_info['occurrence_count']}",
            "",
            "## Probable Root Cause",
            investigation.probable_root_cause or "N/A",
            "",
            "## Root Cause Explanation",
            investigation.explanation or "N/A",
            "",
            "## Recommendations (Advisory)",
        ]
        for rec in investigation.recommendations or []:
            if isinstance(rec, dict):
                lines.append(f"- [{rec.get('type', 'step')}] {rec.get('step', '')}")
            else:
                lines.append(f"- {rec}")

        lines.extend(["", "## Supporting Log Evidence"])
        for entry in evidence.get("observed_log_evidence", []):
            lines.append(
                f"- `{entry.get('entry_id') or 'sample'}` [{entry.get('log_level', 'LOG')}] "
                f"`{entry.get('service_name') or 'unknown'}`: {entry.get('message', '')}"
            )

        lines.extend(["", "## Retrieved Knowledge Sources"])
        chunks = evidence.get("retrieved_knowledge_chunks", [])
        if chunks:
            for chunk in chunks:
                lines.append(
                    f"- `{chunk.get('filename')}` (doc `{chunk.get('document_id')}`, "
                    f"chunk #{chunk.get('chunk_index')}, score={chunk.get('similarity_score')})"
                )
        else:
            lines.append("- None retrieved.")

        return (
            "\n".join(lines) + "\n",
            "text/markdown; charset=utf-8",
            f"investigation-{investigation.id}.md",
        )

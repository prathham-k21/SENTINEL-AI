"""Data access repository for Investigation models."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models.investigation import Investigation


class InvestigationRepository:
    """Encapsulates persistence queries and lifecycle transitions for AI investigations."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def get_by_id(self, investigation_id: UUID) -> Investigation | None:
        """Fetch a single Investigation by UUID."""
        return self._db.get(Investigation, investigation_id)

    def list_for_incident(self, incident_id: UUID) -> list[Investigation]:
        """Return all investigations linked to an Incident, newest first."""
        stmt = (
            select(Investigation)
            .where(Investigation.incident_id == incident_id)
            .order_by(Investigation.created_at.desc())
        )
        return list(self._db.scalars(stmt).all())

    def list_investigations(
        self,
        limit: int = 50,
        offset: int = 0,
        incident_id: UUID | None = None,
    ) -> tuple[list[Investigation], int]:
        """Return paginated investigations optionally filtered by incident_id."""
        count_stmt = select(func.count()).select_from(Investigation)
        stmt = select(Investigation)

        if incident_id is not None:
            count_stmt = count_stmt.where(Investigation.incident_id == incident_id)
            stmt = stmt.where(Investigation.incident_id == incident_id)

        total = self._db.scalar(count_stmt) or 0
        stmt = stmt.order_by(Investigation.created_at.desc()).limit(limit).offset(offset)
        return list(self._db.scalars(stmt).all()), int(total)

    def create_pending(self, incident_id: UUID, model_name: str) -> Investigation:
        """Create a new Investigation in 'pending' status."""
        investigation = Investigation(
            incident_id=incident_id,
            status="pending",
            model_name=model_name,
            recommendations=[],
            evidence={},
            execution_metadata={},
        )
        self._db.add(investigation)
        self._db.flush()
        return investigation

    def mark_running(self, investigation: Investigation) -> Investigation:
        """Transition an Investigation to 'running'."""
        investigation.status = "running"
        self._db.flush()
        return investigation

    def mark_completed(
        self,
        investigation: Investigation,
        probable_root_cause: str,
        explanation: str,
        recommendations: list[Any],
        evidence: dict[str, Any],
        execution_metadata: dict[str, Any],
        completed_at: datetime,
    ) -> Investigation:
        """Persist validated investigation outputs and transition to 'completed'."""
        investigation.status = "completed"
        investigation.probable_root_cause = probable_root_cause
        investigation.explanation = explanation
        investigation.recommendations = recommendations
        investigation.evidence = evidence
        investigation.execution_metadata = execution_metadata
        investigation.completed_at = completed_at
        self._db.flush()
        return investigation

    def mark_failed(
        self,
        investigation: Investigation,
        evidence: dict[str, Any],
        execution_metadata: dict[str, Any],
        completed_at: datetime,
    ) -> Investigation:
        """Persist failure diagnostics and transition to 'failed'."""
        investigation.status = "failed"
        investigation.evidence = evidence
        investigation.execution_metadata = execution_metadata
        investigation.completed_at = completed_at
        self._db.flush()
        return investigation

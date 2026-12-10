"""Incident query and controlled lifecycle management service."""

from uuid import UUID

from sqlalchemy.orm import Session

from app.core.exceptions import ConflictStateError, ResourceNotFoundError
from app.repositories.incident_repository import IncidentRepository
from app.schemas.common import PaginationMeta
from app.schemas.incident import IncidentListResponse, IncidentRead
from app.utils.timestamps import utc_now

_ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "open": {"resolved", "dismissed"},
    "investigating": {"resolved", "dismissed"},
    "resolved": {"open"},
    "dismissed": {"open"},
}


class IncidentService:
    """Coordinates incident retrieval, filtering, and lifecycle status transitions."""

    def __init__(self, repository: IncidentRepository, db: Session | None = None) -> None:
        self._repository = repository
        self._db = db

    def list_incidents(
        self,
        limit: int = 50,
        offset: int = 0,
        severity: str | None = None,
        status_filter: str | None = None,
        source_service: str | None = None,
    ) -> IncidentListResponse:
        """List detected incidents with filtering, pagination, and severity counts."""
        normalized_severity = severity.upper().strip() if severity else None
        normalized_status = status_filter.lower().strip() if status_filter else None
        normalized_service = source_service.strip() if source_service else None

        items, total, severity_counts = self._repository.list_incidents(
            limit=limit,
            offset=offset,
            severity=normalized_severity,
            status_filter=normalized_status,
            source_service=normalized_service,
        )
        return IncidentListResponse(
            items=[IncidentRead.model_validate(item) for item in items],
            pagination=PaginationMeta(total=total, limit=limit, offset=offset),
            severity_counts=severity_counts,
        )

    def get_incident(self, incident_id: UUID) -> IncidentRead:
        """Retrieve a single incident with supporting evidence."""
        incident = self._repository.get_by_id(incident_id)
        if incident is None:
            raise ResourceNotFoundError("Incident", str(incident_id))
        return IncidentRead.model_validate(incident)

    def transition_status(
        self, incident_id: UUID, target_status: str, note: str | None = None
    ) -> IncidentRead:
        """Validate and persist a controlled incident lifecycle transition."""
        incident = self._repository.get_by_id(incident_id)
        if incident is None:
            raise ResourceNotFoundError("Incident", str(incident_id))

        current = incident.status.lower()
        allowed = _ALLOWED_TRANSITIONS.get(current, set())
        if target_status not in allowed:
            raise ConflictStateError(
                code="INVALID_STATUS_TRANSITION",
                message=f"Cannot transition incident from '{current}' to '{target_status}'.",
                details={"current_status": current, "target_status": target_status},
            )

        self._repository.update_status(
            incident=incident,
            new_status=target_status,
            changed_at_iso=utc_now().isoformat(),
            note=note.strip() if note else None,
        )
        if self._db is not None:
            self._db.commit()
            self._db.refresh(incident)
        return IncidentRead.model_validate(incident)

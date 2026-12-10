"""Data access repository for Incident models."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models.incident import Incident
from app.detection.classifier import ClassifiedIncident
from app.utils.timestamps import ensure_utc

_SEVERITY_RANK = {"LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}


class IncidentRepository:
    """Encapsulates persistence queries and deduplicating merges for detected incidents."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def get_by_id(self, incident_id: UUID) -> Incident | None:
        """Fetch a single Incident by UUID."""
        return self._db.get(Incident, incident_id)

    def list_incidents(
        self,
        limit: int = 50,
        offset: int = 0,
        severity: str | None = None,
        status_filter: str | None = None,
        source_service: str | None = None,
    ) -> tuple[list[Incident], int, dict[str, int]]:
        """Return filtered paginated incidents, total count, and severity distribution."""
        count_stmt = select(func.count()).select_from(Incident)
        stmt = select(Incident)

        if severity:
            count_stmt = count_stmt.where(Incident.severity == severity)
            stmt = stmt.where(Incident.severity == severity)
        if status_filter:
            count_stmt = count_stmt.where(Incident.status == status_filter)
            stmt = stmt.where(Incident.status == status_filter)
        if source_service:
            count_stmt = count_stmt.where(Incident.source_service == source_service)
            stmt = stmt.where(Incident.source_service == source_service)

        total = self._db.scalar(count_stmt) or 0
        stmt = stmt.order_by(Incident.last_detected_at.desc()).limit(limit).offset(offset)
        items = list(self._db.scalars(stmt).all())

        severity_rows = self._db.execute(
            select(Incident.severity, func.count(Incident.id)).group_by(Incident.severity)
        ).all()
        severity_counts = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0}
        for sev, count in severity_rows:
            key = str(sev).upper()
            severity_counts[key] = severity_counts.get(key, 0) + int(count)

        return items, int(total), severity_counts

    def find_open_match(self, source_service: str | None, category: str) -> Incident | None:
        """Find an existing open incident matching service and category to prevent duplicates."""
        stmt = select(Incident).where(
            Incident.status == "open",
            Incident.category == category,
        )
        if source_service is None:
            stmt = stmt.where(Incident.source_service.is_(None))
        else:
            stmt = stmt.where(Incident.source_service == source_service)
        return self._db.scalars(stmt.order_by(Incident.last_detected_at.desc())).first()

    def create_or_merge(self, candidate: ClassifiedIncident) -> tuple[Incident, bool]:
        """Merge into a matching open incident or persist a new Incident. Returns (incident, is_new)."""
        existing = self.find_open_match(candidate.source_service, candidate.category)
        if existing is None:
            incident = Incident(
                title=candidate.title,
                description=candidate.description,
                severity=candidate.severity,
                status="open",
                category=candidate.category,
                source_service=candidate.source_service,
                first_detected_at=candidate.first_detected_at,
                last_detected_at=candidate.last_detected_at,
                occurrence_count=candidate.occurrence_count,
                confidence_score=candidate.confidence_score,
                evidence=candidate.evidence,
            )
            self._db.add(incident)
            self._db.flush()
            return incident, True

        existing.first_detected_at = min(
            ensure_utc(existing.first_detected_at), ensure_utc(candidate.first_detected_at)
        )
        existing.last_detected_at = max(
            ensure_utc(existing.last_detected_at), ensure_utc(candidate.last_detected_at)
        )
        existing.occurrence_count += candidate.occurrence_count

        if _SEVERITY_RANK.get(candidate.severity, 0) > _SEVERITY_RANK.get(existing.severity.upper(), 0):
            existing.severity = candidate.severity
        if candidate.confidence_score > (existing.confidence_score or 0.0):
            existing.confidence_score = candidate.confidence_score

        merged_evidence = dict(existing.evidence or {})
        for list_key, cap in (("log_file_ids", 25), ("log_entry_ids", 100), ("sample_messages", 5)):
            combined = list(merged_evidence.get(list_key, []))
            for item in candidate.evidence.get(list_key, []):
                if item not in combined and len(combined) < cap:
                    combined.append(item)
            merged_evidence[list_key] = combined

        merged_signals = list(merged_evidence.get("signals", []))
        merged_signals.extend(candidate.evidence.get("signals", []))
        merged_evidence["signals"] = merged_signals[-20:]
        existing.evidence = merged_evidence
        self._db.flush()
        return existing, False

    def update_status(
        self,
        incident: Incident,
        new_status: str,
        changed_at_iso: str,
        note: str | None = None,
    ) -> Incident:
        """Persist a validated status change and append an audit entry to evidence."""
        previous_status = incident.status
        incident.status = new_status
        updated_evidence = dict(incident.evidence or {})
        history = list(updated_evidence.get("status_history", []))
        history.append(
            {
                "from": previous_status,
                "to": new_status,
                "changed_at": changed_at_iso,
                "note": note,
            }
        )
        updated_evidence["status_history"] = history[-25:]
        updated_evidence["last_status_changed_at"] = changed_at_iso
        incident.evidence = updated_evidence
        self._db.flush()
        return incident

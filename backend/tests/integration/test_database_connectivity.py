"""Integration tests for SQLAlchemy database connectivity, ORM models, and repositories."""

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.db.models.incident import Incident
from app.db.models.investigation import Investigation
from app.db.models.knowledge_document import KnowledgeDocument
from app.db.models.log_entry import LogEntry
from app.db.models.log_file import LogFile
from app.db.session import check_database_connection
from app.repositories.incident_repository import IncidentRepository
from app.repositories.investigation_repository import InvestigationRepository
from app.repositories.log_repository import LogRepository


def test_database_connection_probe_succeeds(db_session: Session) -> None:
    """check_database_connection executes SELECT 1 successfully."""
    ok, latency_ms, detail = check_database_connection(db_session)
    assert ok is True
    assert latency_ms is not None and latency_ms >= 0.0
    assert detail == "Connected"


def test_orm_models_and_repositories_roundtrip(db_session: Session) -> None:
    """Verify UUID relationships, metadata mapping, and repository queries."""
    now = datetime.now(timezone.utc)

    log_file = LogFile(
        filename="abc123.log",
        original_filename="app.log",
        file_type="log",
        file_size=512,
        total_entries=1,
        processing_status="completed",
    )
    db_session.add(log_file)
    db_session.flush()

    entry = LogEntry(
        log_file_id=log_file.id,
        timestamp=now,
        service_name="auth-service",
        log_level="ERROR",
        message="Database connection pool exhausted",
        source="auth.db",
        entry_metadata={"trace_id": "trace-001"},
    )
    db_session.add(entry)

    incident = Incident(
        title="Auth DB pool exhaustion",
        description="Spike in connection pool timeouts",
        severity="high",
        status="open",
        category="database",
        source_service="auth-service",
        first_detected_at=now,
        last_detected_at=now,
        occurrence_count=5,
        confidence_score=0.92,
        evidence={"log_entry_ids": [str(entry.id)]},
    )
    db_session.add(incident)
    db_session.flush()

    investigation = Investigation(
        incident_id=incident.id,
        status="pending",
        model_name="llama3.2:3b",
        recommendations=[],
        evidence={},
        execution_metadata={},
    )
    kb_doc = KnowledgeDocument(
        filename="db-pool-runbook.md",
        document_type="md",
        content_hash="a" * 64,
        processing_status="pending",
        chunk_count=0,
    )
    db_session.add_all([investigation, kb_doc])
    db_session.commit()

    log_repo = LogRepository(db_session)
    files, total_files, total_entries_sum = log_repo.list_files()
    assert total_files == 1
    assert total_entries_sum == 1
    assert files[0].id == log_file.id

    entries, total_entries = log_repo.list_entries_for_file(log_file.id)
    assert total_entries == 1
    assert entries[0].entry_metadata["trace_id"] == "trace-001"

    incident_repo = IncidentRepository(db_session)
    incidents, total_incidents, severity_counts = incident_repo.list_incidents()
    assert total_incidents == 1
    assert severity_counts["HIGH"] == 1
    assert incidents[0].id == incident.id

    inv_repo = InvestigationRepository(db_session)
    investigations = inv_repo.list_for_incident(incident.id)
    assert len(investigations) == 1
    assert investigations[0].id == investigation.id

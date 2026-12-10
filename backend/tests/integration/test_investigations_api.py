"""Integration tests for LangGraph workflow, validation retries, persistence, and APIs."""

from datetime import datetime, timezone
import json
from typing import Any
import uuid

from fastapi.testclient import TestClient
from qdrant_client import QdrantClient
import pytest
from sqlalchemy.orm import Session

from app.ai.llm.ollama_client import OllamaChatResult
from app.ai.rag.document_processor import DocumentChunk
from app.ai.rag.qdrant_client import QdrantStoreClient
from app.ai.rag.retriever import SemanticRetriever
from app.api.v1.endpoints.investigations import get_investigation_service
from app.core.config import Settings
from app.core.exceptions import ExternalServiceError
from app.db.models.incident import Incident
from app.db.models.log_entry import LogEntry
from app.db.models.log_file import LogFile
from app.services.investigation_service import InvestigationService
from tests.integration.test_knowledge_base_api import DeterministicFakeEmbedder


class FakeOllamaClient:
    """Scripted Ollama client returning predetermined responses or raising errors."""

    def __init__(self, responses: list[dict[str, Any] | Exception]) -> None:
        self._responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    async def generate_json(
        self, system_prompt: str, user_prompt: str, model_name: str | None = None
    ) -> OllamaChatResult:
        self.calls.append({"system": system_prompt, "user": user_prompt, "model": model_name})
        next_item = self._responses.pop(0)
        if isinstance(next_item, Exception):
            raise next_item
        return OllamaChatResult(
            model_name=model_name or "llama3.2:3b",
            content=json.dumps(next_item),
            parsed_json=next_item,
            duration_ms=12.5,
        )


def _seed_incident_with_logs(db_session: Session) -> tuple[Incident, LogEntry]:
    now = datetime.now(timezone.utc)
    log_file = LogFile(
        filename="seed.log",
        original_filename="seed.log",
        file_type="log",
        file_size=256,
        total_entries=1,
        processing_status="completed",
    )
    db_session.add(log_file)
    db_session.flush()

    entry = LogEntry(
        log_file_id=log_file.id,
        timestamp=now,
        service_name="payment-service",
        log_level="ERROR",
        message="Database connection timeout after 5000ms",
        source="pool",
        entry_metadata={},
    )
    db_session.add(entry)
    db_session.flush()

    incident = Incident(
        title="Connection timeout in payment-service",
        description="Spike in DB timeouts",
        severity="CRITICAL",
        status="open",
        category="connectivity",
        source_service="payment-service",
        first_detected_at=now,
        last_detected_at=now,
        occurrence_count=4,
        confidence_score=0.9,
        evidence={"log_entry_ids": [str(entry.id)], "sample_messages": [entry.message]},
    )
    db_session.add(incident)
    db_session.commit()
    return incident, entry


def _build_retriever(settings: Settings) -> tuple[SemanticRetriever, uuid.UUID]:
    embedder = DeterministicFakeEmbedder()
    store = QdrantStoreClient(settings=settings, client=QdrantClient(":memory:"))
    doc_id = uuid.uuid4()
    chunk = DocumentChunk(
        document_id=doc_id,
        chunk_index=0,
        filename="db_pool_runbook.md",
        document_type="md",
        text="Database connection pool exhausted troubleshooting and pg_stat_activity checks.",
    )
    store.upsert_document_chunks([chunk], embedder.embed_texts([chunk.text]))
    return SemanticRetriever(settings=settings, embedder=embedder, vector_store=store), doc_id


def test_run_investigation_succeeds_with_rag_and_persists_report(
    client: TestClient, db_session: Session, test_settings: Settings
) -> None:
    """Full LangGraph workflow executes, validates citations, persists, and serves GET report."""
    incident, entry = _seed_incident_with_logs(db_session)
    retriever, doc_id = _build_retriever(test_settings)

    valid_output = {
        "incident_summary": "payment-service experienced database connection timeouts.",
        "probable_root_cause": "PostgreSQL connection pool exhaustion under concurrent load.",
        "root_cause_explanation": "Repeated 5000ms timeouts align with connection pool saturation.",
        "supporting_evidence": [
            {"entry_id": str(entry.id), "observation": "5000ms DB timeout observed."}
        ],
        "impact_assessment": "Checkout transactions failing.",
        "recommended_resolution_steps": ["Inspect pg_stat_activity for idle-in-transaction locks."],
        "preventive_measures": ["Configure pool_timeout and statement_timeout."],
        "confidence_score": 0.85,
        "knowledge_sources_used": [
            {
                "document_id": str(doc_id),
                "filename": "db_pool_runbook.md",
                "chunk_index": 0,
                "relevance_note": "Matches pool exhaustion symptoms.",
            }
        ],
    }
    fake_ollama = FakeOllamaClient([valid_output])

    def override_inv_service() -> InvestigationService:
        return InvestigationService(
            db=db_session,
            settings=test_settings,
            ollama_client=fake_ollama,  # type: ignore[arg-type]
            retriever=retriever,
        )

    client.app.dependency_overrides[get_investigation_service] = override_inv_service  # type: ignore[attr-defined]

    run_resp = client.post(f"/api/v1/investigations/{incident.id}/run", json={"include_rag": True})
    assert run_resp.status_code == 200
    body = run_resp.json()
    assert body["status"] == "completed"
    assert body["probable_root_cause"] == valid_output["probable_root_cause"]
    assert body["evidence"]["confidence_score"] == 0.85
    assert len(body["evidence"]["retrieved_knowledge_chunks"]) == 1
    assert body["execution_metadata"]["rag_status"] == "retrieved"

    get_resp = client.get(f"/api/v1/investigations/{body['id']}")
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == body["id"]

    list_resp = client.get(f"/api/v1/investigations?incident_id={incident.id}")
    assert list_resp.status_code == 200
    assert list_resp.json()["pagination"]["total"] == 1


def test_invalid_evidence_reference_triggers_retry_and_persists_failure_if_unresolved(
    client: TestClient, db_session: Session, test_settings: Settings
) -> None:
    """Hallucinated entry/document IDs are rejected; persistent invalid output saves 'failed'."""
    incident, _ = _seed_incident_with_logs(db_session)
    retriever, _ = _build_retriever(test_settings)

    hallucinated = {
        "incident_summary": "Summary",
        "probable_root_cause": "Cause",
        "root_cause_explanation": "Explanation",
        "supporting_evidence": [{"entry_id": "fake-entry-id-999", "observation": "Invented"}],
        "impact_assessment": "High",
        "recommended_resolution_steps": ["Check DB"],
        "preventive_measures": [],
        "confidence_score": 0.9,
        "knowledge_sources_used": [],
    }
    fake_ollama = FakeOllamaClient([hallucinated, hallucinated])

    def override_inv_service() -> InvestigationService:
        return InvestigationService(
            db=db_session,
            settings=test_settings,
            ollama_client=fake_ollama,  # type: ignore[arg-type]
            retriever=retriever,
        )

    client.app.dependency_overrides[get_investigation_service] = override_inv_service  # type: ignore[attr-defined]

    resp = client.post(f"/api/v1/investigations/{incident.id}/run")
    assert resp.status_code == 422
    assert len(fake_ollama.calls) == 2  # Initial attempt + 1 controlled retry

    inv_id = resp.json()["error"]["details"]["investigation_id"]
    persisted = client.get(f"/api/v1/investigations/{inv_id}")
    assert persisted.status_code == 200
    assert persisted.json()["status"] == "failed"
    assert "fake-entry-id-999" in persisted.json()["execution_metadata"]["error"]


def test_ollama_unavailable_and_missing_incident_handling(
    client: TestClient, db_session: Session, test_settings: Settings
) -> None:
    """Missing incidents return 404; Ollama failures persist failed investigation and return 502."""
    assert client.post(f"/api/v1/investigations/{uuid.uuid4()}/run").status_code == 404
    assert client.get(f"/api/v1/investigations/{uuid.uuid4()}").status_code == 404

    incident, _ = _seed_incident_with_logs(db_session)
    retriever, _ = _build_retriever(test_settings)
    fake_ollama = FakeOllamaClient(
        [ExternalServiceError("ollama", "Ollama service at http://ollama:11434 is unreachable.")]
    )

    def override_inv_service() -> InvestigationService:
        return InvestigationService(
            db=db_session,
            settings=test_settings,
            ollama_client=fake_ollama,  # type: ignore[arg-type]
            retriever=retriever,
        )

    client.app.dependency_overrides[get_investigation_service] = override_inv_service  # type: ignore[attr-defined]
    resp = client.post(f"/api/v1/investigations/{incident.id}/run")
    assert resp.status_code == 502
    inv_id = resp.json()["error"]["details"]["investigation_id"]
    persisted = client.get(f"/api/v1/investigations/{inv_id}")
    assert persisted.status_code == 200
    assert persisted.json()["status"] == "failed"

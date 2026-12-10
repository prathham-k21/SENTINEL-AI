"""Integration tests for incident lifecycle management and investigation report export."""

import json
import uuid

from fastapi.testclient import TestClient
from qdrant_client import QdrantClient
from sqlalchemy.orm import Session

from app.ai.rag.qdrant_client import QdrantStoreClient
from app.ai.rag.retriever import SemanticRetriever
from app.api.v1.endpoints.investigations import get_investigation_service
from app.core.config import Settings
from app.core.exceptions import ExternalServiceError
from app.services.investigation_service import InvestigationService
from tests.integration.test_investigations_api import FakeOllamaClient, _seed_incident_with_logs
from tests.integration.test_knowledge_base_api import DeterministicFakeEmbedder


def test_incident_lifecycle_transitions_and_preserves_investigations(
    client: TestClient, db_session: Session, test_settings: Settings
) -> None:
    """Resolve, dismiss, reopen transitions persist history, reject invalid transitions, and keep investigations."""
    incident, entry = _seed_incident_with_logs(db_session)
    retriever = SemanticRetriever(
        settings=test_settings,
        embedder=DeterministicFakeEmbedder(),
        vector_store=QdrantStoreClient(settings=test_settings, client=QdrantClient(":memory:")),
    )
    valid_output = {
        "incident_summary": "DB timeout",
        "probable_root_cause": "Pool exhausted",
        "root_cause_explanation": "Repeated timeouts observed.",
        "supporting_evidence": [{"entry_id": str(entry.id), "observation": "Timeout"}],
        "impact_assessment": "High",
        "recommended_resolution_steps": ["Check pool_size"],
        "preventive_measures": ["Set statement_timeout"],
        "confidence_score": 0.85,
        "knowledge_sources_used": [],
    }
    client.app.dependency_overrides[get_investigation_service] = lambda: InvestigationService(  # type: ignore[attr-defined]
        db=db_session,
        settings=test_settings,
        ollama_client=FakeOllamaClient([valid_output]),  # type: ignore[arg-type]
        retriever=retriever,
    )

    run_resp = client.post(f"/api/v1/investigations/{incident.id}/run")
    assert run_resp.status_code == 200
    inv_id = run_resp.json()["id"]

    # Resolve open incident
    res_resp = client.patch(f"/api/v1/incidents/{incident.id}/resolve", json={"note": "Fixed pool"})
    assert res_resp.status_code == 200
    assert res_resp.json()["status"] == "resolved"
    assert len(res_resp.json()["evidence"]["status_history"]) == 1

    # Invalid transition: cannot dismiss a resolved incident directly
    bad_dismiss = client.patch(f"/api/v1/incidents/{incident.id}/dismiss")
    assert bad_dismiss.status_code == 409
    assert bad_dismiss.json()["error"]["code"] == "INVALID_STATUS_TRANSITION"

    # Reopen resolved incident
    reopen_resp = client.patch(f"/api/v1/incidents/{incident.id}/reopen")
    assert reopen_resp.status_code == 200
    assert reopen_resp.json()["status"] == "open"

    # Dismiss open incident
    dismiss_resp = client.patch(f"/api/v1/incidents/{incident.id}/dismiss")
    assert dismiss_resp.status_code == 200
    assert dismiss_resp.json()["status"] == "dismissed"

    # Investigation history remains intact
    hist_resp = client.get(f"/api/v1/investigations?incident_id={incident.id}")
    assert hist_resp.status_code == 200
    assert hist_resp.json()["items"][0]["id"] == inv_id

    # Missing incident returns 404
    assert client.patch(f"/api/v1/incidents/{uuid.uuid4()}/resolve").status_code == 404


def test_investigation_export_markdown_json_and_error_cases(
    client: TestClient, db_session: Session, test_settings: Settings
) -> None:
    """Completed investigations export cleanly as Markdown/JSON; failed/missing/invalid format are rejected."""
    incident, entry = _seed_incident_with_logs(db_session)
    retriever = SemanticRetriever(
        settings=test_settings,
        embedder=DeterministicFakeEmbedder(),
        vector_store=QdrantStoreClient(settings=test_settings, client=QdrantClient(":memory:")),
    )
    valid_output = {
        "incident_summary": "DB timeout",
        "probable_root_cause": "Pool exhausted",
        "root_cause_explanation": "Repeated 5000ms timeouts.",
        "supporting_evidence": [{"entry_id": str(entry.id), "observation": "Timeout"}],
        "impact_assessment": "High",
        "recommended_resolution_steps": ["Inspect pg_stat_activity"],
        "preventive_measures": ["Enable pool_pre_ping"],
        "confidence_score": 0.88,
        "knowledge_sources_used": [],
    }
    client.app.dependency_overrides[get_investigation_service] = lambda: InvestigationService(  # type: ignore[attr-defined]
        db=db_session,
        settings=test_settings,
        ollama_client=FakeOllamaClient([valid_output]),  # type: ignore[arg-type]
        retriever=retriever,
    )
    inv_id = client.post(f"/api/v1/investigations/{incident.id}/run").json()["id"]

    md_resp = client.get(f"/api/v1/investigations/{inv_id}/export?format=markdown")
    assert md_resp.status_code == 200
    assert md_resp.headers["content-type"].startswith("text/markdown")
    assert f"investigation-{inv_id}.md" in md_resp.headers["content-disposition"]
    assert "Pool exhausted" in md_resp.text
    assert "Inspect pg_stat_activity" in md_resp.text

    json_resp = client.get(f"/api/v1/investigations/{inv_id}/export?format=json")
    assert json_resp.status_code == 200
    assert json_resp.headers["content-type"].startswith("application/json")
    exported = json.loads(json_resp.text)
    assert exported["investigation_id"] == inv_id
    assert exported["probable_root_cause"] == "Pool exhausted"
    assert exported["confidence_score"] == 0.88

    # Invalid export format -> 422
    assert client.get(f"/api/v1/investigations/{inv_id}/export?format=xml").status_code == 422
    # Missing investigation -> 404
    assert client.get(f"/api/v1/investigations/{uuid.uuid4()}/export?format=json").status_code == 404

    # Failed investigation cannot be exported -> 409
    client.app.dependency_overrides[get_investigation_service] = lambda: InvestigationService(  # type: ignore[attr-defined]
        db=db_session,
        settings=test_settings,
        ollama_client=FakeOllamaClient([ExternalServiceError("ollama", "Ollama down")]),  # type: ignore[arg-type]
        retriever=retriever,
    )
    fail_run = client.post(f"/api/v1/investigations/{incident.id}/run")
    assert fail_run.status_code == 502
    failed_id = fail_run.json()["error"]["details"]["investigation_id"]
    export_failed = client.get(f"/api/v1/investigations/{failed_id}/export?format=markdown")
    assert export_failed.status_code == 409
    assert export_failed.json()["error"]["code"] == "INVESTIGATION_NOT_COMPLETED"

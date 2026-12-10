"""Integration tests running the three synthetic evaluation scenarios."""

from fastapi.testclient import TestClient
from qdrant_client import QdrantClient
from sqlalchemy.orm import Session

from app.ai.evaluation import (
    DEFAULT_EVALUATION_SCENARIOS,
    EvaluationScenario,
    evaluate_investigation,
)
from app.ai.rag.qdrant_client import QdrantStoreClient
from app.ai.rag.retriever import SemanticRetriever
from app.api.v1.endpoints.investigations import get_investigation_service
from app.api.v1.endpoints.knowledge_base import get_knowledge_service
from app.core.config import Settings
from app.schemas.investigation import InvestigationRead
from app.services.investigation_service import InvestigationService
from app.services.knowledge_service import KnowledgeService
from tests.integration.test_investigations_api import FakeOllamaClient
from tests.integration.test_knowledge_base_api import DeterministicFakeEmbedder


class ScenarioAwareFakeEmbedder(DeterministicFakeEmbedder):
    """Lightweight keyword-bucket embedder separating the three evaluation scenarios."""

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            vec = [0.0] * self.dimension
            lowered = text.lower()
            if "pool" in lowered or "pg_stat_activity" in lowered:
                vec[0] = 1.0
            elif "stripe" in lowered or "circuit breaker" in lowered or "provider" in lowered:
                vec[1] = 1.0
            elif "redis" in lowered or "cascad" in lowered or "504" in lowered:
                vec[2] = 1.0
            else:
                vec[3] = 1.0
            vectors.append(vec)
        return vectors


def _scenario_llm_payload(
    scenario: EvaluationScenario, entry_ids: list[str], doc_id: str, filename: str
) -> dict:
    return {
        "incident_summary": f"Scenario {scenario.name} observed errors.",
        "probable_root_cause": scenario.expected_root_cause,
        "root_cause_explanation": f"Grounded analysis for {scenario.expected_root_cause}",
        "supporting_evidence": [
            {"entry_id": entry_ids[0], "observation": "Primary error signal observed."}
        ]
        if entry_ids
        else [],
        "impact_assessment": "Service degradation observed across affected endpoints.",
        "recommended_resolution_steps": [
            f"Verify {scenario.expected_recommendation_keywords[0]} and {scenario.expected_recommendation_keywords[1]} configuration."
        ],
        "preventive_measures": ["Add alerting and automated health thresholds."],
        "confidence_score": 0.84,
        "knowledge_sources_used": [
            {
                "document_id": doc_id,
                "filename": filename,
                "chunk_index": 0,
                "relevance_note": "Directly describes remediation for this failure mode.",
            }
        ],
    }


def test_evaluation_framework_across_three_synthetic_scenarios(
    client: TestClient, db_session: Session, test_settings: Settings
) -> None:
    """Exercise ingest -> detect -> RAG -> LangGraph -> deterministic evaluation on 3 scenarios."""
    embedder = ScenarioAwareFakeEmbedder()
    store = QdrantStoreClient(settings=test_settings, client=QdrantClient(":memory:"))
    retriever = SemanticRetriever(settings=test_settings, embedder=embedder, vector_store=store)

    client.app.dependency_overrides[get_knowledge_service] = lambda: KnowledgeService(  # type: ignore[attr-defined]
        db=db_session,
        settings=test_settings,
        embedder=embedder,
        vector_store=store,
    )

    reports = []
    for scenario in DEFAULT_EVALUATION_SCENARIOS:
        # 1. Ingest runbook
        assert scenario.runbook_filename and scenario.runbook_text
        kb_resp = client.post(
            "/api/v1/knowledge-base/upload",
            files={
                "file": (
                    scenario.runbook_filename,
                    scenario.runbook_text.encode("utf-8"),
                    "text/markdown",
                )
            },
        )
        assert kb_resp.status_code == 201
        kb_doc = kb_resp.json()

        # 2. Ingest logs and verify incident detection
        log_resp = client.post(
            "/api/v1/logs/upload",
            files={
                "file": (
                    scenario.log_filename,
                    "\n".join(scenario.log_lines).encode("utf-8"),
                    "text/plain",
                )
            },
        )
        assert log_resp.status_code == 201
        log_file_id = log_resp.json()["log_file"]["id"]
        entries_resp = client.get(f"/api/v1/logs/{log_file_id}?log_level=ERROR")
        entry_ids = [e["id"] for e in entries_resp.json()["entries"]]

        inc_resp = client.get("/api/v1/incidents?status=open&limit=5")
        matching = [
            inc
            for inc in inc_resp.json()["items"]
            if log_file_id in inc["evidence"].get("log_file_ids", [])
        ]
        assert matching, f"No incident created for scenario {scenario.name}"
        target_inc = matching[0]
        # Prefer actual incident evidence IDs when available
        inc_entry_ids = target_inc["evidence"].get("log_entry_ids", []) or entry_ids

        # 3. Run investigation with deterministic scripted LLM
        payload = _scenario_llm_payload(
            scenario, inc_entry_ids, kb_doc["id"], scenario.runbook_filename
        )
        client.app.dependency_overrides[get_investigation_service] = lambda p=payload: InvestigationService(  # type: ignore[attr-defined]
            db=db_session,
            settings=test_settings,
            ollama_client=FakeOllamaClient([p]),  # type: ignore[arg-type]
            retriever=retriever,
        )
        inv_resp = client.post(f"/api/v1/investigations/{target_inc['id']}/run")
        assert inv_resp.status_code == 200
        investigation = InvestigationRead.model_validate(inv_resp.json())

        # Resolve incident so next scenario with same category does not merge into it
        client.patch(f"/api/v1/incidents/{target_inc['id']}/resolve")

        report = evaluate_investigation(scenario, investigation)
        reports.append(report)
        assert report.evaluation_outcome == "pass", f"{scenario.name} failed: {report.automated_checks}"
        assert report.evidence_validation_passed is True
        assert report.citation_validation_passed is True

    assert len(reports) == 3

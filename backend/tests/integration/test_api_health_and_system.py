"""Integration tests for FastAPI initialization, health probes, and system status."""

from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.ai.llm.ollama_client import OllamaHealthResult
from app.ai.rag.qdrant_client import QdrantHealthResult


def test_health_live_returns_alive(client: TestClient) -> None:
    """Liveness probe returns HTTP 200 with service metadata."""
    response = client.get("/health/live")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "alive"
    assert body["service"] == "Sentinel AI"
    assert body["version"] == "0.1.0"


def test_health_ready_returns_ready_with_mocked_optional_services(client: TestClient) -> None:
    """Readiness probe checks real DB session and reports Qdrant/Ollama status."""
    qdrant_ok = QdrantHealthResult(
        reachable=True,
        latency_ms=3.2,
        collection_name="sentinel_knowledge_base",
        collection_exists=False,
        detail="Connected (0 collections)",
    )
    ollama_degraded = OllamaHealthResult(
        reachable=True,
        latency_ms=4.5,
        configured_model="llama3.2:3b",
        configured_model_available=False,
        available_models=[],
        detail="Connected; model 'llama3.2:3b' not pulled yet",
    )

    with (
        patch("app.services.system_service.QdrantStoreClient.check_health", return_value=qdrant_ok),
        patch(
            "app.services.system_service.OllamaClient.check_health",
            new=AsyncMock(return_value=ollama_degraded),
        ),
    ):
        response = client.get("/health/ready")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["database"]["status"] == "healthy"
    assert body["qdrant"]["status"] == "healthy"
    assert body["ollama"]["status"] == "degraded"


def test_health_ready_returns_503_when_database_fails(client: TestClient) -> None:
    """Readiness probe returns HTTP 503 if PostgreSQL connectivity fails."""
    qdrant_down = QdrantHealthResult(
        reachable=False,
        latency_ms=None,
        collection_name="sentinel_knowledge_base",
        collection_exists=False,
        detail="Qdrant unreachable",
    )
    ollama_down = OllamaHealthResult(
        reachable=False,
        latency_ms=None,
        configured_model="llama3.2:3b",
        configured_model_available=False,
        available_models=[],
        detail="Ollama unreachable",
    )

    with (
        patch(
            "app.services.system_service.check_database_connection",
            return_value=(False, None, "Database unavailable"),
        ),
        patch("app.services.system_service.QdrantStoreClient.check_health", return_value=qdrant_down),
        patch(
            "app.services.system_service.OllamaClient.check_health",
            new=AsyncMock(return_value=ollama_down),
        ),
    ):
        response = client.get("/health/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    assert body["database"]["status"] == "unreachable"


def test_system_status_endpoint_reports_configuration_and_dependencies(client: TestClient) -> None:
    """System status endpoint returns configured LLM/Qdrant metadata and live dependency states."""
    qdrant_ok = QdrantHealthResult(
        reachable=True,
        latency_ms=2.1,
        collection_name="sentinel_knowledge_base",
        collection_exists=True,
        detail="Connected (1 collections)",
    )
    ollama_ok = OllamaHealthResult(
        reachable=True,
        latency_ms=5.0,
        configured_model="llama3.2:3b",
        configured_model_available=True,
        available_models=["llama3.2:3b"],
        detail="Connected; model 'llama3.2:3b' ready",
    )

    with (
        patch("app.services.system_service.QdrantStoreClient.check_health", return_value=qdrant_ok),
        patch(
            "app.services.system_service.OllamaClient.check_health",
            new=AsyncMock(return_value=ollama_ok),
        ),
    ):
        response = client.get("/api/v1/system/status")

    assert response.status_code == 200
    body = response.json()
    assert body["overall_status"] == "healthy"
    assert body["llm"]["default_model"] == "llama3.2:3b"
    assert body["llm"]["configured_model_available"] is True
    assert body["vector_store"]["collection_exists"] is True


def test_unknown_api_v1_route_returns_404(client: TestClient) -> None:
    """All Milestone 1-4 routes are active; unknown resources return 404."""
    response = client.get("/api/v1/investigations/00000000-0000-0000-0000-000000000001")
    assert response.status_code == 404
    payload = response.json()
    assert payload["error"]["code"] == "NOT_FOUND"

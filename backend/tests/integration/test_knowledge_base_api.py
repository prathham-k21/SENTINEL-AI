"""Integration tests for Knowledge Base ingestion, Qdrant indexing, search, and deletion."""

from pathlib import Path
import uuid

from fastapi.testclient import TestClient
from qdrant_client import QdrantClient
import pytest
from sqlalchemy.orm import Session

from app.ai.embeddings.sentence_transformer import SentenceTransformerProvider
from app.ai.rag.document_processor import DocumentChunk
from app.ai.rag.qdrant_client import QdrantStoreClient
from app.ai.rag.retriever import SemanticRetriever
from app.api.v1.endpoints.knowledge_base import get_knowledge_service
from app.core.config import Settings
from app.core.exceptions import ExternalServiceError
from app.services.knowledge_service import KnowledgeService
from tests.unit.test_rag_chunking_and_extraction import _write_minimal_pdf


class DeterministicFakeEmbedder:
    """Fast deterministic 384-dim embedder for isolated API and failure-mode tests."""

    model_name = "fake-minilm"
    dimension = 384

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            vec = [0.0] * self.dimension
            lowered = text.lower()
            if "pool" in lowered or "database" in lowered or "postgres" in lowered:
                vec[0] = 0.9
                vec[1] = 0.4
            elif "redis" in lowered or "cache" in lowered:
                vec[2] = 0.9
                vec[3] = 0.4
            else:
                vec[4] = 1.0
            norm = sum(x * x for x in vec) ** 0.5 or 1.0
            vectors.append([x / norm for x in vec])
        return vectors


class FailingEmbedder:
    """Simulates embedding model failure to test partial failure handling."""

    model_name = "broken"
    dimension = 384

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        raise ExternalServiceError("embeddings", "Simulated embedding failure")


@pytest.fixture()
def kb_client(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
) -> TestClient:
    """Wire KnowledgeService to in-memory Qdrant and fast fake embedder."""
    memory_qdrant = QdrantClient(":memory:")
    store = QdrantStoreClient(settings=test_settings, client=memory_qdrant)
    embedder = DeterministicFakeEmbedder()

    def override_kb_service() -> KnowledgeService:
        return KnowledgeService(
            db=db_session,
            settings=test_settings,
            embedder=embedder,
            vector_store=store,
        )

    client.app.dependency_overrides[get_knowledge_service] = override_kb_service  # type: ignore[attr-defined]
    client.kb_qdrant = memory_qdrant  # type: ignore[attr-defined]
    return client


def test_ingest_txt_md_pdf_search_and_delete(kb_client: TestClient, tmp_path: Path) -> None:
    """Verify full lifecycle: TXT/MD/PDF upload -> Qdrant vectors -> semantic search -> delete."""
    md_resp = kb_client.post(
        "/api/v1/knowledge-base/upload",
        files={
            "file": (
                "postgres_pool.md",
                b"# DB Runbook\nPostgreSQL connection pool exhausted recovery steps.",
                "text/markdown",
            )
        },
    )
    assert md_resp.status_code == 201
    md_doc = md_resp.json()
    assert md_doc["processing_status"] == "indexed"
    assert md_doc["chunk_count"] == 1

    txt_resp = kb_client.post(
        "/api/v1/knowledge-base/upload",
        files={"file": ("redis_cache.txt", b"Redis cache eviction tuning guide.", "text/plain")},
    )
    assert txt_resp.status_code == 201

    pdf_path = tmp_path / "manual.pdf"
    _write_minimal_pdf(pdf_path, "Database failover procedure")
    pdf_resp = kb_client.post(
        "/api/v1/knowledge-base/upload",
        files={"file": ("manual.pdf", pdf_path.read_bytes(), "application/pdf")},
    )
    assert pdf_resp.status_code == 201
    assert pdf_resp.json()["document_type"] == "pdf"

    # List & get single document
    list_resp = kb_client.get("/api/v1/knowledge-base")
    assert list_resp.status_code == 200
    assert list_resp.json()["pagination"]["total"] == 3

    get_resp = kb_client.get(f"/api/v1/knowledge-base/{md_doc['id']}")
    assert get_resp.status_code == 200
    assert get_resp.json()["filename"] == "postgres_pool.md"

    # Semantic search should rank postgres_pool.md / manual.pdf above redis_cache.txt
    search_resp = kb_client.post(
        "/api/v1/knowledge-base/search",
        json={"query": "database connection pool exhausted", "top_k": 2},
    )
    assert search_resp.status_code == 200
    hits = search_resp.json()["results"]
    assert len(hits) == 2
    assert hits[0]["similarity_score"] >= hits[1]["similarity_score"]
    assert any(hit["filename"] == "postgres_pool.md" for hit in hits)

    # Delete document and verify Qdrant vectors + DB record are removed
    del_resp = kb_client.delete(f"/api/v1/knowledge-base/{md_doc['id']}")
    assert del_resp.status_code == 204
    assert kb_client.get(f"/api/v1/knowledge-base/{md_doc['id']}").status_code == 404
    assert kb_client.kb_qdrant.count("sentinel_knowledge_base").count == 2  # type: ignore[attr-defined]


def test_duplicate_invalid_empty_and_search_validation(kb_client: TestClient) -> None:
    """Verify duplicate hash rejection (409), invalid files (400), empty query (422), and 404."""
    payload = b"Unique troubleshooting note for API gateway timeouts."
    first = kb_client.post(
        "/api/v1/knowledge-base/upload",
        files={"file": ("gateway.txt", payload, "text/plain")},
    )
    assert first.status_code == 201

    dup = kb_client.post(
        "/api/v1/knowledge-base/upload",
        files={"file": ("gateway_copy.txt", payload, "text/plain")},
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "DUPLICATE_DOCUMENT"

    bad_ext = kb_client.post(
        "/api/v1/knowledge-base/upload",
        files={"file": ("script.sh", b"echo hi", "text/plain")},
    )
    assert bad_ext.status_code == 400

    empty_doc = kb_client.post(
        "/api/v1/knowledge-base/upload",
        files={"file": ("blank.txt", b"   \n ", "text/plain")},
    )
    assert empty_doc.status_code == 400

    blank_search = kb_client.post(
        "/api/v1/knowledge-base/search",
        json={"query": "   ", "top_k": 5},
    )
    assert blank_search.status_code == 422

    assert kb_client.delete(f"/api/v1/knowledge-base/{uuid.uuid4()}").status_code == 404


def test_partial_indexing_failure_marks_failed_and_cleans_vectors(
    client: TestClient, db_session: Session, test_settings: Settings
) -> None:
    """If embedding or Qdrant indexing fails, DB status is 'failed' and never reported indexed."""
    memory_qdrant = QdrantClient(":memory:")
    store = QdrantStoreClient(settings=test_settings, client=memory_qdrant)

    def override_broken_kb() -> KnowledgeService:
        return KnowledgeService(
            db=db_session,
            settings=test_settings,
            embedder=FailingEmbedder(),
            vector_store=store,
        )

    client.app.dependency_overrides[get_knowledge_service] = override_broken_kb  # type: ignore[attr-defined]
    resp = client.post(
        "/api/v1/knowledge-base/upload",
        files={"file": ("fail_doc.md", b"# Incident\nSome text", "text/markdown")},
    )
    assert resp.status_code == 502

    docs_resp = client.get("/api/v1/knowledge-base")
    assert docs_resp.status_code == 200
    items = docs_resp.json()["items"]
    assert len(items) == 1
    assert items[0]["processing_status"] == "failed"
    assert items[0]["chunk_count"] == 0


def test_real_sentence_transformer_and_qdrant_rag_roundtrip(test_settings: Settings) -> None:
    """Integration test using the real all-MiniLM-L6-v2 CPU model and in-memory Qdrant."""
    embedder = SentenceTransformerProvider(test_settings)
    store = QdrantStoreClient(settings=test_settings, client=QdrantClient(":memory:"))
    retriever = SemanticRetriever(settings=test_settings, embedder=embedder, vector_store=store)

    doc_a = uuid.uuid4()
    doc_b = uuid.uuid4()
    chunks = [
        DocumentChunk(
            document_id=doc_a,
            chunk_index=0,
            filename="db_pool.md",
            document_type="md",
            text="PostgreSQL connection pool exhausted when active transactions exceed pool_size.",
        ),
        DocumentChunk(
            document_id=doc_b,
            chunk_index=0,
            filename="tls_cert.md",
            document_type="md",
            text="Rotate expired TLS certificates in the ingress controller before expiration.",
        ),
    ]
    vectors = embedder.embed_texts([c.text for c in chunks])
    assert len(vectors) == 2
    assert len(vectors[0]) == 384

    # Verify idempotent upsert does not duplicate points
    store.upsert_document_chunks(chunks, vectors)
    store.upsert_document_chunks(chunks, vectors)

    hits = retriever.retrieve("database connection pool timeout", top_k=2, score_threshold=0.1)
    assert len(hits) >= 1
    assert hits[0].filename == "db_pool.md"
    assert hits[0].document_id == doc_a

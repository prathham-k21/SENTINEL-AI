"""Qdrant vector database wrapper for health checks, indexing, search, and deletion."""

from dataclasses import dataclass
import logging
import time
import uuid
from uuid import UUID

from qdrant_client import QdrantClient, models
from qdrant_client.http.exceptions import UnexpectedResponse

from app.ai.rag.document_processor import DocumentChunk
from app.core.config import Settings
from app.core.exceptions import ExternalServiceError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class QdrantHealthResult:
    """Result of probing the configured Qdrant instance."""

    reachable: bool
    latency_ms: float | None
    collection_name: str
    collection_exists: bool
    detail: str


@dataclass(frozen=True)
class RetrievedChunk:
    """Ranked semantic search hit returned from Qdrant."""

    document_id: UUID
    chunk_index: int
    filename: str
    document_type: str
    text: str
    score: float


def build_point_id(document_id: UUID, chunk_index: int) -> str:
    """Generate a deterministic UUIDv5 point ID for idempotent Qdrant upserts."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{document_id}:{chunk_index}"))


class QdrantStoreClient:
    """Configurable wrapper around qdrant-client for Sentinel AI knowledge vectors."""

    def __init__(self, settings: Settings, client: QdrantClient | None = None) -> None:
        self._host = settings.qdrant_host
        self._port = settings.qdrant_port
        self._collection_name = settings.qdrant_collection_name
        self._api_key = settings.qdrant_api_key or None
        self._vector_size = settings.embedding_dimension
        self._injected_client = client

    def _build_client(self) -> QdrantClient:
        if self._injected_client is not None:
            return self._injected_client
        return QdrantClient(
            host=self._host,
            port=self._port,
            api_key=self._api_key,
            timeout=10.0,
        )

    def check_health(self) -> QdrantHealthResult:
        """Verify Qdrant API connectivity and check configured collection presence."""
        start = time.perf_counter()
        try:
            client = self._build_client()
            collections = client.get_collections()
            latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
            names = {c.name for c in collections.collections}
            exists = self._collection_name in names
            return QdrantHealthResult(
                reachable=True,
                latency_ms=latency_ms,
                collection_name=self._collection_name,
                collection_exists=exists,
                detail=f"Connected ({len(names)} collections)",
            )
        except (UnexpectedResponse, OSError, Exception) as exc:
            logger.debug("Qdrant health probe failed: %s", type(exc).__name__)
            return QdrantHealthResult(
                reachable=False,
                latency_ms=None,
                collection_name=self._collection_name,
                collection_exists=False,
                detail=f"Qdrant unreachable ({type(exc).__name__})",
            )

    def ensure_collection(self) -> None:
        """Create the configured cosine collection if it does not already exist."""
        try:
            client = self._build_client()
            if client.collection_exists(self._collection_name):
                return
            client.create_collection(
                collection_name=self._collection_name,
                vectors_config=models.VectorParams(
                    size=self._vector_size,
                    distance=models.Distance.COSINE,
                ),
            )
            if self._injected_client is None:
                try:
                    client.create_payload_index(
                        collection_name=self._collection_name,
                        field_name="document_id",
                        field_schema=models.PayloadSchemaType.KEYWORD,
                    )
                except Exception:
                    pass
        except Exception as exc:
            logger.exception("Failed to ensure Qdrant collection '%s'", self._collection_name)
            raise ExternalServiceError(
                "qdrant", f"Failed to initialize Qdrant collection: {type(exc).__name__}"
            ) from exc

    def upsert_document_chunks(
        self, chunks: list[DocumentChunk], vectors: list[list[float]]
    ) -> int:
        """Upsert chunk embeddings and metadata payloads with deterministic point IDs."""
        if len(chunks) != len(vectors):
            raise ValueError("Chunks and vectors lengths must match.")
        if not chunks:
            return 0

        self.ensure_collection()
        points = [
            models.PointStruct(
                id=build_point_id(chunk.document_id, chunk.chunk_index),
                vector=vector,
                payload={
                    "document_id": str(chunk.document_id),
                    "chunk_index": chunk.chunk_index,
                    "chunk_id": f"{chunk.document_id}:{chunk.chunk_index}",
                    "filename": chunk.filename,
                    "document_type": chunk.document_type,
                    "text": chunk.text,
                },
            )
            for chunk, vector in zip(chunks, vectors, strict=True)
        ]

        try:
            client = self._build_client()
            client.upsert(collection_name=self._collection_name, points=points, wait=True)
            return len(points)
        except Exception as exc:
            logger.exception("Qdrant upsert failed for %s points", len(points))
            raise ExternalServiceError(
                "qdrant", f"Failed to index vectors in Qdrant: {type(exc).__name__}"
            ) from exc

    def delete_document_vectors(self, document_id: UUID) -> None:
        """Delete all Qdrant vector points associated with a KnowledgeDocument ID."""
        try:
            client = self._build_client()
            if not client.collection_exists(self._collection_name):
                return
            client.delete(
                collection_name=self._collection_name,
                points_selector=models.FilterSelector(
                    filter=models.Filter(
                        must=[
                            models.FieldCondition(
                                key="document_id",
                                match=models.MatchValue(value=str(document_id)),
                            )
                        ]
                    )
                ),
                wait=True,
            )
        except Exception as exc:
            logger.exception("Qdrant deletion failed for document %s", document_id)
            raise ExternalServiceError(
                "qdrant", f"Failed to delete vectors from Qdrant: {type(exc).__name__}"
            ) from exc

    def search(
        self,
        query_vector: list[float],
        top_k: int = 5,
        score_threshold: float = 0.2,
    ) -> list[RetrievedChunk]:
        """Search Qdrant using cosine similarity and return ranked chunk hits."""
        try:
            client = self._build_client()
            if not client.collection_exists(self._collection_name):
                return []
            response = client.query_points(
                collection_name=self._collection_name,
                query=query_vector,
                limit=top_k,
                score_threshold=score_threshold,
                with_payload=True,
            )
        except Exception as exc:
            logger.exception("Qdrant semantic search failed")
            raise ExternalServiceError(
                "qdrant", f"Vector search failed: {type(exc).__name__}"
            ) from exc

        results: list[RetrievedChunk] = []
        for point in response.points:
            payload = point.payload or {}
            doc_id_raw = payload.get("document_id")
            if not doc_id_raw:
                continue
            results.append(
                RetrievedChunk(
                    document_id=UUID(str(doc_id_raw)),
                    chunk_index=int(payload.get("chunk_index", 0)),
                    filename=str(payload.get("filename", "")),
                    document_type=str(payload.get("document_type", "")),
                    text=str(payload.get("text", "")),
                    score=round(float(point.score), 4),
                )
            )
        return results

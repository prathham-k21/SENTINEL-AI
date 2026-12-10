"""Reusable semantic retrieval service backed by local embeddings and Qdrant."""

from app.ai.embeddings.base import EmbeddingProvider
from app.ai.embeddings.sentence_transformer import SentenceTransformerProvider
from app.ai.rag.qdrant_client import QdrantStoreClient, RetrievedChunk
from app.core.config import Settings


class SemanticRetriever:
    """Embeds queries and retrieves ranked knowledge chunks from Qdrant."""

    def __init__(
        self,
        settings: Settings,
        embedder: EmbeddingProvider | None = None,
        vector_store: QdrantStoreClient | None = None,
    ) -> None:
        self._settings = settings
        self._embedder = embedder or SentenceTransformerProvider(settings)
        self._vector_store = vector_store or QdrantStoreClient(settings)

    def retrieve(
        self,
        query: str,
        top_k: int | None = None,
        score_threshold: float | None = None,
    ) -> list[RetrievedChunk]:
        """Embed a non-empty query string and return ranked Qdrant hits."""
        cleaned = query.strip()
        if not cleaned:
            raise ValueError("Search query must not be empty.")

        resolved_top_k = top_k if top_k is not None else self._settings.rag_default_top_k
        resolved_threshold = (
            score_threshold
            if score_threshold is not None
            else self._settings.rag_similarity_threshold
        )

        query_vector = self._embedder.embed_texts([cleaned])[0]
        return self._vector_store.search(
            query_vector=query_vector,
            top_k=resolved_top_k,
            score_threshold=resolved_threshold,
        )

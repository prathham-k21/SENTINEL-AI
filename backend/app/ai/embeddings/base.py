"""Module contract for CPU-compatible text embedding providers (Milestone 3)."""

from typing import Protocol


class EmbeddingProvider(Protocol):
    """Protocol for Sentence Transformer or compatible local embedding providers."""

    @property
    def model_name(self) -> str:
        """Identifier of the embedding model."""
        ...

    @property
    def dimension(self) -> int:
        """Vector dimensionality produced by the model."""
        ...

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generate dense vector embeddings for a batch of text chunks."""
        ...

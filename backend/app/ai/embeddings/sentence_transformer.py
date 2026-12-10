"""Lazy, CPU-compatible Sentence Transformers embedding provider."""

import logging
import threading
from typing import TYPE_CHECKING

from app.core.config import Settings
from app.core.exceptions import ExternalServiceError

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer

logger = logging.getLogger(__name__)

_MODEL_LOCK = threading.Lock()
_MODEL_CACHE: dict[str, "SentenceTransformer"] = {}


def _get_cached_model(model_name: str) -> "SentenceTransformer":
    """Load and cache SentenceTransformer once per process on CPU."""
    with _MODEL_LOCK:
        model = _MODEL_CACHE.get(model_name)
        if model is None:
            try:
                from sentence_transformers import SentenceTransformer

                logger.info("Loading embedding model '%s' on CPU", model_name)
                try:
                    model = SentenceTransformer(model_name, device="cpu", local_files_only=True)
                except Exception:
                    model = SentenceTransformer(model_name, device="cpu")
                _MODEL_CACHE[model_name] = model
            except Exception as exc:
                logger.exception("Failed to load embedding model '%s'", model_name)
                raise ExternalServiceError(
                    "embeddings",
                    f"Unable to load embedding model '{model_name}': {type(exc).__name__}",
                ) from exc
        return model


class SentenceTransformerProvider:
    """CPU-compatible embedding provider backed by sentence-transformers."""

    def __init__(self, settings: Settings) -> None:
        self._model_name = settings.embedding_model_name
        self._dimension = settings.embedding_dimension

    @property
    def model_name(self) -> str:
        """Configured Sentence Transformer model identifier."""
        return self._model_name

    @property
    def dimension(self) -> int:
        """Expected embedding vector dimensionality."""
        return self._dimension

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generate L2-normalized dense embeddings for a batch of strings."""
        if not texts:
            return []
        model = _get_cached_model(self._model_name)
        try:
            vectors = model.encode(
                texts,
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            )
            result = [[float(x) for x in row] for row in vectors]
        except Exception as exc:
            logger.exception("Embedding generation failed")
            raise ExternalServiceError(
                "embeddings", f"Embedding generation failed: {type(exc).__name__}"
            ) from exc

        if result and len(result[0]) != self._dimension:
            raise ExternalServiceError(
                "embeddings",
                f"Embedding dimension mismatch: expected {self._dimension}, got {len(result[0])}",
            )
        return result

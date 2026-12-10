"""Knowledge base ingestion, Qdrant vector lifecycle, and semantic retrieval service."""

import logging
from uuid import UUID

from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.ai.embeddings.base import EmbeddingProvider
from app.ai.embeddings.sentence_transformer import SentenceTransformerProvider
from app.ai.rag.document_processor import chunk_text, compute_sha256, extract_text
from app.ai.rag.qdrant_client import QdrantStoreClient
from app.ai.rag.retriever import SemanticRetriever
from app.core.config import Settings
from app.core.exceptions import (
    DuplicateDocumentError,
    FileValidationError,
    ResourceNotFoundError,
)
from app.core.security import resolve_safe_upload_path
from app.repositories.knowledge_repository import KnowledgeRepository
from app.schemas.common import PaginationMeta
from app.schemas.knowledge_base import (
    KnowledgeDocumentListResponse,
    KnowledgeDocumentRead,
    KnowledgeSearchHit,
    KnowledgeSearchRequest,
    KnowledgeSearchResponse,
)
from app.utils.file_validation import stream_upload_to_disk, validate_upload_metadata

logger = logging.getLogger(__name__)

_DISALLOWED_MIME_PREFIXES = ("image/", "video/", "audio/")
_DISALLOWED_MIME_TYPES = {
    "application/x-msdownload",
    "application/x-executable",
    "application/x-sh",
    "application/javascript",
    "application/zip",
}


class KnowledgeService:
    """Coordinates knowledge document ingestion, vector indexing, search, and deletion."""

    def __init__(
        self,
        db: Session,
        settings: Settings,
        repository: KnowledgeRepository | None = None,
        embedder: EmbeddingProvider | None = None,
        vector_store: QdrantStoreClient | None = None,
    ) -> None:
        self._db = db
        self._settings = settings
        self._repo = repository or KnowledgeRepository(db)
        self._embedder = embedder or SentenceTransformerProvider(settings)
        self._vector_store = vector_store or QdrantStoreClient(settings)
        self._retriever = SemanticRetriever(
            settings=settings,
            embedder=self._embedder,
            vector_store=self._vector_store,
        )

    async def upload_document(self, upload: UploadFile) -> KnowledgeDocumentRead:
        """Validate, deduplicate, extract, chunk, embed, and index a knowledge document."""
        content_type = (upload.content_type or "").split(";")[0].strip().lower()
        if content_type and (
            content_type.startswith(_DISALLOWED_MIME_PREFIXES)
            or content_type in _DISALLOWED_MIME_TYPES
        ):
            raise FileValidationError(
                f"MIME type '{content_type}' is not allowed for knowledge documents."
            )

        preliminary = validate_upload_metadata(
            filename=upload.filename,
            file_size=1,
            allowed_extensions=self._settings.allowed_kb_extensions,
            max_size_bytes=self._settings.max_upload_size_bytes,
        )

        self._settings.upload_dir.mkdir(parents=True, exist_ok=True)
        target_path = resolve_safe_upload_path(
            self._settings.upload_dir, preliminary.internal_filename
        )

        actual_size = await stream_upload_to_disk(
            upload, target_path, self._settings.max_upload_size_bytes
        )
        validated = validate_upload_metadata(
            filename=preliminary.original_filename,
            file_size=actual_size,
            allowed_extensions=self._settings.allowed_kb_extensions,
            max_size_bytes=self._settings.max_upload_size_bytes,
        )

        content_hash = compute_sha256(target_path)
        existing = self._repo.get_by_hash(content_hash)
        if existing is not None:
            if existing.processing_status != "failed":
                target_path.unlink(missing_ok=True)
                raise DuplicateDocumentError(content_hash=content_hash, existing_id=str(existing.id))
            # Allow clean retry of a previously failed ingestion.
            self._vector_store.delete_document_vectors(existing.id)
            self._repo.delete_document(existing)
            self._db.commit()

        try:
            text = extract_text(target_path, validated.extension)
        except Exception:
            target_path.unlink(missing_ok=True)
            raise

        doc = self._repo.create_document(
            filename=validated.original_filename,
            document_type=validated.extension,
            content_hash=content_hash,
            processing_status="processing",
        )
        self._db.commit()
        self._db.refresh(doc)

        try:
            chunks = chunk_text(
                text=text,
                document_id=doc.id,
                filename=doc.filename,
                document_type=doc.document_type,
                chunk_size_tokens=self._settings.rag_chunk_size_tokens,
                overlap_tokens=self._settings.rag_chunk_overlap_tokens,
            )
            if not chunks:
                raise FileValidationError("Document produced zero indexable chunks.")

            vectors = self._embedder.embed_texts([c.text for c in chunks])
            self._vector_store.upsert_document_chunks(chunks, vectors)

            self._repo.update_status(doc, processing_status="indexed", chunk_count=len(chunks))
            self._db.commit()
            self._db.refresh(doc)
        except Exception:
            # Clean up any partial Qdrant points and record failure explicitly in PostgreSQL.
            try:
                self._vector_store.delete_document_vectors(doc.id)
            except Exception:
                logger.warning("Cleanup of partial vectors failed for document %s", doc.id)
            self._db.rollback()
            failed_doc = self._repo.get_by_id(doc.id)
            if failed_doc is not None:
                self._repo.update_status(failed_doc, processing_status="failed", chunk_count=0)
                self._db.commit()
            raise

        return KnowledgeDocumentRead.model_validate(doc)

    def list_documents(self, limit: int = 50, offset: int = 0) -> KnowledgeDocumentListResponse:
        """List ingested knowledge base documents."""
        items, total = self._repo.list_documents(limit=limit, offset=offset)
        return KnowledgeDocumentListResponse(
            items=[KnowledgeDocumentRead.model_validate(item) for item in items],
            pagination=PaginationMeta(total=total, limit=limit, offset=offset),
        )

    def get_document(self, document_id: UUID) -> KnowledgeDocumentRead:
        """Fetch metadata for a single KnowledgeDocument."""
        doc = self._repo.get_by_id(document_id)
        if doc is None:
            raise ResourceNotFoundError("KnowledgeDocument", str(document_id))
        return KnowledgeDocumentRead.model_validate(doc)

    def delete_document(self, document_id: UUID) -> None:
        """Delete document vectors from Qdrant first, then remove metadata from PostgreSQL."""
        doc = self._repo.get_by_id(document_id)
        if doc is None:
            raise ResourceNotFoundError("KnowledgeDocument", str(document_id))

        self._vector_store.delete_document_vectors(document_id)
        self._repo.delete_document(doc)
        self._db.commit()

    def search_documents(self, request: KnowledgeSearchRequest) -> KnowledgeSearchResponse:
        """Run semantic similarity search across indexed knowledge document chunks."""
        hits = self._retriever.retrieve(query=request.query, top_k=request.top_k)
        return KnowledgeSearchResponse(
            query=request.query,
            top_k=request.top_k,
            results=[
                KnowledgeSearchHit(
                    document_id=hit.document_id,
                    filename=hit.filename,
                    document_type=hit.document_type,
                    chunk_index=hit.chunk_index,
                    chunk_text=hit.text,
                    similarity_score=hit.score,
                )
                for hit in hits
            ],
        )

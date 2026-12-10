"""Data access repository for KnowledgeDocument metadata."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models.knowledge_document import KnowledgeDocument


class KnowledgeRepository:
    """Encapsulates persistence queries for knowledge base document records."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def get_by_id(self, document_id: UUID) -> KnowledgeDocument | None:
        """Fetch a KnowledgeDocument by UUID."""
        return self._db.get(KnowledgeDocument, document_id)

    def get_by_hash(self, content_hash: str) -> KnowledgeDocument | None:
        """Fetch a KnowledgeDocument matching an exact SHA-256 content hash."""
        return self._db.scalars(
            select(KnowledgeDocument).where(KnowledgeDocument.content_hash == content_hash)
        ).first()

    def list_documents(
        self, limit: int = 50, offset: int = 0
    ) -> tuple[list[KnowledgeDocument], int]:
        """Return paginated KnowledgeDocument rows ordered by creation time descending."""
        total = self._db.scalar(select(func.count()).select_from(KnowledgeDocument)) or 0
        stmt = (
            select(KnowledgeDocument)
            .order_by(KnowledgeDocument.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self._db.scalars(stmt).all()), int(total)

    def create_document(
        self,
        filename: str,
        document_type: str,
        content_hash: str,
        processing_status: str = "processing",
    ) -> KnowledgeDocument:
        """Create and flush a KnowledgeDocument metadata row."""
        doc = KnowledgeDocument(
            filename=filename,
            document_type=document_type,
            content_hash=content_hash,
            processing_status=processing_status,
            chunk_count=0,
        )
        self._db.add(doc)
        self._db.flush()
        return doc

    def update_status(
        self, doc: KnowledgeDocument, processing_status: str, chunk_count: int = 0
    ) -> KnowledgeDocument:
        """Update document processing status and indexed chunk count."""
        doc.processing_status = processing_status
        doc.chunk_count = chunk_count
        self._db.flush()
        return doc

    def delete_document(self, doc: KnowledgeDocument) -> None:
        """Delete a KnowledgeDocument record from PostgreSQL."""
        self._db.delete(doc)
        self._db.flush()

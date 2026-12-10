"""Pydantic schemas for KnowledgeDocument ingestion and semantic retrieval."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import PaginationMeta


class KnowledgeDocumentRead(BaseModel):
    """Serialized KnowledgeDocument metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    filename: str
    document_type: str
    content_hash: str
    processing_status: str
    chunk_count: int
    created_at: datetime
    updated_at: datetime


class KnowledgeDocumentListResponse(BaseModel):
    """Paginated list of knowledge base documents."""

    items: list[KnowledgeDocumentRead]
    pagination: PaginationMeta


class KnowledgeSearchRequest(BaseModel):
    """Semantic search query against indexed knowledge documents."""

    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=50)

    @field_validator("query")
    @classmethod
    def validate_non_blank_query(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Search query must not be blank.")
        return cleaned


class KnowledgeSearchHit(BaseModel):
    """Ranked semantic retrieval match with source document metadata."""

    document_id: UUID
    filename: str
    document_type: str
    chunk_index: int
    chunk_text: str
    similarity_score: float


class KnowledgeSearchResponse(BaseModel):
    """Response returned by POST /api/v1/knowledge-base/search."""

    query: str
    top_k: int
    results: list[KnowledgeSearchHit]

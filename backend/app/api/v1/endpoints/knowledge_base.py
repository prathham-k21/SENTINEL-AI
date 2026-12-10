"""Knowledge base document ingestion, listing, deletion, and semantic search endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.schemas.common import ErrorResponse
from app.schemas.knowledge_base import (
    KnowledgeDocumentListResponse,
    KnowledgeDocumentRead,
    KnowledgeSearchRequest,
    KnowledgeSearchResponse,
)
from app.services.knowledge_service import KnowledgeService

router = APIRouter(prefix="/knowledge-base", tags=["Knowledge Base"])


def get_knowledge_service(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> KnowledgeService:
    """Dependency injector for KnowledgeService."""
    return KnowledgeService(db=db, settings=settings)


@router.post(
    "/upload",
    response_model=KnowledgeDocumentRead,
    status_code=status.HTTP_201_CREATED,
    responses={
        status.HTTP_400_BAD_REQUEST: {"model": ErrorResponse},
        status.HTTP_409_CONFLICT: {"model": ErrorResponse},
        status.HTTP_502_BAD_GATEWAY: {"model": ErrorResponse},
    },
    summary="Upload and index a knowledge base document",
)
async def upload_knowledge_document(
    file: UploadFile = File(...),
    service: KnowledgeService = Depends(get_knowledge_service),
) -> KnowledgeDocumentRead:
    """Validate, extract, chunk, embed, and index an operational document (.txt, .md, .pdf)."""
    return await service.upload_document(file)


@router.get(
    "",
    response_model=KnowledgeDocumentListResponse,
    summary="List knowledge base documents",
)
async def list_knowledge_documents(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    service: KnowledgeService = Depends(get_knowledge_service),
) -> KnowledgeDocumentListResponse:
    """List ingested runbooks and documentation metadata."""
    return service.list_documents(limit=limit, offset=offset)


@router.get(
    "/{document_id}",
    response_model=KnowledgeDocumentRead,
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
    summary="Get knowledge base document metadata",
)
async def get_knowledge_document(
    document_id: UUID,
    service: KnowledgeService = Depends(get_knowledge_service),
) -> KnowledgeDocumentRead:
    """Retrieve metadata and indexing status for a single knowledge document."""
    return service.get_document(document_id=document_id)


@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
        status.HTTP_502_BAD_GATEWAY: {"model": ErrorResponse},
    },
    summary="Delete knowledge base document",
)
async def delete_knowledge_document(
    document_id: UUID,
    service: KnowledgeService = Depends(get_knowledge_service),
) -> None:
    """Delete a knowledge document and its Qdrant vector chunks."""
    service.delete_document(document_id=document_id)


@router.post(
    "/search",
    response_model=KnowledgeSearchResponse,
    responses={status.HTTP_502_BAD_GATEWAY: {"model": ErrorResponse}},
    summary="Semantic search across knowledge base",
)
async def search_knowledge_base(
    payload: KnowledgeSearchRequest,
    service: KnowledgeService = Depends(get_knowledge_service),
) -> KnowledgeSearchResponse:
    """Embed the query and retrieve ranked knowledge chunks from Qdrant."""
    return service.search_documents(payload)

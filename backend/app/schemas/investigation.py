"""Pydantic schemas for Investigation API contracts and LLM structured output validation."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import PaginationMeta


class SupportingEvidenceItem(BaseModel):
    """Evidence citation grounded in an observed log entry."""

    entry_id: str | None = None
    observation: str = Field(min_length=1)

    @field_validator("entry_id", mode="before")
    @classmethod
    def normalize_empty_entry_id(cls, value: object) -> str | None:
        if value is None:
            return None
        text = str(value).strip()
        if not text or text.lower() in {"none", "null", "n/a"}:
            return None
        return text


class KnowledgeSourceCitation(BaseModel):
    """Reference to a retrieved Qdrant knowledge chunk."""

    document_id: str = Field(min_length=1)
    filename: str = Field(min_length=1)
    chunk_index: int = Field(ge=0)
    relevance_note: str = Field(default="")


class InvestigationLLMOutput(BaseModel):
    """Strict structured output contract validated in LangGraph Node 4."""

    incident_summary: str = Field(min_length=1)
    probable_root_cause: str = Field(min_length=1)
    root_cause_explanation: str = Field(min_length=1)
    supporting_evidence: list[SupportingEvidenceItem] = Field(default_factory=list)
    impact_assessment: str = Field(min_length=1)
    recommended_resolution_steps: list[str] = Field(min_length=1)
    preventive_measures: list[str] = Field(default_factory=list)
    confidence_score: float = Field(ge=0.0, le=1.0)
    knowledge_sources_used: list[KnowledgeSourceCitation] = Field(default_factory=list)

    @field_validator("incident_summary", "probable_root_cause", "root_cause_explanation", "impact_assessment")
    @classmethod
    def reject_blank_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must not be blank.")
        return cleaned

    @field_validator("recommended_resolution_steps", "preventive_measures")
    @classmethod
    def clean_string_list(cls, items: list[str]) -> list[str]:
        cleaned = [item.strip() for item in items if item and item.strip()]
        return cleaned


class InvestigationRunRequest(BaseModel):
    """Optional parameters for triggering an incident investigation."""

    model_name: str | None = Field(
        default=None,
        description="Optional Ollama model override; defaults to OLLAMA_DEFAULT_MODEL.",
    )
    include_rag: bool = Field(
        default=True,
        description="Whether to retrieve relevant knowledge base chunks from Qdrant.",
    )


class InvestigationRead(BaseModel):
    """Serialized Investigation report and execution trace."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    incident_id: UUID
    status: str
    probable_root_cause: str | None = None
    explanation: str | None = None
    recommendations: list[Any] = Field(default_factory=list)
    evidence: dict[str, Any] = Field(default_factory=dict)
    model_name: str | None = None
    execution_metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    completed_at: datetime | None = None


class InvestigationListResponse(BaseModel):
    """Paginated list of investigations."""

    items: list[InvestigationRead]
    pagination: PaginationMeta

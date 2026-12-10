"""Pydantic schemas for LogFile and LogEntry API contracts."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import PaginationMeta


class LogFileRead(BaseModel):
    """Serialized LogFile metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    filename: str
    original_filename: str
    file_type: str
    file_size: int
    total_entries: int
    processing_status: str
    uploaded_at: datetime
    processed_at: datetime | None = None


class LogEntryRead(BaseModel):
    """Serialized normalized LogEntry record."""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: UUID
    log_file_id: UUID
    timestamp: datetime | None = None
    service_name: str | None = None
    log_level: str | None = None
    message: str
    source: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict, validation_alias="entry_metadata")
    created_at: datetime


class ParsingErrorDetail(BaseModel):
    """Details of a malformed record encountered during ingestion."""

    line_number: int
    error: str
    raw_preview: str


class LogUploadSummary(BaseModel):
    """Processing and detection summary returned after log ingestion."""

    total_records: int
    parsed_entries: int
    skipped_records: int
    parsing_errors: list[ParsingErrorDetail] = Field(default_factory=list)
    incidents_detected: int
    incidents_updated: int


class LogUploadResponse(BaseModel):
    """Response returned from POST /api/v1/logs/upload."""

    log_file: LogFileRead
    processing_summary: LogUploadSummary


class LogFileListResponse(BaseModel):
    """Paginated list of uploaded log files."""

    items: list[LogFileRead]
    pagination: PaginationMeta
    total_entries_across_files: int = 0


class LogFileDetailResponse(BaseModel):
    """Detailed LogFile view with parsed LogEntry items and filter facets."""

    log_file: LogFileRead
    entries: list[LogEntryRead]
    pagination: PaginationMeta
    available_services: list[str] = Field(default_factory=list)
    available_levels: list[str] = Field(default_factory=list)

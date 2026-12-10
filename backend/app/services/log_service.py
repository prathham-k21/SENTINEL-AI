"""Log ingestion, parsing, normalization, detection, and query service."""

import logging
from pathlib import Path
from uuid import UUID

from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import FileValidationError, ResourceNotFoundError
from app.core.security import resolve_safe_upload_path
from app.db.models.log_entry import LogEntry
from app.detection.anomaly_detector import StatisticalAnomalyDetector
from app.detection.classifier import RuleBasedIncidentClassifier
from app.detection.normalizer import LogNormalizer
from app.detection.parser import StreamingLogParser
from app.repositories.incident_repository import IncidentRepository
from app.repositories.log_repository import LogRepository
from app.schemas.common import PaginationMeta
from app.schemas.log import (
    LogEntryRead,
    LogFileDetailResponse,
    LogFileListResponse,
    LogFileRead,
    LogUploadResponse,
    LogUploadSummary,
    ParsingErrorDetail,
)
from app.utils.file_validation import validate_upload_metadata
from app.utils.timestamps import utc_now

logger = logging.getLogger(__name__)

_CHUNK_SIZE = 64 * 1024
_BATCH_SIZE = 500
_MAX_REPORTED_ERRORS = 25
_DISALLOWED_MIME_PREFIXES = ("image/", "video/", "audio/")
_DISALLOWED_MIME_TYPES = {
    "application/x-msdownload",
    "application/x-executable",
    "application/x-sh",
    "application/javascript",
    "application/pdf",
    "application/zip",
}


class LogService:
    """Coordinates log file validation, streaming ingestion, anomaly detection, and queries."""

    def __init__(
        self,
        db: Session,
        settings: Settings,
        log_repo: LogRepository | None = None,
        incident_repo: IncidentRepository | None = None,
    ) -> None:
        self._db = db
        self._settings = settings
        self._log_repo = log_repo or LogRepository(db)
        self._incident_repo = incident_repo or IncidentRepository(db)
        self._parser = StreamingLogParser()
        self._normalizer = LogNormalizer()
        self._detector = StatisticalAnomalyDetector()
        self._classifier = RuleBasedIncidentClassifier()

    async def upload_log_file(self, upload: UploadFile) -> LogUploadResponse:
        """Validate, stream to disk, parse incrementally, persist entries, and detect incidents."""
        content_type = (upload.content_type or "").split(";")[0].strip().lower()
        if content_type and (
            content_type.startswith(_DISALLOWED_MIME_PREFIXES)
            or content_type in _DISALLOWED_MIME_TYPES
        ):
            raise FileValidationError(
                f"MIME type '{content_type}' is not allowed for log uploads."
            )

        # Validate extension and sanitized filename before streaming payload.
        preliminary = validate_upload_metadata(
            filename=upload.filename,
            file_size=1,
            allowed_extensions=self._settings.allowed_log_extensions,
            max_size_bytes=self._settings.max_upload_size_bytes,
        )

        self._settings.upload_dir.mkdir(parents=True, exist_ok=True)
        target_path = resolve_safe_upload_path(
            self._settings.upload_dir, preliminary.internal_filename
        )

        actual_size = await self._stream_to_disk(upload, target_path)
        validated = validate_upload_metadata(
            filename=preliminary.original_filename,
            file_size=actual_size,
            allowed_extensions=self._settings.allowed_log_extensions,
            max_size_bytes=self._settings.max_upload_size_bytes,
        )

        log_file = self._log_repo.create_file(
            filename=preliminary.internal_filename,
            original_filename=validated.original_filename,
            file_type=validated.extension,
            file_size=validated.file_size,
            processing_status="processing",
        )

        total_records = 0
        parsed_entries = 0
        skipped_records = 0
        parsing_errors: list[ParsingErrorDetail] = []
        batch: list[LogEntry] = []

        try:
            for raw in self._parser.iter_parse_file(target_path, validated.extension):
                total_records += 1
                if raw.parse_error:
                    skipped_records += 1
                    if len(parsing_errors) < _MAX_REPORTED_ERRORS:
                        parsing_errors.append(
                            ParsingErrorDetail(
                                line_number=raw.line_number,
                                error=raw.parse_error,
                                raw_preview=raw.raw_line[:200],
                            )
                        )
                    continue

                normalized = self._normalizer.normalize(raw)
                batch.append(
                    LogEntry(
                        log_file_id=log_file.id,
                        timestamp=normalized.timestamp,
                        service_name=normalized.service_name,
                        log_level=normalized.log_level,
                        message=normalized.message,
                        source=normalized.source,
                        entry_metadata=normalized.metadata,
                    )
                )
                parsed_entries += 1

                if len(batch) >= _BATCH_SIZE:
                    self._log_repo.add_entries(batch)
                    batch.clear()

            if batch:
                self._log_repo.add_entries(batch)
                batch.clear()

            if parsed_entries == 0 and skipped_records > 0:
                status_str = "failed"
            elif skipped_records > 0:
                status_str = "completed_with_errors"
            else:
                status_str = "completed"

            self._log_repo.finalize_file(
                log_file=log_file,
                total_entries=parsed_entries,
                processing_status=status_str,
                processed_at=utc_now(),
            )

            persisted_entries = self._log_repo.get_all_entries_for_file(log_file.id)
            signals = self._detector.detect_from_entries(persisted_entries)
            classified = self._classifier.classify(signals, log_file_id=log_file.id)

            incidents_detected = 0
            incidents_updated = 0
            for candidate in classified:
                _, is_new = self._incident_repo.create_or_merge(candidate)
                if is_new:
                    incidents_detected += 1
                else:
                    incidents_updated += 1

            self._db.commit()
            self._db.refresh(log_file)
        except Exception:
            self._db.rollback()
            logger.exception("Log processing failed for file %s", preliminary.internal_filename)
            raise

        return LogUploadResponse(
            log_file=LogFileRead.model_validate(log_file),
            processing_summary=LogUploadSummary(
                total_records=total_records,
                parsed_entries=parsed_entries,
                skipped_records=skipped_records,
                parsing_errors=parsing_errors,
                incidents_detected=incidents_detected,
                incidents_updated=incidents_updated,
            ),
        )

    async def _stream_to_disk(self, upload: UploadFile, target_path: Path) -> int:
        """Write UploadFile in bounded chunks and enforce max upload size without buffering."""
        total_bytes = 0
        max_bytes = self._settings.max_upload_size_bytes
        try:
            with target_path.open("wb") as out_file:
                while chunk := await upload.read(_CHUNK_SIZE):
                    total_bytes += len(chunk)
                    if total_bytes > max_bytes:
                        raise FileValidationError(
                            f"Uploaded file exceeds maximum allowed size of {max_bytes} bytes.",
                            details={"max_size_bytes": max_bytes},
                        )
                    out_file.write(chunk)
        except Exception:
            target_path.unlink(missing_ok=True)
            raise

        if total_bytes == 0:
            target_path.unlink(missing_ok=True)
            raise FileValidationError("Uploaded file must not be empty.")
        return total_bytes

    def list_log_files(
        self, limit: int = 50, offset: int = 0, status_filter: str | None = None
    ) -> LogFileListResponse:
        """List uploaded log files with pagination and total entry metrics."""
        items, total, total_entries_sum = self._log_repo.list_files(
            limit=limit, offset=offset, status_filter=status_filter
        )
        return LogFileListResponse(
            items=[LogFileRead.model_validate(item) for item in items],
            pagination=PaginationMeta(total=total, limit=limit, offset=offset),
            total_entries_across_files=total_entries_sum,
        )

    def get_log_file_detail(
        self,
        log_file_id: UUID,
        limit: int = 100,
        offset: int = 0,
        log_level: str | None = None,
        service_name: str | None = None,
    ) -> LogFileDetailResponse:
        """Fetch a log file, its filtered normalized entries, and filter facets."""
        log_file = self._log_repo.get_file_by_id(log_file_id)
        if log_file is None:
            raise ResourceNotFoundError("LogFile", str(log_file_id))

        normalized_level = log_level.upper().strip() if log_level else None
        normalized_service = service_name.strip() if service_name else None

        entries, total = self._log_repo.list_entries_for_file(
            log_file_id=log_file_id,
            limit=limit,
            offset=offset,
            log_level=normalized_level,
            service_name=normalized_service,
        )
        available_services, available_levels = self._log_repo.get_file_filter_options(log_file_id)

        return LogFileDetailResponse(
            log_file=LogFileRead.model_validate(log_file),
            entries=[LogEntryRead.model_validate(entry) for entry in entries],
            pagination=PaginationMeta(total=total, limit=limit, offset=offset),
            available_services=available_services,
            available_levels=available_levels,
        )

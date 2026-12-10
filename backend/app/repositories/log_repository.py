"""Data access repository for LogFile and LogEntry models."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models.log_entry import LogEntry
from app.db.models.log_file import LogFile


class LogRepository:
    """Encapsulates persistence queries for uploaded log files and normalized entries."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def create_file(
        self,
        filename: str,
        original_filename: str,
        file_type: str,
        file_size: int,
        processing_status: str = "processing",
    ) -> LogFile:
        """Create and flush a new LogFile record."""
        log_file = LogFile(
            filename=filename,
            original_filename=original_filename,
            file_type=file_type,
            file_size=file_size,
            total_entries=0,
            processing_status=processing_status,
        )
        self._db.add(log_file)
        self._db.flush()
        return log_file

    def add_entries(self, entries: list[LogEntry]) -> None:
        """Persist a batch of normalized LogEntry rows."""
        if entries:
            self._db.add_all(entries)
            self._db.flush()

    def finalize_file(
        self,
        log_file: LogFile,
        total_entries: int,
        processing_status: str,
        processed_at: datetime,
    ) -> LogFile:
        """Update final entry count, status, and completion timestamp on LogFile."""
        log_file.total_entries = total_entries
        log_file.processing_status = processing_status
        log_file.processed_at = processed_at
        self._db.flush()
        return log_file

    def get_file_by_id(self, log_file_id: UUID) -> LogFile | None:
        """Fetch a single LogFile by UUID."""
        return self._db.get(LogFile, log_file_id)

    def list_files(
        self,
        limit: int = 50,
        offset: int = 0,
        status_filter: str | None = None,
    ) -> tuple[list[LogFile], int, int]:
        """Return paginated LogFile records, total matching count, and total entries sum."""
        count_stmt = select(func.count()).select_from(LogFile)
        stmt = select(LogFile)

        if status_filter:
            count_stmt = count_stmt.where(LogFile.processing_status == status_filter)
            stmt = stmt.where(LogFile.processing_status == status_filter)

        total = self._db.scalar(count_stmt) or 0
        total_entries_sum = self._db.scalar(select(func.coalesce(func.sum(LogFile.total_entries), 0))) or 0

        stmt = stmt.order_by(LogFile.uploaded_at.desc()).limit(limit).offset(offset)
        items = list(self._db.scalars(stmt).all())
        return items, int(total), int(total_entries_sum)

    def list_entries_for_file(
        self,
        log_file_id: UUID,
        limit: int = 100,
        offset: int = 0,
        log_level: str | None = None,
        service_name: str | None = None,
    ) -> tuple[list[LogEntry], int]:
        """Return filtered, paginated LogEntry rows belonging to a given LogFile."""
        count_stmt = (
            select(func.count())
            .select_from(LogEntry)
            .where(LogEntry.log_file_id == log_file_id)
        )
        stmt = select(LogEntry).where(LogEntry.log_file_id == log_file_id)

        if log_level:
            count_stmt = count_stmt.where(LogEntry.log_level == log_level)
            stmt = stmt.where(LogEntry.log_level == log_level)
        if service_name:
            count_stmt = count_stmt.where(LogEntry.service_name == service_name)
            stmt = stmt.where(LogEntry.service_name == service_name)

        total = self._db.scalar(count_stmt) or 0
        stmt = (
            stmt.order_by(LogEntry.timestamp.asc().nullslast(), LogEntry.created_at.asc())
            .limit(limit)
            .offset(offset)
        )
        items = list(self._db.scalars(stmt).all())
        return items, int(total)

    def get_all_entries_for_file(self, log_file_id: UUID) -> list[LogEntry]:
        """Fetch all LogEntry rows for a file for statistical anomaly detection."""
        stmt = (
            select(LogEntry)
            .where(LogEntry.log_file_id == log_file_id)
            .order_by(LogEntry.timestamp.asc().nullslast(), LogEntry.created_at.asc())
        )
        return list(self._db.scalars(stmt).all())

    def get_file_filter_options(self, log_file_id: UUID) -> tuple[list[str], list[str]]:
        """Return distinct service names and log levels present in a LogFile."""
        services = list(
            self._db.scalars(
                select(LogEntry.service_name)
                .where(LogEntry.log_file_id == log_file_id, LogEntry.service_name.is_not(None))
                .distinct()
                .order_by(LogEntry.service_name.asc())
            ).all()
        )
        levels = list(
            self._db.scalars(
                select(LogEntry.log_level)
                .where(LogEntry.log_file_id == log_file_id, LogEntry.log_level.is_not(None))
                .distinct()
                .order_by(LogEntry.log_level.asc())
            ).all()
        )
        return [s for s in services if s], [lvl for lvl in levels if lvl]

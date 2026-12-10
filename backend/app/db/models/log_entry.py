"""LogEntry ORM model representing a normalized log record."""

from datetime import datetime
from typing import TYPE_CHECKING, Any
import uuid

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, JSONBType

if TYPE_CHECKING:
    from app.db.models.log_file import LogFile


class LogEntry(Base):
    """Normalized log entry parsed from an uploaded LogFile."""

    __tablename__ = "log_entries"
    __table_args__ = (
        Index("ix_log_entries_service_level_ts", "service_name", "log_level", "timestamp"),
        Index("ix_log_entries_file_ts", "log_file_id", "timestamp"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    log_file_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("log_files.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    timestamp: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    service_name: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    log_level: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Mapped to DB column "metadata" while avoiding collision with DeclarativeBase.metadata.
    entry_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONBType, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    log_file: Mapped["LogFile"] = relationship(back_populates="entries")

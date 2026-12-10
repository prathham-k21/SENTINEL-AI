"""Initial Sentinel AI schema.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-10 00:00:00+00:00
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

jsonb_type = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "log_files",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("file_type", sa.String(length=32), nullable=False),
        sa.Column("file_size", sa.BigInteger(), nullable=False),
        sa.Column("total_entries", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("processing_status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column(
            "uploaded_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_log_files")),
        sa.UniqueConstraint("filename", name=op.f("uq_log_files_filename")),
    )
    op.create_index(
        op.f("ix_log_files_processing_status"),
        "log_files",
        ["processing_status"],
        unique=False,
    )

    op.create_table(
        "incidents",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("severity", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="open"),
        sa.Column("category", sa.String(length=64), nullable=True),
        sa.Column("source_service", sa.String(length=128), nullable=True),
        sa.Column("first_detected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_detected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("occurrence_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("confidence_score", sa.Float(), nullable=True),
        sa.Column("evidence", jsonb_type, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_incidents")),
    )
    op.create_index(op.f("ix_incidents_category"), "incidents", ["category"], unique=False)
    op.create_index(
        op.f("ix_incidents_first_detected_at"), "incidents", ["first_detected_at"], unique=False
    )
    op.create_index(op.f("ix_incidents_severity"), "incidents", ["severity"], unique=False)
    op.create_index(
        op.f("ix_incidents_source_service"), "incidents", ["source_service"], unique=False
    )
    op.create_index(op.f("ix_incidents_status"), "incidents", ["status"], unique=False)

    op.create_table(
        "knowledge_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("document_type", sa.String(length=32), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("processing_status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("chunk_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_knowledge_documents")),
        sa.UniqueConstraint("content_hash", name=op.f("uq_knowledge_documents_content_hash")),
    )
    op.create_index(
        op.f("ix_knowledge_documents_processing_status"),
        "knowledge_documents",
        ["processing_status"],
        unique=False,
    )

    op.create_table(
        "log_entries",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("log_file_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=True),
        sa.Column("service_name", sa.String(length=128), nullable=True),
        sa.Column("log_level", sa.String(length=32), nullable=True),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("source", sa.String(length=255), nullable=True),
        sa.Column("metadata", jsonb_type, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["log_file_id"],
            ["log_files.id"],
            name=op.f("fk_log_entries_log_file_id_log_files"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_log_entries")),
    )
    op.create_index(op.f("ix_log_entries_log_file_id"), "log_entries", ["log_file_id"], unique=False)
    op.create_index(op.f("ix_log_entries_log_level"), "log_entries", ["log_level"], unique=False)
    op.create_index(op.f("ix_log_entries_service_name"), "log_entries", ["service_name"], unique=False)
    op.create_index(op.f("ix_log_entries_timestamp"), "log_entries", ["timestamp"], unique=False)
    op.create_index(
        "ix_log_entries_service_level_ts",
        "log_entries",
        ["service_name", "log_level", "timestamp"],
        unique=False,
    )
    op.create_index(
        "ix_log_entries_file_ts",
        "log_entries",
        ["log_file_id", "timestamp"],
        unique=False,
    )

    op.create_table(
        "investigations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("incident_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("probable_root_cause", sa.Text(), nullable=True),
        sa.Column("explanation", sa.Text(), nullable=True),
        sa.Column("recommendations", jsonb_type, nullable=False),
        sa.Column("evidence", jsonb_type, nullable=False),
        sa.Column("model_name", sa.String(length=128), nullable=True),
        sa.Column("execution_metadata", jsonb_type, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["incident_id"],
            ["incidents.id"],
            name=op.f("fk_investigations_incident_id_incidents"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_investigations")),
    )
    op.create_index(
        op.f("ix_investigations_incident_id"), "investigations", ["incident_id"], unique=False
    )
    op.create_index(op.f("ix_investigations_status"), "investigations", ["status"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_investigations_status"), table_name="investigations")
    op.drop_index(op.f("ix_investigations_incident_id"), table_name="investigations")
    op.drop_table("investigations")

    op.drop_index("ix_log_entries_file_ts", table_name="log_entries")
    op.drop_index("ix_log_entries_service_level_ts", table_name="log_entries")
    op.drop_index(op.f("ix_log_entries_timestamp"), table_name="log_entries")
    op.drop_index(op.f("ix_log_entries_service_name"), table_name="log_entries")
    op.drop_index(op.f("ix_log_entries_log_level"), table_name="log_entries")
    op.drop_index(op.f("ix_log_entries_log_file_id"), table_name="log_entries")
    op.drop_table("log_entries")

    op.drop_index(
        op.f("ix_knowledge_documents_processing_status"), table_name="knowledge_documents"
    )
    op.drop_table("knowledge_documents")

    op.drop_index(op.f("ix_incidents_status"), table_name="incidents")
    op.drop_index(op.f("ix_incidents_source_service"), table_name="incidents")
    op.drop_index(op.f("ix_incidents_severity"), table_name="incidents")
    op.drop_index(op.f("ix_incidents_first_detected_at"), table_name="incidents")
    op.drop_index(op.f("ix_incidents_category"), table_name="incidents")
    op.drop_table("incidents")

    op.drop_index(op.f("ix_log_files_processing_status"), table_name="log_files")
    op.drop_table("log_files")

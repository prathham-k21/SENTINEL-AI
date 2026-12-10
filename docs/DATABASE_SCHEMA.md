# Sentinel AI — Database Schema

Sentinel AI uses PostgreSQL as its primary relational store and Qdrant as its vector store. All relational primary keys use UUIDv4 (`UUID(as_uuid=True)`), and schema changes are managed exclusively via Alembic migrations.

## Entity Relationship Overview

```text
log_files (1) ────────< (N) log_entries
incidents (1) ────────< (N) investigations
knowledge_documents (1) ── [referenced by doc_id/chunk_id in Qdrant]
```

## Tables

### 1. `log_files`
Tracks uploaded application log files and their ingestion status.

| Column | Type | Constraints / Default | Notes |
| --- | --- | --- | --- |
| `id` | `UUID` | PK | Generated UUID |
| `filename` | `VARCHAR(255)` | `NOT NULL, UNIQUE` | Internal safe generated filename |
| `original_filename` | `VARCHAR(255)` | `NOT NULL` | Sanitized client filename |
| `file_type` | `VARCHAR(32)` | `NOT NULL` | Extension/format (e.g. `log`, `json`) |
| `file_size` | `BIGINT` | `NOT NULL` | Size in bytes |
| `total_entries` | `INTEGER` | `NOT NULL, DEFAULT 0` | Parsed entry count |
| `processing_status` | `VARCHAR(32)` | `NOT NULL, DEFAULT 'pending', INDEX` | `pending`, `processing`, `completed`, `failed` |
| `uploaded_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | Upload timestamp |
| `processed_at` | `TIMESTAMPTZ` | `NULL` | Completion timestamp |

### 2. `log_entries`
Stores normalized log lines extracted from uploaded files.

| Column | Type | Constraints / Default | Notes |
| --- | --- | --- | --- |
| `id` | `UUID` | PK | Generated UUID |
| `log_file_id` | `UUID` | `FK -> log_files.id (ON DELETE CASCADE), NOT NULL, INDEX` | Parent file |
| `timestamp` | `TIMESTAMPTZ` | `NULL, INDEX` | Parsed log timestamp |
| `service_name` | `VARCHAR(128)` | `NULL, INDEX` | Originating service |
| `log_level` | `VARCHAR(32)` | `NULL, INDEX` | Normalized level (`ERROR`, `WARN`, `INFO`, etc.) |
| `message` | `TEXT` | `NOT NULL` | Log message body |
| `source` | `VARCHAR(255)` | `NULL` | Logger, module, or host |
| `metadata` | `JSONB` | `NOT NULL, DEFAULT '{}'` | Structured fields (trace_id, status_code, etc.) |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | Record creation time |

Composite Indexes:
- `ix_log_entries_service_level_ts` on `(service_name, log_level, timestamp)`
- `ix_log_entries_file_ts` on `(log_file_id, timestamp)`

### 3. `incidents`
Represents grouped anomalies, error spikes, or service failures detected from log entries.

| Column | Type | Constraints / Default | Notes |
| --- | --- | --- | --- |
| `id` | `UUID` | PK | Generated UUID |
| `title` | `VARCHAR(255)` | `NOT NULL` | Concise incident summary |
| `description` | `TEXT` | `NULL` | Detailed description |
| `severity` | `VARCHAR(32)` | `NOT NULL, INDEX` | `critical`, `high`, `medium`, `low`, `info` |
| `status` | `VARCHAR(32)` | `NOT NULL, DEFAULT 'open', INDEX` | `open`, `investigating`, `resolved`, `dismissed` |
| `category` | `VARCHAR(64)` | `NULL, INDEX` | Incident classification category |
| `source_service` | `VARCHAR(128)` | `NULL, INDEX` | Primary impacted service |
| `first_detected_at` | `TIMESTAMPTZ` | `NOT NULL, INDEX` | Earliest matching signal |
| `last_detected_at` | `TIMESTAMPTZ` | `NOT NULL` | Latest matching signal |
| `occurrence_count` | `INTEGER` | `NOT NULL, DEFAULT 1` | Grouped event count |
| `confidence_score` | `DOUBLE PRECISION` | `NULL` | Detection confidence `[0.0, 1.0]` |
| `evidence` | `JSONB` | `NOT NULL, DEFAULT '{}'` | Supporting log IDs, stats, and anomaly metrics |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | Creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | Last update timestamp |

### 4. `investigations`
Captures AI investigation runs and evidence-backed root cause analysis for an incident.

| Column | Type | Constraints / Default | Notes |
| --- | --- | --- | --- |
| `id` | `UUID` | PK | Generated UUID |
| `incident_id` | `UUID` | `FK -> incidents.id (ON DELETE CASCADE), NOT NULL, INDEX` | Target incident |
| `status` | `VARCHAR(32)` | `NOT NULL, DEFAULT 'pending', INDEX` | `pending`, `running`, `completed`, `failed` |
| `probable_root_cause` | `TEXT` | `NULL` | Synthesized root cause hypothesis |
| `explanation` | `TEXT` | `NULL` | Step-by-step reasoning grounded in evidence |
| `recommendations` | `JSONB` | `NOT NULL, DEFAULT '[]'` | Actionable remediation suggestions |
| `evidence` | `JSONB` | `NOT NULL, DEFAULT '{}'` | Cited log entry IDs and Qdrant chunk references |
| `model_name` | `VARCHAR(128)` | `NULL` | LLM identifier used for the run |
| `execution_metadata` | `JSONB` | `NOT NULL, DEFAULT '{}'` | Agent step timings, token/latency metrics |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | Start timestamp |
| `completed_at` | `TIMESTAMPTZ` | `NULL` | Completion timestamp |

### 5. `knowledge_documents`
Tracks ingested runbooks and documentation metadata without duplicating large full-text bodies in PostgreSQL.

| Column | Type | Constraints / Default | Notes |
| --- | --- | --- | --- |
| `id` | `UUID` | PK | Generated UUID |
| `filename` | `VARCHAR(255)` | `NOT NULL` | Sanitized original document name |
| `document_type` | `VARCHAR(32)` | `NOT NULL` | `md`, `txt`, `pdf` |
| `content_hash` | `VARCHAR(64)` | `NOT NULL, UNIQUE` | SHA-256 hash to prevent duplicate ingestion |
| `processing_status` | `VARCHAR(32)` | `NOT NULL, DEFAULT 'pending', INDEX` | `pending`, `processing`, `indexed`, `failed` |
| `chunk_count` | `INTEGER` | `NOT NULL, DEFAULT 0` | Number of chunks stored in Qdrant |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | Creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | Last update timestamp |

## Qdrant Vector Storage Design

- **Collection**: Configured via `QDRANT_COLLECTION_NAME` (default `sentinel_knowledge_base`).
- **Payload Schema per Point**:
  - `document_id`: String UUID matching `knowledge_documents.id`
  - `chunk_index`: Integer ordinal within the source document
  - `chunk_id`: Stable string identifier (`"{document_id}:{chunk_index}"`)
  - `filename`: Source document filename
  - `document_type`: Document format
  - `text`: Chunk text used for retrieval context (stored in Qdrant only, avoiding duplication in PostgreSQL)

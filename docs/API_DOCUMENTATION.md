# Sentinel AI — API Documentation

Interactive OpenAPI/Swagger documentation is served at `/docs` and ReDoc at `/redoc`.

## Health & System Diagnostics

- `GET /health/live` — Liveness probe (`200 OK`).
- `GET /health/ready` — Readiness probe validating PostgreSQL (`200` / `503`) plus Qdrant and Ollama status.
- `GET /api/v1/system/status` — Runtime configuration and live health across PostgreSQL, Qdrant, and Ollama.

## Logs (`/api/v1/logs`)

- `POST /api/v1/logs/upload` (`201` / `400`) — Multipart upload (`.log`, `.txt`, `.json`, `.jsonl`), streaming parsing/normalization, statistical anomaly detection, and `LogUploadSummary` (including `skipped_records` and `parsing_errors`).
- `GET /api/v1/logs` (`200`) — Paginated `LogFile` list (`limit`, `offset`, `status`) and `total_entries_across_files`.
- `GET /api/v1/logs/{log_file_id}` (`200` / `404`) — `LogFile` detail, paginated `LogEntry` rows, `log_level` & `service_name` filters, and available filter facets.

## Incidents (`/api/v1/incidents`)

- `GET /api/v1/incidents` (`200`) — Paginated `Incident` list (`severity`, `status`, `source_service`) and `severity_counts`.
- `GET /api/v1/incidents/{incident_id}` (`200` / `404`) — Detailed `Incident` with supporting evidence and `status_history`.
- `PATCH /api/v1/incidents/{incident_id}/resolve` (`200` / `404` / `409`) — Transition `open`/`investigating` → `resolved`.
- `PATCH /api/v1/incidents/{incident_id}/dismiss` (`200` / `404` / `409`) — Transition `open`/`investigating` → `dismissed`.
- `PATCH /api/v1/incidents/{incident_id}/reopen` (`200` / `404` / `409`) — Transition `resolved`/`dismissed` → `open`.

## Knowledge Base (`/api/v1/knowledge-base`)

- `POST /api/v1/knowledge-base/upload` (`201` / `400` / `409` / `502`) — Upload `.txt`, `.md`, or `.pdf`, SHA-256 deduplicate, chunk, embed (`384`-dim), and index into Qdrant.
- `GET /api/v1/knowledge-base` (`200`) — Paginated `KnowledgeDocument` list.
- `GET /api/v1/knowledge-base/{document_id}` (`200` / `404`) — Single document metadata.
- `DELETE /api/v1/knowledge-base/{document_id}` (`204` / `404` / `502`) — Delete Qdrant vectors and PostgreSQL metadata.
- `POST /api/v1/knowledge-base/search` (`200` / `422` / `502`) — Semantic cosine similarity search (`query`, `top_k`).

## Investigations (`/api/v1/investigations`)

- `POST /api/v1/investigations/{incident_id}/run` (`200` / `404` / `422` / `502`) — Execute the 5-node LangGraph workflow using Ollama and Qdrant RAG; persists both `completed` and `failed` runs.
- `GET /api/v1/investigations` (`200`) — Paginated investigation history (`incident_id` filter).
- `GET /api/v1/investigations/{investigation_id}` (`200` / `404`) — Retrieve investigation report or failure diagnostics.
- `GET /api/v1/investigations/{investigation_id}/export?format=markdown|json` (`200` / `404` / `409` / `422`) — Download completed investigation report as Markdown or JSON.

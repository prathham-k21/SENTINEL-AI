# Sentinel AI — Agentic Application Incident Intelligence Platform

Sentinel AI is an AI-powered application log analysis and incident investigation platform built for software engineering, DevOps, and SRE teams. It combines structured log processing, statistical anomaly detection, Retrieval-Augmented Generation (RAG), and a LangGraph agentic workflow backed by local LLMs to surface application failures, investigate probable root causes, and export evidence-grounded reports.

## Problem Statement

Modern distributed services emit high volumes of heterogeneous logs across microservices and workers. During an incident, engineers spend critical time manually grepping logs, correlating error spikes, and searching scattered runbooks to identify root causes. Sentinel AI unifies log ingestion, statistical anomaly detection, semantic runbook retrieval, controlled incident lifecycle management, and structured AI investigation in a reproducible local-first platform.

## Features Implemented (Milestones 1–5)

- **Log Ingestion & Normalization**: Streaming multipart uploads (`.log`, `.txt`, `.json`, `.jsonl`) with extension/MIME/size validation, safe UUID filenames, canonical log levels (`DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`, `UNKNOWN`), UTC timestamp normalization, and explicit malformed-record reporting.
- **Statistical Anomaly Detection & Classification**: Pandas/NumPy detection of error/critical rate spikes, per-service error frequency, repeated error templates, connection timeouts/pool exhaustion, and log volume spikes with small-dataset guards and deduplicating incident merging (`CRITICAL`, `HIGH`, `MEDIUM`, `LOW`).
- **Incident Lifecycle Management**: Controlled transitions (`resolve`, `dismiss`, `reopen`) with audit history and timestamps while preserving investigation history.
- **Knowledge Base & Semantic RAG**: `.txt`, `.md`, and `.pdf` extraction, SHA-256 deduplication, configurable token-window chunking (`500` tokens / `75` overlap), lazy CPU `sentence-transformers/all-MiniLM-L6-v2` (`384`-dim) embeddings, Qdrant cosine vector indexing (`sentinel_knowledge_base`), semantic search, and consistent Postgres–Qdrant deletion.
- **Agentic Root Cause Investigation**: 5-node LangGraph `StateGraph` (`load_incident_evidence` → `retrieve_technical_knowledge` → `analyze_root_cause` → `validate_output` with 1 controlled retry → `persist_investigation`) using configurable Ollama models (default `llama3.2:3b`), prompt-injection isolation (`<UNTRUSTED_LOGS>` / `<UNTRUSTED_RUNBOOKS>`), and ID citation verification.
- **Report Export & Evaluation**: Downloadable Markdown and JSON reports (`GET /api/v1/investigations/{id}/export`) and a lightweight deterministic evaluation framework (`app/ai/evaluation.py`) covering 3 synthetic incident scenarios.
- **Enterprise Dark-Mode Dashboard**: React + TypeScript UI for Dashboard telemetry, Logs upload & filtering, Incidents lifecycle management, Knowledge Base management & semantic search, Investigations execution/history/export, and Settings.

## System Architecture

```text
React + TypeScript Frontend (Vite / Tailwind CSS / Nginx)
        │  REST API (/health/*, /api/v1/*)
        ▼
FastAPI Backend
        ├── PostgreSQL   (log_files, log_entries, incidents, investigations, knowledge_documents)
        ├── Qdrant       (384-dim cosine vector store & chunk payloads)
        ├── Ollama       (local LLM inference, configurable model & endpoint)
        └── Investigation Engine
                ├── Streaming Parser & Normalizer
                ├── Pandas/NumPy Anomaly Detector & Classifier
                ├── SemanticRetriever (all-MiniLM-L6-v2 + Qdrant)
                └── LangGraph 5-Node Investigation Workflow
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/DATABASE_SCHEMA.md](docs/DATABASE_SCHEMA.md), [docs/API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md), [docs/AI_WORKFLOW.md](docs/AI_WORKFLOW.md), and [docs/DEVELOPMENT_ROADMAP.md](docs/DEVELOPMENT_ROADMAP.md).

## Technology Stack

- **Frontend**: React 19, TypeScript, Vite, Tailwind CSS, Lucide React, Axios, React Router
- **Backend**: Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, Uvicorn, Pandas, NumPy, `pypdf`
- **Databases**: PostgreSQL 16, Qdrant (`v1.13.4`)
- **AI / ML**: Ollama (`llama3.2:3b` default), Sentence Transformers (`all-MiniLM-L6-v2` on CPU), LangGraph
- **Infrastructure**: Docker, Docker Compose, Git

## Repository Structure

```text
sentinel-ai/
├── backend/                # FastAPI app, SQLAlchemy models, Alembic, detection, AI/RAG, tests
├── frontend/               # React + TypeScript + Vite dashboard & Vitest suite
├── data/                   # Sample logs and knowledge base runbooks
├── docs/                   # Architecture, schema, API, AI workflow, roadmap docs
├── scripts/                # Setup helper scripts (setup.sh / setup.ps1)
├── docker-compose.yml      # Multi-service local stack
├── .env.example            # Root environment variable template
├── LICENSE
└── README.md
```

## Database Design Summary

Normalized PostgreSQL schema managed via Alembic ([0001_initial_schema.py](backend/alembic/versions/0001_initial_schema.py)):
- `log_files` ──< `log_entries` (normalized timestamps, levels, services, `JSONB` metadata)
- `incidents` ──< `investigations` (severity, lifecycle status, evidence `JSONB`, AI reports & execution metadata)
- `knowledge_documents` (SHA-256 deduplication hash, indexing status, `chunk_count`; vectors & chunk text stored in Qdrant)

## Anomaly Detection, RAG & AI Evaluation Methodology

- **Anomaly Detection**: Combines 1-minute bucket z-score error/volume spike detection with per-service error rates, normalized message pattern repetition, and timeout/pool-exhaustion matching, guarded by minimum-entry thresholds for small datasets.
- **RAG Pipeline**: Token-window chunking (`500` / `75` overlap) + CPU `all-MiniLM-L6-v2` embeddings + deterministic UUIDv5 Qdrant point IDs (`Cosine` similarity, configurable `RAG_SIMILARITY_THRESHOLD`).
- **Evaluation**: [evaluation.py](backend/app/ai/evaluation.py) evaluates 3 synthetic scenarios (database connection pool exhaustion, payment dependency timeout, multi-service cascading failure) with deterministic checks on evidence/citation IDs, retrieval relevance, confidence bounds, and keyword alignment, while explicitly requiring human engineering review for semantic causal accuracy.

## Prerequisites & Local Installation

- **Docker** & **Docker Compose** (or **Python 3.12+** and **Node.js 20+** for local development)
- Copy environment templates:
  - Linux/macOS: `./scripts/setup.sh`
  - Windows PowerShell: `.\scripts\setup.ps1`

## Docker Compose Startup & Model Setup

1. Build and start all services:
   ```bash
   docker compose up -d --build
   ```
2. Pull the default Ollama model (not baked into container images):
   ```bash
   docker compose exec ollama ollama pull llama3.2:3b
   docker compose exec ollama ollama list
   ```
3. Embedding model (`sentence-transformers/all-MiniLM-L6-v2`) is downloaded lazily on CPU on the first Knowledge Base upload or search and persisted in the `hf_model_cache` volume.
4. Verify health and access URLs:
   - **Frontend Dashboard**: `http://localhost:5173`
   - **Backend API & Swagger Docs**: `http://localhost:8000/docs`
   - **Health / Status**: `http://localhost:8000/health/ready`, `http://localhost:8000/api/v1/system/status`

## Testing Instructions

```bash
# Backend unit & integration tests (local or inside container)
cd backend && python -m pytest -v
docker compose exec -T backend pytest -v

# Frontend tests & production build
cd frontend && npm test && npm run build
```

## Known Limitations & Future Roadmap

- **Current Scope & Limitations**: Synchronous investigation execution can take ~30–120s on CPU for `llama3.2:3b`; single-node Docker Compose deployment; no authentication/multi-tenancy; automated remediation execution is out of scope (advisory recommendations only).
- **Planned Future Enhancements**: Optional background worker queue for large investigations, live log stream ingestion, RBAC/authentication, and multi-incident correlation. See [docs/DEVELOPMENT_ROADMAP.md](docs/DEVELOPMENT_ROADMAP.md).

# Sentinel AI — System Architecture

## Overview

Sentinel AI is a modular, local-first incident intelligence platform orchestrated via Docker Compose.

```text
React + TypeScript Frontend (Vite / Tailwind CSS / Nginx)
        │
        │ REST API (/health/*, /api/v1/*)
        ▼
FastAPI Backend
        ├── PostgreSQL   (log_files, log_entries, incidents, investigations, knowledge_documents)
        ├── Qdrant       (384-dim cosine vector store & chunk metadata)
        ├── Ollama       (local LLM inference, default llama3.2:3b)
        └── AI Investigation Engine
                ├── Streaming Parser & Normalizer
                ├── Statistical Anomaly Detector & Classifier
                ├── SemanticRetriever (all-MiniLM-L6-v2 + Qdrant)
                ├── LangGraph 5-Node Investigation Workflow
                └── Deterministic Evaluation & Report Exporter
```

## Implemented Status (Milestones 1–5 Complete)

All five MVP milestones are implemented:
- **API & Persistence**: Versioned FastAPI routes, Pydantic v2 settings/validation, SQLAlchemy 2.0 ORM, Alembic migrations.
- **Detection Engine**: Streaming parsers (`.log`, `.txt`, `.json`, `.jsonl`), canonical normalization, Pandas/NumPy statistical anomaly detection, deduplicating incident classification, and controlled lifecycle transitions.
- **RAG Engine**: `.txt`/`.md`/`.pdf` extraction, SHA-256 deduplication, overlap chunking (`500`/`75`), lazy CPU `all-MiniLM-L6-v2` embeddings, Qdrant cosine indexing, and semantic search.
- **Agentic Workflow & Export**: 5-node LangGraph investigation state machine with prompt-injection delimiters, citation validation + retry, Markdown/JSON report export, and synthetic scenario evaluation.
- **Dashboard**: Dark-mode React + TypeScript UI wired end-to-end across Dashboard, Logs, Incidents, Knowledge Base, Investigations, and Settings.

# Sentinel AI — Development Roadmap

## Completed MVP Milestones (1–5)

- **Milestone 1 (Project Foundation)**: Repository structure, FastAPI core, PostgreSQL ORM + Alembic migration, Qdrant & Ollama connectivity, Docker Compose, React dashboard shell. *(Completed)*
- **Milestone 2 (Log Ingestion & Anomaly Detection)**: Streaming `.log`/`.txt`/`.json`/`.jsonl` ingestion, normalization, Pandas/NumPy statistical anomaly detection, incident grouping, Logs & Incidents UI. *(Completed)*
- **Milestone 3 (Knowledge Base & Semantic RAG)**: `.txt`/`.md`/`.pdf` extraction, overlap chunking, lazy CPU `all-MiniLM-L6-v2` embeddings, Qdrant cosine indexing & deletion, semantic search API & UI. *(Completed)*
- **Milestone 4 (Agentic Investigation Workflow)**: 5-node LangGraph workflow with Ollama inference, prompt-injection isolation, citation validation + retry, investigation persistence & UI. *(Completed)*
- **Milestone 5 (Evaluation, Lifecycle & Export)**: 3-scenario evaluation framework, Markdown/JSON report export, controlled incident lifecycle (`resolve`, `dismiss`, `reopen`), updated docs & E2E verification. *(Completed)*

## Future Enhancements (Post-MVP)

- Asynchronous background worker execution for concurrent investigations.
- Streaming log tailing / syslog ingestion adapters.
- Multi-user authentication and role-based access control.
- Historical trend analytics and multi-incident root-cause correlation.

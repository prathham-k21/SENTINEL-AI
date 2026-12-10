# Sentinel AI — AI & Agentic Investigation Workflow

## Implemented LangGraph Pipeline

`backend/app/ai/agents/investigation_graph.py` executes a 5-node `StateGraph`:

```text
[1. load_incident_evidence]
          │
          ▼
[2. retrieve_technical_knowledge (SemanticRetriever)]
          │
          ▼
[3. analyze_root_cause (Ollama /api/chat JSON)] ◄──(1 retry on invalid JSON/citations)──┐
          │                                                                              │
          ▼                                                                              │
[4. validate_output (InvestigationLLMOutput + ID Citation Checks)] ──────────────────────┘
          │
          ▼
[5. persist_investigation (completed / failed)]
```

## Safety, Grounding & Evaluation

- **Untrusted Input Isolation**: Application logs and retrieved KB chunks are wrapped in `<UNTRUSTED_LOGS>` and `<UNTRUSTED_RUNBOOKS>` tags via `wrap_untrusted_text`.
- **Citation Verification**: Node 4 verifies every cited `entry_id` and `document_id` against loaded evidence and retrieved Qdrant chunks before marking an investigation `completed`.
- **Advisory Recommendations**: All resolution and preventive steps require human verification; automated remediation execution is out of scope.
- **Evaluation**: `backend/app/ai/evaluation.py` provides deterministic grounding, citation, retrieval, and keyword checks across three synthetic scenarios while distinguishing automated checks from human semantic review.

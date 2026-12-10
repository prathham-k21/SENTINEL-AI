"""LangGraph 5-node incident investigation workflow."""

import logging
import time
from typing import Any, Literal, TypedDict
from uuid import UUID

from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.llm.ollama_client import OllamaClient
from app.ai.prompts.templates import (
    INVESTIGATION_SYSTEM_PROMPT,
    build_investigation_user_prompt,
)
from app.ai.rag.retriever import SemanticRetriever
from app.core.config import Settings
from app.core.exceptions import ExternalServiceError
from app.db.models.incident import Incident
from app.db.models.investigation import Investigation
from app.db.models.log_entry import LogEntry
from app.repositories.incident_repository import IncidentRepository
from app.repositories.investigation_repository import InvestigationRepository
from app.schemas.investigation import InvestigationLLMOutput
from app.utils.timestamps import utc_now

logger = logging.getLogger(__name__)

MAX_VALIDATION_RETRIES = 1
MAX_LOG_EVIDENCE_ITEMS = 25


class InvestigationState(TypedDict, total=False):
    """Shared state passed across the 5 LangGraph investigation nodes."""

    investigation_id: UUID
    incident_id: UUID
    model_name: str
    include_rag: bool

    incident_data: dict[str, Any]
    log_evidence: list[dict[str, Any]]
    valid_entry_ids: list[str]

    rag_query: str
    rag_status: str
    rag_error: str | None
    retrieved_chunks: list[dict[str, Any]]
    valid_document_ids: list[str]

    raw_llm_output: dict[str, Any] | None
    llm_duration_ms: float | None
    validated_output: dict[str, Any] | None
    validation_error: str | None
    retry_count: int

    final_status: Literal["completed", "failed"]
    failure_reason: str | None
    node_timings_ms: dict[str, float]


def _load_supporting_entries(db: Session, incident: Incident) -> list[LogEntry]:
    """Fetch LogEntry rows referenced in incident.evidence, or fallback to source_service."""
    raw_ids = list((incident.evidence or {}).get("log_entry_ids", []))
    parsed_uuids: list[UUID] = []
    for raw_id in raw_ids[:MAX_LOG_EVIDENCE_ITEMS]:
        try:
            parsed_uuids.append(UUID(str(raw_id)))
        except ValueError:
            continue

    if parsed_uuids:
        stmt = (
            select(LogEntry)
            .where(LogEntry.id.in_(parsed_uuids))
            .order_by(LogEntry.timestamp.asc().nullslast(), LogEntry.created_at.asc())
        )
        entries = list(db.scalars(stmt).all())
        if entries:
            return entries

    if incident.source_service:
        stmt = (
            select(LogEntry)
            .where(LogEntry.service_name == incident.source_service)
            .order_by(LogEntry.timestamp.desc().nullslast(), LogEntry.created_at.desc())
            .limit(MAX_LOG_EVIDENCE_ITEMS)
        )
        return list(db.scalars(stmt).all())

    return []


def _validate_citations(
    parsed: InvestigationLLMOutput,
    valid_entry_ids: set[str],
    valid_document_ids: set[str],
) -> None:
    """Ensure LLM output only cites observed log entry IDs and retrieved document IDs."""
    for item in parsed.supporting_evidence:
        if item.entry_id is not None and item.entry_id not in valid_entry_ids:
            raise ValueError(f"Cited log entry_id '{item.entry_id}' was not in provided evidence.")

    for src in parsed.knowledge_sources_used:
        if src.document_id not in valid_document_ids:
            raise ValueError(
                f"Cited knowledge document_id '{src.document_id}' was not in retrieved sources."
            )


def build_investigation_graph(
    db: Session,
    settings: Settings,
    ollama_client: OllamaClient,
    retriever: SemanticRetriever,
) -> Any:
    """Compile the 5-node LangGraph investigation workflow."""
    incident_repo = IncidentRepository(db)
    investigation_repo = InvestigationRepository(db)

    def load_incident_evidence(state: InvestigationState) -> InvestigationState:
        start = time.perf_counter()
        timings = dict(state.get("node_timings_ms", {}))

        incident = incident_repo.get_by_id(state["incident_id"])
        if incident is None:
            timings["load_incident_evidence"] = round((time.perf_counter() - start) * 1000.0, 2)
            return {
                "final_status": "failed",
                "failure_reason": f"Incident '{state['incident_id']}' not found.",
                "node_timings_ms": timings,
            }

        entries = _load_supporting_entries(db, incident)
        sample_messages = list((incident.evidence or {}).get("sample_messages", []))
        signals = list((incident.evidence or {}).get("signals", []))

        if not entries and not sample_messages and not signals:
            timings["load_incident_evidence"] = round((time.perf_counter() - start) * 1000.0, 2)
            return {
                "final_status": "failed",
                "failure_reason": "Incident has insufficient log evidence or signals to investigate.",
                "node_timings_ms": timings,
            }

        log_evidence = [
            {
                "entry_id": str(entry.id),
                "timestamp": entry.timestamp.isoformat() if entry.timestamp else None,
                "service_name": entry.service_name,
                "log_level": entry.log_level,
                "message": entry.message,
                "source": entry.source,
            }
            for entry in entries
        ]
        if not log_evidence and sample_messages:
            log_evidence = [
                {"entry_id": None, "service_name": incident.source_service, "message": msg}
                for msg in sample_messages
            ]

        incident_data = {
            "id": str(incident.id),
            "title": incident.title,
            "description": incident.description,
            "severity": incident.severity,
            "status": incident.status,
            "category": incident.category,
            "source_service": incident.source_service,
            "occurrence_count": incident.occurrence_count,
            "confidence_score": incident.confidence_score,
            "first_detected_at": incident.first_detected_at.isoformat(),
            "last_detected_at": incident.last_detected_at.isoformat(),
            "signals": signals,
        }

        timings["load_incident_evidence"] = round((time.perf_counter() - start) * 1000.0, 2)
        return {
            "incident_data": incident_data,
            "log_evidence": log_evidence,
            "valid_entry_ids": [str(entry.id) for entry in entries],
            "node_timings_ms": timings,
        }

    def retrieve_technical_knowledge(state: InvestigationState) -> InvestigationState:
        start = time.perf_counter()
        timings = dict(state.get("node_timings_ms", {}))

        if state.get("final_status") == "failed":
            return {"node_timings_ms": timings}

        if not state.get("include_rag", True):
            timings["retrieve_technical_knowledge"] = round(
                (time.perf_counter() - start) * 1000.0, 2
            )
            return {
                "rag_query": "",
                "rag_status": "skipped",
                "rag_error": None,
                "retrieved_chunks": [],
                "valid_document_ids": [],
                "node_timings_ms": timings,
            }

        inc = state["incident_data"]
        msgs = [str(item.get("message", "")) for item in state.get("log_evidence", [])[:3]]
        query_parts = [
            inc.get("source_service") or "",
            inc.get("category") or "",
            inc.get("title") or "",
            inc.get("description") or "",
            " ".join(msgs),
        ]
        rag_query = " ".join(part.strip() for part in query_parts if part and part.strip())[:1000]

        try:
            hits = retriever.retrieve(query=rag_query, top_k=settings.rag_default_top_k)
            retrieved = [
                {
                    "document_id": str(hit.document_id),
                    "filename": hit.filename,
                    "document_type": hit.document_type,
                    "chunk_index": hit.chunk_index,
                    "text": hit.text,
                    "similarity_score": hit.score,
                }
                for hit in hits
            ]
            rag_status = "retrieved" if retrieved else "empty"
            rag_error = None
        except ExternalServiceError as exc:
            logger.warning("RAG retrieval unavailable during investigation: %s", exc.message)
            retrieved = []
            rag_status = "unavailable"
            rag_error = exc.message

        timings["retrieve_technical_knowledge"] = round((time.perf_counter() - start) * 1000.0, 2)
        return {
            "rag_query": rag_query,
            "rag_status": rag_status,
            "rag_error": rag_error,
            "retrieved_chunks": retrieved,
            "valid_document_ids": list({c["document_id"] for c in retrieved}),
            "node_timings_ms": timings,
        }

    async def analyze_root_cause(state: InvestigationState) -> InvestigationState:
        start = time.perf_counter()
        timings = dict(state.get("node_timings_ms", {}))

        if state.get("final_status") == "failed":
            return {"node_timings_ms": timings}

        user_prompt = build_investigation_user_prompt(
            incident_summary_meta=state["incident_data"],
            log_evidence=state.get("log_evidence", []),
            retrieved_chunks=state.get("retrieved_chunks", []),
            rag_status=state.get("rag_status", "empty"),
            validation_feedback=state.get("validation_error"),
        )

        try:
            result = await ollama_client.generate_json(
                system_prompt=INVESTIGATION_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                model_name=state["model_name"],
            )
            timings["analyze_root_cause"] = round((time.perf_counter() - start) * 1000.0, 2)
            return {
                "raw_llm_output": result.parsed_json,
                "llm_duration_ms": result.duration_ms,
                "validation_error": None,
                "node_timings_ms": timings,
            }
        except ExternalServiceError as exc:
            timings["analyze_root_cause"] = round((time.perf_counter() - start) * 1000.0, 2)
            # Only retry on malformed JSON from the LLM; fail immediately on connectivity/timeout/missing model.
            if "Malformed JSON" in exc.message and state.get("retry_count", 0) < MAX_VALIDATION_RETRIES:
                return {
                    "raw_llm_output": None,
                    "validation_error": exc.message,
                    "node_timings_ms": timings,
                }
            return {
                "raw_llm_output": None,
                "final_status": "failed",
                "failure_reason": exc.message,
                "node_timings_ms": timings,
            }

    def validate_output(state: InvestigationState) -> InvestigationState:
        start = time.perf_counter()
        timings = dict(state.get("node_timings_ms", {}))

        if state.get("final_status") == "failed":
            return {"node_timings_ms": timings}

        raw = state.get("raw_llm_output")
        retry_count = state.get("retry_count", 0)
        if raw is None:
            err_msg = state.get("validation_error") or "LLM returned no output."
            timings["validate_output"] = round((time.perf_counter() - start) * 1000.0, 2)
            if retry_count < MAX_VALIDATION_RETRIES:
                return {
                    "retry_count": retry_count + 1,
                    "validation_error": err_msg,
                    "node_timings_ms": timings,
                }
            return {
                "final_status": "failed",
                "failure_reason": err_msg,
                "node_timings_ms": timings,
            }

        try:
            parsed = InvestigationLLMOutput.model_validate(raw)
            _validate_citations(
                parsed,
                valid_entry_ids=set(state.get("valid_entry_ids", [])),
                valid_document_ids=set(state.get("valid_document_ids", [])),
            )
        except (ValidationError, ValueError) as exc:
            err_msg = f"Invalid LLM investigation output: {exc}"
            timings["validate_output"] = round((time.perf_counter() - start) * 1000.0, 2)
            if retry_count < MAX_VALIDATION_RETRIES:
                return {
                    "retry_count": retry_count + 1,
                    "validation_error": err_msg[:500],
                    "node_timings_ms": timings,
                }
            return {
                "final_status": "failed",
                "failure_reason": err_msg[:1000],
                "node_timings_ms": timings,
            }

        timings["validate_output"] = round((time.perf_counter() - start) * 1000.0, 2)
        return {
            "validated_output": parsed.model_dump(),
            "validation_error": None,
            "final_status": "completed",
            "node_timings_ms": timings,
        }

    def route_after_load(state: InvestigationState) -> str:
        return "persist_investigation" if state.get("final_status") == "failed" else "retrieve_technical_knowledge"

    def route_after_analyze(state: InvestigationState) -> str:
        return "persist_investigation" if state.get("final_status") == "failed" else "validate_output"

    def route_after_validate(state: InvestigationState) -> str:
        if state.get("final_status") in {"completed", "failed"}:
            return "persist_investigation"
        return "analyze_root_cause"

    def persist_investigation(state: InvestigationState) -> InvestigationState:
        investigation = investigation_repo.get_by_id(state["investigation_id"])
        if investigation is None:
            return {}

        exec_meta: dict[str, Any] = {
            "rag_status": state.get("rag_status", "skipped"),
            "rag_query": state.get("rag_query", ""),
            "rag_error": state.get("rag_error"),
            "retry_count": state.get("retry_count", 0),
            "llm_duration_ms": state.get("llm_duration_ms"),
            "node_timings_ms": state.get("node_timings_ms", {}),
        }

        if state.get("final_status") == "completed" and state.get("validated_output"):
            out = state["validated_output"]
            evidence_payload = {
                "incident_summary": out["incident_summary"],
                "impact_assessment": out["impact_assessment"],
                "confidence_score": out["confidence_score"],
                "observed_log_evidence": state.get("log_evidence", []),
                "cited_supporting_evidence": out["supporting_evidence"],
                "retrieved_knowledge_chunks": state.get("retrieved_chunks", []),
                "knowledge_sources_used": out["knowledge_sources_used"],
            }
            recommendations_payload = [
                {"type": "resolution", "step": step}
                for step in out["recommended_resolution_steps"]
            ] + [
                {"type": "preventive", "step": step}
                for step in out["preventive_measures"]
            ]
            investigation_repo.mark_completed(
                investigation=investigation,
                probable_root_cause=out["probable_root_cause"],
                explanation=out["root_cause_explanation"],
                recommendations=recommendations_payload,
                evidence=evidence_payload,
                execution_metadata=exec_meta,
                completed_at=utc_now(),
            )
        else:
            exec_meta["error"] = state.get("failure_reason") or "Investigation failed."
            investigation_repo.mark_failed(
                investigation=investigation,
                evidence={
                    "observed_log_evidence": state.get("log_evidence", []),
                    "retrieved_knowledge_chunks": state.get("retrieved_chunks", []),
                },
                execution_metadata=exec_meta,
                completed_at=utc_now(),
            )

        db.commit()
        db.refresh(investigation)
        return {}

    graph = StateGraph(InvestigationState)
    graph.add_node("load_incident_evidence", load_incident_evidence)
    graph.add_node("retrieve_technical_knowledge", retrieve_technical_knowledge)
    graph.add_node("analyze_root_cause", analyze_root_cause)
    graph.add_node("validate_output", validate_output)
    graph.add_node("persist_investigation", persist_investigation)

    graph.add_edge(START, "load_incident_evidence")
    graph.add_conditional_edges(
        "load_incident_evidence",
        route_after_load,
        {
            "retrieve_technical_knowledge": "retrieve_technical_knowledge",
            "persist_investigation": "persist_investigation",
        },
    )
    graph.add_edge("retrieve_technical_knowledge", "analyze_root_cause")
    graph.add_conditional_edges(
        "analyze_root_cause",
        route_after_analyze,
        {
            "validate_output": "validate_output",
            "persist_investigation": "persist_investigation",
        },
    )
    graph.add_conditional_edges(
        "validate_output",
        route_after_validate,
        {
            "analyze_root_cause": "analyze_root_cause",
            "persist_investigation": "persist_investigation",
        },
    )
    graph.add_edge("persist_investigation", END)

    return graph.compile()

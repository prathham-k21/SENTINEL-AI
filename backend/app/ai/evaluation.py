"""Lightweight deterministic evaluation framework for Sentinel AI investigations."""

from dataclasses import dataclass, field
from typing import Any

from app.schemas.investigation import InvestigationRead


@dataclass(frozen=True)
class EvaluationScenario:
    """Synthetic incident scenario with realistic log samples and evaluation criteria."""

    name: str
    log_filename: str
    log_lines: list[str]
    runbook_filename: str | None
    runbook_text: str | None
    expected_root_cause: str
    expected_root_cause_keywords: tuple[str, ...]
    expected_recommendation_keywords: tuple[str, ...]
    expected_category: str


@dataclass(frozen=True)
class EvaluationReport:
    """Structured evaluation report separating automated checks from human judgment."""

    scenario_name: str
    expected_root_cause: str
    generated_root_cause: str | None
    evidence_validation_passed: bool
    citation_validation_passed: bool
    retrieval_results: list[dict[str, Any]]
    automated_checks: dict[str, bool] = field(default_factory=dict)
    evaluation_outcome: str = "fail"
    human_review_note: str = (
        "Automated checks verify schema, ID grounding, and keyword relevance only; "
        "semantic causal accuracy requires human engineering review."
    )


DEFAULT_EVALUATION_SCENARIOS: tuple[EvaluationScenario, ...] = (
    EvaluationScenario(
        name="database_connection_pool_exhaustion",
        log_filename="eval_db_pool.log",
        log_lines=[
            "2026-12-10 10:00:01 INFO billing-service Service started",
            "2026-12-10 10:01:02 ERROR billing-service Connection pool exhausted (active=50/50)",
            "2026-12-10 10:01:04 ERROR billing-service Connection pool exhausted (active=50/50)",
            "2026-12-10 10:01:06 CRITICAL billing-service PostgreSQL pool timeout acquiring connection",
            "2026-12-10 10:01:08 ERROR billing-service Connection pool exhausted (active=50/50)",
        ],
        runbook_filename="db_pool_eval_runbook.md",
        runbook_text=(
            "PostgreSQL connection pool exhaustion occurs when uncommitted transactions or traffic spikes "
            "consume all pool_size connections. Inspect pg_stat_activity and configure statement_timeout."
        ),
        expected_root_cause="PostgreSQL connection pool exhausted due to saturated pool connections or long-running transactions.",
        expected_root_cause_keywords=("pool", "connection", "exhaust"),
        expected_recommendation_keywords=("pool", "pg_stat_activity", "timeout", "connection"),
        expected_category="connectivity",
    ),
    EvaluationScenario(
        name="payment_service_dependency_timeout",
        log_filename="eval_payment_gateway.log",
        log_lines=[
            "2026-12-10 11:00:01 INFO payment-service Payment worker ready",
            "2026-12-10 11:01:01 ERROR payment-service Upstream stripe-gateway request timed out after 10000ms",
            "2026-12-10 11:01:03 ERROR payment-service Upstream stripe-gateway request timed out after 10000ms",
            "2026-12-10 11:01:05 ERROR payment-service Upstream stripe-gateway request timed out after 10000ms",
            "2026-12-10 11:01:07 CRITICAL payment-service Circuit breaker opened for upstream payment provider",
        ],
        runbook_filename="payment_timeout_eval_runbook.md",
        runbook_text=(
            "Upstream payment gateway timeouts trigger payment-service circuit breakers. "
            "Verify provider latency, configure bounded HTTP timeouts, and enable retry with backoff."
        ),
        expected_root_cause="External payment provider dependency timeout causing circuit breaker activation.",
        expected_root_cause_keywords=("timeout", "payment", "upstream", "gateway", "provider"),
        expected_recommendation_keywords=("timeout", "circuit", "retry", "provider", "gateway", "latency"),
        expected_category="connectivity",
    ),
    EvaluationScenario(
        name="multi_service_cascading_failure",
        log_filename="eval_cascading_failure.log",
        log_lines=[
            "2026-12-10 12:00:01 INFO auth-service Token verification healthy",
            "2026-12-10 12:01:01 CRITICAL auth-service Redis session store connection refused ECONNREFUSED",
            "2026-12-10 12:01:03 ERROR auth-service Redis session store connection refused ECONNREFUSED",
            "2026-12-10 12:01:04 ERROR auth-service Redis session store connection refused ECONNREFUSED",
            "2026-12-10 12:01:06 ERROR api-gateway Upstream auth-service returned 504 gateway timeout",
            "2026-12-10 12:01:08 ERROR api-gateway Upstream auth-service returned 504 gateway timeout",
            "2026-12-10 12:01:10 CRITICAL order-service Checkout failed due to auth-service 504 timeout",
        ],
        runbook_filename="cascading_failure_eval_runbook.md",
        runbook_text=(
            "When auth-service loses connectivity to Redis session store, downstream api-gateway and "
            "order-service suffer cascading 504 timeouts. Restore Redis health first, then verify auth-service."
        ),
        expected_root_cause="Redis session store failure in auth-service cascading into api-gateway and order-service timeouts.",
        expected_root_cause_keywords=("redis", "auth-service", "cascad", "timeout", "connection"),
        expected_recommendation_keywords=("redis", "auth", "timeout", "circuit", "session", "health"),
        expected_category="connectivity",
    ),
)


def evaluate_investigation(
    scenario: EvaluationScenario,
    investigation: InvestigationRead,
) -> EvaluationReport:
    """Run deterministic grounding, citation, and relevance checks on an InvestigationRead."""
    evidence = investigation.evidence or {}
    observed_ids = {
        str(item.get("entry_id"))
        for item in evidence.get("observed_log_evidence", [])
        if item.get("entry_id")
    }
    cited_evidence = evidence.get("cited_supporting_evidence", [])
    evidence_valid = bool(observed_ids or evidence.get("observed_log_evidence")) and all(
        (item.get("entry_id") is None or str(item.get("entry_id")) in observed_ids)
        for item in cited_evidence
    )

    retrieved_chunks = evidence.get("retrieved_knowledge_chunks", [])
    retrieved_doc_ids = {str(chunk.get("document_id")) for chunk in retrieved_chunks if chunk.get("document_id")}
    cited_sources = evidence.get("knowledge_sources_used", [])
    citations_valid = all(
        str(src.get("document_id")) in retrieved_doc_ids for src in cited_sources
    )

    retrieval_relevant = (
        True
        if scenario.runbook_filename is None
        else any(
            chunk.get("filename") == scenario.runbook_filename for chunk in retrieved_chunks
        )
    )

    confidence = evidence.get("confidence_score")
    confidence_valid = isinstance(confidence, (int, float)) and 0.0 <= float(confidence) <= 1.0

    root_cause_text = (investigation.probable_root_cause or "").lower()
    explanation_text = (investigation.explanation or "").lower()
    combined_analysis = f"{root_cause_text} {explanation_text}"
    root_cause_relevant = any(
        kw.lower() in combined_analysis for kw in scenario.expected_root_cause_keywords
    )

    rec_text = " ".join(
        str(rec.get("step", "") if isinstance(rec, dict) else rec)
        for rec in (investigation.recommendations or [])
    ).lower()
    recommendations_relevant = bool(investigation.recommendations) and any(
        kw.lower() in rec_text for kw in scenario.expected_recommendation_keywords
    )

    no_unsupported_claims = evidence_valid and citations_valid

    checks = {
        "completed_status": investigation.status == "completed",
        "root_cause_relevant": root_cause_relevant,
        "evidence_valid": evidence_valid,
        "citation_correct": citations_valid,
        "retrieval_relevant": retrieval_relevant,
        "confidence_valid": confidence_valid,
        "recommendations_relevant": recommendations_relevant,
        "unsupported_claims_avoided": no_unsupported_claims,
    }

    passed_count = sum(1 for v in checks.values() if v)
    if passed_count == len(checks):
        outcome = "pass"
    elif checks["completed_status"] and checks["evidence_valid"] and checks["citation_correct"]:
        outcome = "partial"
    else:
        outcome = "fail"

    return EvaluationReport(
        scenario_name=scenario.name,
        expected_root_cause=scenario.expected_root_cause,
        generated_root_cause=investigation.probable_root_cause,
        evidence_validation_passed=evidence_valid,
        citation_validation_passed=citations_valid,
        retrieval_results=[
            {
                "filename": c.get("filename"),
                "chunk_index": c.get("chunk_index"),
                "similarity_score": c.get("similarity_score"),
            }
            for c in retrieved_chunks
        ],
        automated_checks=checks,
        evaluation_outcome=outcome,
    )

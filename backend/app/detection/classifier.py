"""Incident grouping and severity classification from detected anomaly signals."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from app.detection.anomaly_detector import AnomalySignal

IncidentSeverity = Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]

_SIGNAL_CATEGORY_MAP: dict[str, str] = {
    "connection_timeout": "connectivity",
    "error_rate_spike": "error_spike",
    "service_error_frequency": "error_spike",
    "repeated_error_pattern": "repeated_error",
    "log_volume_spike": "traffic_anomaly",
}


@dataclass(frozen=True)
class ClassifiedIncident:
    """Grouped and classified incident candidate ready for persistence or merge."""

    title: str
    description: str
    severity: IncidentSeverity
    category: str
    source_service: str | None
    first_detected_at: datetime
    last_detected_at: datetime
    occurrence_count: int
    confidence_score: float
    evidence: dict[str, Any] = field(default_factory=dict)


def _compute_severity_and_confidence(signals: list[AnomalySignal], entry_count: int) -> tuple[IncidentSeverity, float]:
    """Score severity (CRITICAL/HIGH/MEDIUM/LOW) and confidence from signal traits."""
    has_critical = any(s.has_critical for s in signals)
    has_timeout = any(s.signal_type == "connection_timeout" for s in signals)
    max_z = max(s.z_score for s in signals)
    signal_types = {s.signal_type for s in signals}

    score = 0
    if has_critical:
        score += 3
    if has_timeout:
        score += 2
    if entry_count >= 10:
        score += 2
    elif entry_count >= 4:
        score += 1
    if max_z >= 2.5 or len(signal_types) >= 2:
        score += 2
    elif max_z >= 1.8:
        score += 1

    # Temporal concentration check: tightly clustered events carry higher urgency.
    first_ts = min(s.window_start for s in signals)
    last_ts = max(s.window_end for s in signals)
    span_seconds = max(1.0, (last_ts - first_ts).total_seconds())
    if entry_count >= 4 and span_seconds <= 120.0:
        score += 1

    if score >= 7 or (has_critical and entry_count >= 3):
        severity: IncidentSeverity = "CRITICAL"
    elif score >= 4:
        severity = "HIGH"
    elif score >= 2:
        severity = "MEDIUM"
    else:
        severity = "LOW"

    # Keep small-dataset confidence conservative instead of reporting inflated certainty.
    size_factor = min(1.0, max(0.35, entry_count / 6.0))
    raw_conf = 0.45 + min(0.35, max_z * 0.1) + min(0.15, (len(signals) - 1) * 0.08)
    confidence = round(min(0.98, max(0.30, raw_conf * size_factor + 0.15)), 2)
    return severity, confidence


def _build_title_and_description(
    category: str, service: str | None, signals: list[AnomalySignal], occurrence_count: int
) -> tuple[str, str]:
    svc_label = service or "platform"
    if category == "connectivity":
        title = f"Connection timeout & pool degradation in {svc_label}"
    elif category == "error_spike":
        title = f"Elevated error rate detected in {svc_label}"
    elif category == "repeated_error":
        pattern = signals[0].details.get("pattern", "repeated error")
        title = f"Repeated error pattern in {svc_label}: {str(pattern)[:80]}"
    else:
        title = f"Abnormal log volume spike in {svc_label}"

    signal_summary = ", ".join(sorted({s.signal_type for s in signals}))
    description = (
        f"Detected {occurrence_count} supporting log event(s) for {svc_label} "
        f"across signal(s): {signal_summary}."
    )
    return title[:255], description


class RuleBasedIncidentClassifier:
    """Groups related anomaly signals and assigns severity, category, and evidence."""

    def classify(
        self, signals: list[AnomalySignal], log_file_id: UUID | None = None
    ) -> list[ClassifiedIncident]:
        """Group signals by (service_name, category) to prevent duplicate incidents."""
        if not signals:
            return []

        grouped: dict[tuple[str | None, str], list[AnomalySignal]] = {}
        for signal in signals:
            category = _SIGNAL_CATEGORY_MAP.get(signal.signal_type, "error_spike")
            key = (signal.service_name, category)
            grouped.setdefault(key, []).append(signal)

        incidents: list[ClassifiedIncident] = []
        for (service_name, category), group_signals in grouped.items():
            unique_entry_ids: list[str] = []
            seen_ids: set[str] = set()
            sample_messages: list[str] = []

            for sig in group_signals:
                for entry_id in sig.supporting_entry_ids:
                    str_id = str(entry_id)
                    if str_id not in seen_ids:
                        seen_ids.add(str_id)
                        unique_entry_ids.append(str_id)
                for msg in sig.sample_messages:
                    if msg not in sample_messages and len(sample_messages) < 5:
                        sample_messages.append(msg)

            count_candidates = [
                int(sig.observed_value)
                for sig in group_signals
                if sig.metric_name != "service_error_rate"
            ]
            occurrence_count = max(len(unique_entry_ids), max(count_candidates, default=0), 1)
            severity, confidence = _compute_severity_and_confidence(group_signals, len(unique_entry_ids) or 1)
            title, description = _build_title_and_description(
                category, service_name, group_signals, occurrence_count
            )

            evidence: dict[str, Any] = {
                "log_file_ids": [str(log_file_id)] if log_file_id else [],
                "log_entry_ids": unique_entry_ids[:100],
                "sample_messages": sample_messages,
                "signals": [
                    {
                        "signal_type": s.signal_type,
                        "metric_name": s.metric_name,
                        "observed_value": s.observed_value,
                        "baseline_value": s.baseline_value,
                        "z_score": s.z_score,
                        "details": s.details,
                    }
                    for s in group_signals
                ],
            }

            incidents.append(
                ClassifiedIncident(
                    title=title,
                    description=description,
                    severity=severity,
                    category=category,
                    source_service=service_name,
                    first_detected_at=min(s.window_start for s in group_signals),
                    last_detected_at=max(s.window_end for s in group_signals),
                    occurrence_count=occurrence_count,
                    confidence_score=confidence,
                    evidence=evidence,
                )
            )

        return incidents

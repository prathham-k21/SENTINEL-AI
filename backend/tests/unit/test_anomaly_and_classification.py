"""Unit tests for statistical anomaly detection and incident classification."""

from datetime import datetime, timedelta, timezone
import uuid

from app.db.models.log_entry import LogEntry
from app.detection.anomaly_detector import StatisticalAnomalyDetector
from app.detection.classifier import RuleBasedIncidentClassifier


def _make_entry(
    offset_minutes: int,
    level: str,
    service: str | None,
    message: str,
) -> LogEntry:
    base = datetime(2026, 12, 10, 10, 0, 0, tzinfo=timezone.utc)
    ts = base + timedelta(minutes=offset_minutes)
    return LogEntry(
        id=uuid.uuid4(),
        log_file_id=uuid.uuid4(),
        timestamp=ts,
        created_at=ts,
        service_name=service,
        log_level=level,
        message=message,
        source="app",
        entry_metadata={},
    )


def test_anomaly_detector_and_classifier_detect_and_group_incidents() -> None:
    """Detects timeouts, repeated errors, and service spikes, grouping into classified incidents."""
    entries: list[LogEntry] = []
    # Baseline normal traffic across minutes 0..3
    for m in range(4):
        entries.append(_make_entry(m, "INFO", "auth-service", "Token verified"))
        entries.append(_make_entry(m, "INFO", "payment-service", "Healthcheck ok"))

    # Spike + repeated DB timeouts in minute 4
    for _ in range(5):
        entries.append(
            _make_entry(4, "ERROR", "payment-service", "Database connection timeout after 5000ms")
        )
    entries.append(
        _make_entry(4, "CRITICAL", "payment-service", "Connection pool exhausted on primary DB")
    )

    detector = StatisticalAnomalyDetector()
    signals = detector.detect_from_entries(entries)
    signal_types = {s.signal_type for s in signals}

    assert "connection_timeout" in signal_types
    assert "service_error_frequency" in signal_types
    assert "repeated_error_pattern" in signal_types
    assert "error_rate_spike" in signal_types

    classifier = RuleBasedIncidentClassifier()
    incidents = classifier.classify(signals, log_file_id=uuid.uuid4())
    assert len(incidents) >= 1
    # Payment service connectivity incident should be CRITICAL due to CRITICAL + timeout + repetition
    connectivity = [i for i in incidents if i.category == "connectivity"]
    assert len(connectivity) == 1
    assert connectivity[0].severity == "CRITICAL"
    assert connectivity[0].source_service == "payment-service"
    assert len(connectivity[0].evidence["log_entry_ids"]) >= 5


def test_small_dataset_handling_avoids_spurious_anomalies() -> None:
    """Tiny healthy datasets must not crash or emit meaningless high-confidence incidents."""
    entries = [
        _make_entry(0, "INFO", "api", "Startup complete"),
        _make_entry(1, "INFO", "api", "Listening on 8000"),
    ]
    detector = StatisticalAnomalyDetector()
    signals = detector.detect_from_entries(entries)
    assert signals == []
    assert detector.detect_from_entries([]) == []

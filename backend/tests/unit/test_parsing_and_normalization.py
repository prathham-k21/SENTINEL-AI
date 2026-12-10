"""Unit tests for streaming log parsing and field normalization."""

from datetime import timezone
import json
from pathlib import Path

from app.detection.normalizer import LogNormalizer, normalize_log_level, normalize_timestamp
from app.detection.parser import StreamingLogParser


def test_plain_text_parsing_and_normalization(tmp_path: Path) -> None:
    """Standard and unstructured plain-text log lines parse and normalize cleanly."""
    log_path = tmp_path / "app.log"
    log_path.write_text(
        "\n".join(
            [
                "2026-12-10 10:01:01 INFO payment-service Payment service started",
                "2026-12-10 10:01:03 ERROR payment-service Database connection timeout",
                "2026-12-10 10:01:05 WARN payment-service Connection pool exhausted",
                "Unstructured line without timestamp or level",
            ]
        ),
        encoding="utf-8",
    )

    parser = StreamingLogParser()
    normalizer = LogNormalizer()
    raw_records = parser.parse_file(log_path, "log")
    assert len(raw_records) == 4

    normalized = [normalizer.normalize(r) for r in raw_records]
    assert normalized[0].log_level == "INFO"
    assert normalized[0].service_name == "payment-service"
    assert normalized[0].timestamp is not None
    assert normalized[0].timestamp.tzinfo == timezone.utc

    assert normalized[1].log_level == "ERROR"
    assert normalized[2].log_level == "WARNING"
    assert normalized[3].log_level == "UNKNOWN"
    assert normalized[3].timestamp is None
    assert normalized[3].message == "Unstructured line without timestamp or level"


def test_json_parsing_with_inconsistent_keys_and_malformed_json(tmp_path: Path) -> None:
    """JSON array logs normalize inconsistent field aliases; malformed JSON reports parse_error."""
    json_path = tmp_path / "events.json"
    json_path.write_text(
        json.dumps(
            {
                "logs": [
                    {
                        "@timestamp": "2026-12-10T10:05:00Z",
                        "severity": "fatal",
                        "app": "billing-api",
                        "msg": "Out of memory",
                        "host": "node-1",
                        "request_id": "req-99",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    parser = StreamingLogParser()
    normalizer = LogNormalizer()
    records = parser.parse_file(json_path, "json")
    assert len(records) == 1
    norm = normalizer.normalize(records[0])
    assert norm.log_level == "CRITICAL"
    assert norm.service_name == "billing-api"
    assert norm.source == "node-1"
    assert norm.metadata["request_id"] == "req-99"

    bad_json = tmp_path / "broken.json"
    bad_json.write_text("{not valid json", encoding="utf-8")
    bad_records = parser.parse_file(bad_json, "json")
    assert len(bad_records) == 1
    assert bad_records[0].parse_error is not None


def test_jsonl_streaming_with_malformed_lines(tmp_path: Path) -> None:
    """JSONL parser yields valid objects and reports malformed lines without crashing."""
    jsonl_path = tmp_path / "stream.jsonl"
    jsonl_path.write_text(
        "\n".join(
            [
                '{"ts": 1765360861, "lvl": "err", "component": "orders", "log": "Timeout"}',
                "{corrupted line",
                '["not-an-object"]',
                '{"time": "2026-12-10 10:02:00", "level": "debug", "message": "Cache hit"}',
            ]
        ),
        encoding="utf-8",
    )

    parser = StreamingLogParser()
    normalizer = LogNormalizer()
    records = parser.parse_file(jsonl_path, "jsonl")
    assert len(records) == 4
    assert records[0].parse_error is None
    assert records[1].parse_error is not None
    assert records[2].parse_error is not None
    assert records[3].parse_error is None

    first = normalizer.normalize(records[0])
    assert first.log_level == "ERROR"
    assert first.service_name == "orders"
    assert first.timestamp is not None


def test_timestamp_and_level_normalization_edge_cases() -> None:
    """Verify canonical level mapping and timestamp parsing edge cases."""
    assert normalize_log_level("WARN") == "WARNING"
    assert normalize_log_level("fatal") == "CRITICAL"
    assert normalize_log_level("nonexistent") == "UNKNOWN"
    assert normalize_log_level(None, "Something failed ERROR in worker") == "ERROR"

    assert normalize_timestamp(None) is None
    assert normalize_timestamp("not-a-date") is None
    ts_ms = normalize_timestamp(1765360861000)
    assert ts_ms is not None and ts_ms.tzinfo == timezone.utc

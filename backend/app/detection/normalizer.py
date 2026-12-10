"""Log entry normalization into canonical timestamps, levels, and fields."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
import re
from typing import Any

from app.detection.parser import RawParsedRecord
from app.utils.timestamps import ensure_utc

CANONICAL_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL", "UNKNOWN"}

_LEVEL_ALIASES: dict[str, str] = {
    "TRACE": "DEBUG",
    "DBG": "DEBUG",
    "DEBUG": "DEBUG",
    "INFO": "INFO",
    "INFORMATION": "INFO",
    "NOTICE": "INFO",
    "WARN": "WARNING",
    "WARNING": "WARNING",
    "ERR": "ERROR",
    "ERROR": "ERROR",
    "SEVERE": "ERROR",
    "CRIT": "CRITICAL",
    "CRITICAL": "CRITICAL",
    "FATAL": "CRITICAL",
    "ALERT": "CRITICAL",
    "EMERG": "CRITICAL",
    "EMERGENCY": "CRITICAL",
}

_TIMESTAMP_KEYS = ("timestamp", "ts", "time", "@timestamp", "datetime", "created_at", "date")
_LEVEL_KEYS = ("log_level", "level", "severity", "lvl", "priority")
_SERVICE_KEYS = ("service_name", "service", "app", "application", "component", "module")
_MESSAGE_KEYS = ("message", "msg", "log", "error", "detail", "summary")
_SOURCE_KEYS = ("source", "logger", "logger_name", "host", "hostname", "file")

_TIMESTAMP_FORMATS = (
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M:%S.%f",
    "%Y-%m-%d %H:%M:%S,%f",
    "%Y/%m/%d %H:%M:%S",
    "%Y/%m/%d %H:%M:%S.%f",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%dT%H:%M:%S.%f",
)

_EMBEDDED_LEVEL_RE = re.compile(
    r"\b(CRITICAL|FATAL|ERROR|WARN(?:ING)?|INFO|DEBUG)\b", re.IGNORECASE
)


@dataclass(frozen=True)
class NormalizedLogRecord:
    """Canonical log entry ready for LogEntry persistence."""

    timestamp: datetime | None
    service_name: str | None
    log_level: str
    message: str
    source: str | None
    metadata: dict[str, Any] = field(default_factory=dict)


def normalize_log_level(raw_level: object, fallback_message: str = "") -> str:
    """Map heterogeneous log level strings to the canonical 6-value set."""
    if raw_level is not None:
        cleaned = str(raw_level).strip().upper()
        if cleaned in _LEVEL_ALIASES:
            return _LEVEL_ALIASES[cleaned]

    if fallback_message:
        if match := _EMBEDDED_LEVEL_RE.search(fallback_message):
            token = match.group(1).upper()
            return _LEVEL_ALIASES.get(token, "UNKNOWN")

    return "UNKNOWN"


def normalize_timestamp(raw_ts: object) -> datetime | None:
    """Parse ISO-8601, common log timestamps, or epoch numbers into UTC datetime."""
    if raw_ts is None or raw_ts == "":
        return None

    if isinstance(raw_ts, (int, float)):
        # Heuristic: treat values > 1e12 as milliseconds.
        seconds = float(raw_ts) / 1000.0 if raw_ts > 1e12 else float(raw_ts)
        try:
            return datetime.fromtimestamp(seconds, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None

    text = str(raw_ts).strip()
    if not text:
        return None

    iso_candidate = text.replace(",", ".")
    if iso_candidate.endswith("Z"):
        iso_candidate = iso_candidate[:-1] + "+00:00"
    try:
        return ensure_utc(datetime.fromisoformat(iso_candidate))
    except ValueError:
        pass

    for fmt in _TIMESTAMP_FORMATS:
        try:
            return ensure_utc(datetime.strptime(text, fmt))
        except ValueError:
            continue

    return None


def _pop_first(fields: dict[str, Any], keys: tuple[str, ...]) -> Any:
    """Retrieve and remove the first matching key (case-insensitive) from fields."""
    lower_map = {k.lower(): k for k in fields}
    for key in keys:
        if key in fields:
            return fields.pop(key)
        if key in lower_map:
            return fields.pop(lower_map[key])
    return None


class LogNormalizer:
    """Normalizes RawParsedRecord objects into canonical NormalizedLogRecord instances."""

    def normalize(self, record: RawParsedRecord) -> NormalizedLogRecord:
        """Extract canonical fields and retain remaining structured attributes in metadata."""
        fields = dict(record.fields)

        raw_ts = _pop_first(fields, _TIMESTAMP_KEYS)
        raw_level = _pop_first(fields, _LEVEL_KEYS)
        raw_service = _pop_first(fields, _SERVICE_KEYS)
        raw_message = _pop_first(fields, _MESSAGE_KEYS)
        raw_source = _pop_first(fields, _SOURCE_KEYS)

        message = str(raw_message).strip() if raw_message is not None else record.raw_line.strip()
        if not message:
            message = record.raw_line.strip() or "<empty log message>"

        timestamp = normalize_timestamp(raw_ts)
        log_level = normalize_log_level(raw_level, fallback_message=message if raw_level is None else "")
        service_name = str(raw_service).strip()[:128] if raw_service not in (None, "") else None
        source = str(raw_source).strip()[:255] if raw_source not in (None, "") else None

        metadata: dict[str, Any] = {"line_number": record.line_number}
        if raw_ts is not None and timestamp is None:
            metadata["unparsed_timestamp"] = str(raw_ts)
        for key, value in fields.items():
            metadata[str(key)] = value

        return NormalizedLogRecord(
            timestamp=timestamp,
            service_name=service_name,
            log_level=log_level,
            message=message,
            source=source,
            metadata=metadata,
        )

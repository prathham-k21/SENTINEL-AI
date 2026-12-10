"""Streaming log parsers for .log, .txt, .json, and .jsonl files."""

from collections.abc import Iterator
from dataclasses import dataclass, field
import json
from pathlib import Path
import re
from typing import Any

# Matches: 2026-12-10 10:01:03 ERROR payment-service Database connection timeout
_STANDARD_LOG_RE = re.compile(
    r"^(?P<timestamp>\d{4}[-/]\d{2}[-/]\d{2}[T\s]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?(?:Z|[+-]\d{2}:?\d{2})?)"
    r"\s+\[?(?P<level>[A-Za-z]+)\]?"
    r"(?:\s+(?P<service>[A-Za-z0-9_.-]+)(?::|\s+-)?\s+|\s+)"
    r"(?P<message>.+)$"
)
# Matches bracketed or level-first lines: [ERROR] [auth-service] Invalid token
_LEVEL_PREFIX_RE = re.compile(
    r"^\[?(?P<level>TRACE|DEBUG|INFO|NOTICE|WARN|WARNING|ERR|ERROR|CRIT|CRITICAL|FATAL|ALERT|EMERG)\]?"
    r"(?:\s+\[(?P<service>[A-Za-z0-9_.-]+)\]|\s+(?P<service_bare>[A-Za-z0-9_.-]+):)?"
    r"\s+(?P<message>.+)$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class RawParsedRecord:
    """Intermediate representation of a parsed log line prior to normalization."""

    raw_line: str
    line_number: int
    fields: dict[str, Any] = field(default_factory=dict)
    parse_error: str | None = None


def _parse_plain_text_line(line: str, line_number: int) -> RawParsedRecord:
    """Parse a plain-text log line or embedded JSON line."""
    stripped = line.strip()
    if stripped.startswith("{") and stripped.endswith("}"):
        try:
            obj = json.loads(stripped)
            if isinstance(obj, dict):
                return RawParsedRecord(raw_line=stripped, line_number=line_number, fields=obj)
        except json.JSONDecodeError:
            pass

    if match := _STANDARD_LOG_RE.match(stripped):
        return RawParsedRecord(
            raw_line=stripped,
            line_number=line_number,
            fields={
                "timestamp": match.group("timestamp"),
                "log_level": match.group("level"),
                "service_name": match.group("service"),
                "message": match.group("message"),
            },
        )

    if match := _LEVEL_PREFIX_RE.match(stripped):
        service = match.group("service") or match.group("service_bare")
        return RawParsedRecord(
            raw_line=stripped,
            line_number=line_number,
            fields={
                "log_level": match.group("level"),
                "service_name": service,
                "message": match.group("message"),
            },
        )

    return RawParsedRecord(
        raw_line=stripped,
        line_number=line_number,
        fields={"message": stripped},
    )


def _iter_jsonl_records(file_path: Path) -> Iterator[RawParsedRecord]:
    """Stream JSON Lines records one line at a time."""
    with file_path.open("r", encoding="utf-8", errors="replace") as handle:
        for line_number, line in enumerate(handle, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                parsed = json.loads(stripped)
            except json.JSONDecodeError as exc:
                yield RawParsedRecord(
                    raw_line=stripped,
                    line_number=line_number,
                    parse_error=f"Malformed JSONL record: {exc.msg}",
                )
                continue

            if not isinstance(parsed, dict):
                yield RawParsedRecord(
                    raw_line=stripped,
                    line_number=line_number,
                    parse_error="JSONL line must decode to a JSON object.",
                )
                continue

            yield RawParsedRecord(raw_line=stripped, line_number=line_number, fields=parsed)


def _iter_json_records(file_path: Path) -> Iterator[RawParsedRecord]:
    """Parse a JSON file containing a list of log objects or a wrapper dict."""
    with file_path.open("r", encoding="utf-8", errors="replace") as handle:
        try:
            payload = json.load(handle)
        except json.JSONDecodeError as exc:
            yield RawParsedRecord(
                raw_line="",
                line_number=1,
                parse_error=f"Malformed JSON document: {exc.msg}",
            )
            return

    if isinstance(payload, dict):
        for key in ("logs", "entries", "records", "items"):
            if isinstance(payload.get(key), list):
                payload = payload[key]
                break
        else:
            payload = [payload]

    if not isinstance(payload, list):
        yield RawParsedRecord(
            raw_line="",
            line_number=1,
            parse_error="JSON document must be an object or array of log objects.",
        )
        return

    for idx, item in enumerate(payload, start=1):
        if not isinstance(item, dict):
            yield RawParsedRecord(
                raw_line=str(item)[:500],
                line_number=idx,
                parse_error="JSON log entry must be an object.",
            )
            continue
        yield RawParsedRecord(
            raw_line=json.dumps(item, ensure_ascii=False),
            line_number=idx,
            fields=item,
        )


def _iter_text_records(file_path: Path) -> Iterator[RawParsedRecord]:
    """Stream plain-text .log/.txt lines incrementally."""
    with file_path.open("r", encoding="utf-8", errors="replace") as handle:
        for line_number, line in enumerate(handle, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            yield _parse_plain_text_line(stripped, line_number)


class StreamingLogParser:
    """Dispatches log files by extension and yields RawParsedRecord items."""

    def iter_parse_file(self, file_path: Path, file_type: str) -> Iterator[RawParsedRecord]:
        """Yield parsed records incrementally for .log, .txt, .json, and .jsonl files."""
        ext = file_type.lower().lstrip(".")
        if ext == "jsonl":
            yield from _iter_jsonl_records(file_path)
        elif ext == "json":
            yield from _iter_json_records(file_path)
        else:
            yield from _iter_text_records(file_path)

    def parse_file(self, file_path: Path, file_type: str | None = None) -> list[RawParsedRecord]:
        """Materialize parsed records for a log file."""
        resolved_type = file_type or file_path.suffix.lstrip(".")
        return list(self.iter_parse_file(file_path, resolved_type))

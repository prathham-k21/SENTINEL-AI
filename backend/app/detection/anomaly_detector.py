"""Statistical anomaly detection over normalized log entries using Pandas and NumPy."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import re
from typing import Any
from uuid import UUID

import numpy as np
import pandas as pd

from app.db.models.log_entry import LogEntry

_UUID_RE = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I)
_IP_RE = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")
_NUM_RE = re.compile(r"\b\d+\b")
_TIMEOUT_RE = re.compile(
    r"(?:timeout|timed\s*out|connection\s+pool\s+exhausted|connection\s+refused|"
    r"econnrefused|etimedout|504\s+gateway|socket\s+hang\s+up|deadlock)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class DetectorConfig:
    """Configurable thresholds for statistical and pattern-based anomaly detection."""

    min_entries_for_volume_spike: int = 8
    min_error_spike_count: int = 3
    z_score_threshold: float = 1.8
    min_service_error_count: int = 3
    service_error_rate_threshold: float = 0.25
    min_repeated_error_count: int = 3
    min_timeout_count: int = 2
    bucket_freq: str = "1min"


@dataclass(frozen=True)
class AnomalySignal:
    """Detected statistical or pattern anomaly backed by supporting log entry IDs."""

    signal_type: str
    service_name: str | None
    window_start: datetime
    window_end: datetime
    metric_name: str
    observed_value: float
    baseline_value: float
    z_score: float
    supporting_entry_ids: list[UUID] = field(default_factory=list)
    has_critical: bool = False
    sample_messages: list[str] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)


def _normalize_pattern(message: str) -> str:
    """Collapse variable IDs, IPs, and numbers to group repeated error templates."""
    masked = _UUID_RE.sub("<UUID>", message)
    masked = _IP_RE.sub("<IP>", masked)
    masked = _NUM_RE.sub("<NUM>", masked)
    return re.sub(r"\s+", " ", masked).strip()[:200]


def _to_utc(value: pd.Timestamp) -> datetime:
    dt = value.to_pydatetime()
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _build_dataframe(entries: list[LogEntry]) -> pd.DataFrame:
    rows = []
    for entry in entries:
        ts = entry.timestamp or entry.created_at
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        level = (entry.log_level or "UNKNOWN").upper()
        rows.append(
            {
                "id": entry.id,
                "ts": pd.Timestamp(ts),
                "service_name": entry.service_name or "unknown-service",
                "raw_service": entry.service_name,
                "log_level": level,
                "is_error": level in {"ERROR", "CRITICAL"},
                "is_critical": level == "CRITICAL",
                "message": entry.message,
            }
        )
    df = pd.DataFrame(rows)
    df["ts"] = pd.to_datetime(df["ts"], utc=True)
    return df.sort_values("ts")


class StatisticalAnomalyDetector:
    """Detects error spikes, service error anomalies, repeated errors, timeouts, and volume spikes."""

    def __init__(self, config: DetectorConfig | None = None) -> None:
        self._cfg = config or DetectorConfig()

    def detect_from_entries(self, entries: list[LogEntry]) -> list[AnomalySignal]:
        """Analyze a collection of normalized LogEntry rows and emit AnomalySignals."""
        if not entries:
            return []

        df = _build_dataframe(entries)
        signals: list[AnomalySignal] = []

        signals.extend(self._detect_error_spikes(df))
        signals.extend(self._detect_service_error_frequency(df))
        signals.extend(self._detect_repeated_errors(df))
        signals.extend(self._detect_timeout_patterns(df))
        signals.extend(self._detect_volume_spikes(df))

        return signals

    def _detect_error_spikes(self, df: pd.DataFrame) -> list[AnomalySignal]:
        err_df = df[df["is_error"]]
        if len(err_df) < self._cfg.min_error_spike_count:
            return []

        buckets = err_df.set_index("ts").resample(self._cfg.bucket_freq).size()
        counts = buckets.to_numpy(dtype=float)

        # Concentrated single/two-bucket burst on small dataset
        if len(counts) < 3:
            total_ratio = float(len(err_df)) / float(len(df))
            if total_ratio >= 0.30 or bool(err_df["is_critical"].any()):
                raw_svcs = [str(s) for s in err_df["raw_service"].dropna().unique()]
                resolved_svc = raw_svcs[0] if len(raw_svcs) == 1 else None
                return [
                    AnomalySignal(
                        signal_type="error_rate_spike",
                        service_name=resolved_svc,
                        window_start=_to_utc(err_df["ts"].min()),
                        window_end=_to_utc(err_df["ts"].max()),
                        metric_name="error_count_burst",
                        observed_value=float(len(err_df)),
                        baseline_value=round(float(len(df)) * 0.1, 2),
                        z_score=round(min(4.0, total_ratio * 5.0), 2),
                        supporting_entry_ids=list(err_df["id"]),
                        has_critical=bool(err_df["is_critical"].any()),
                        sample_messages=list(err_df["message"].head(3)),
                        details={"total_entries": int(len(df)), "error_ratio": round(total_ratio, 3)},
                    )
                ]
            return []

        mean = float(np.mean(counts))
        std = float(np.std(counts, ddof=0))
        signals: list[AnomalySignal] = []

        for bucket_ts, count in buckets.items():
            if count < self._cfg.min_error_spike_count:
                continue
            z_score = (float(count) - mean) / std if std > 0 else (2.5 if count >= mean * 2 else 0.0)
            if z_score < self._cfg.z_score_threshold:
                continue

            win_start = _to_utc(bucket_ts)
            win_end = win_start + timedelta(minutes=1)
            slice_df = err_df[(err_df["ts"] >= bucket_ts) & (err_df["ts"] < bucket_ts + pd.Timedelta(minutes=1))]
            raw_svcs = [str(s) for s in slice_df["raw_service"].dropna().unique()]
            resolved_svc = raw_svcs[0] if len(raw_svcs) == 1 else None
            signals.append(
                AnomalySignal(
                    signal_type="error_rate_spike",
                    service_name=resolved_svc,
                    window_start=win_start,
                    window_end=win_end,
                    metric_name="errors_per_minute",
                    observed_value=float(count),
                    baseline_value=round(mean, 2),
                    z_score=round(float(z_score), 2),
                    supporting_entry_ids=list(slice_df["id"]),
                    has_critical=bool(slice_df["is_critical"].any()),
                    sample_messages=list(slice_df["message"].head(3)),
                    details={"bucket_mean": round(mean, 2), "bucket_std": round(std, 2)},
                )
            )
        return signals

    def _detect_service_error_frequency(self, df: pd.DataFrame) -> list[AnomalySignal]:
        grouped = df.groupby("service_name", dropna=False).agg(
            total=("id", "count"),
            errors=("is_error", "sum"),
            criticals=("is_critical", "sum"),
        )
        if grouped.empty:
            return []

        grouped["error_rate"] = grouped["errors"] / grouped["total"]
        rates = grouped["error_rate"].to_numpy(dtype=float)
        baseline_rate = float(np.mean(rates))
        std_rate = float(np.std(rates, ddof=0))

        signals: list[AnomalySignal] = []
        for service_name, row in grouped.iterrows():
            err_count = int(row["errors"])
            err_rate = float(row["error_rate"])
            if err_count < self._cfg.min_service_error_count:
                continue

            z_score = (err_rate - baseline_rate) / std_rate if std_rate > 0 else 0.0
            if err_rate < self._cfg.service_error_rate_threshold and z_score < self._cfg.z_score_threshold:
                continue

            svc_err_df = df[(df["service_name"] == service_name) & df["is_error"]]
            resolved_svc = None if service_name == "unknown-service" else str(service_name)
            signals.append(
                AnomalySignal(
                    signal_type="service_error_frequency",
                    service_name=resolved_svc,
                    window_start=_to_utc(svc_err_df["ts"].min()),
                    window_end=_to_utc(svc_err_df["ts"].max()),
                    metric_name="service_error_rate",
                    observed_value=round(err_rate, 3),
                    baseline_value=round(baseline_rate, 3),
                    z_score=round(max(float(z_score), err_rate * 4.0), 2),
                    supporting_entry_ids=list(svc_err_df["id"]),
                    has_critical=int(row["criticals"]) > 0,
                    sample_messages=list(svc_err_df["message"].head(3)),
                    details={
                        "service_total_entries": int(row["total"]),
                        "service_error_count": err_count,
                    },
                )
            )
        return signals

    def _detect_repeated_errors(self, df: pd.DataFrame) -> list[AnomalySignal]:
        candidate_df = df[df["log_level"].isin(["ERROR", "CRITICAL", "WARNING"])].copy()
        if len(candidate_df) < self._cfg.min_repeated_error_count:
            return []

        candidate_df["pattern"] = candidate_df["message"].map(_normalize_pattern)
        signals: list[AnomalySignal] = []

        for (service_name, pattern), group in candidate_df.groupby(["service_name", "pattern"]):
            if len(group) < self._cfg.min_repeated_error_count:
                continue
            # Require at least one ERROR/CRITICAL or high warning repetition
            if not bool(group["is_error"].any()) and len(group) < self._cfg.min_repeated_error_count + 2:
                continue

            resolved_svc = None if service_name == "unknown-service" else str(service_name)
            signals.append(
                AnomalySignal(
                    signal_type="repeated_error_pattern",
                    service_name=resolved_svc,
                    window_start=_to_utc(group["ts"].min()),
                    window_end=_to_utc(group["ts"].max()),
                    metric_name="pattern_occurrences",
                    observed_value=float(len(group)),
                    baseline_value=1.0,
                    z_score=round(min(5.0, float(len(group)) / 2.0), 2),
                    supporting_entry_ids=list(group["id"]),
                    has_critical=bool(group["is_critical"].any()),
                    sample_messages=list(group["message"].head(3)),
                    details={"pattern": pattern},
                )
            )
        return signals

    def _detect_timeout_patterns(self, df: pd.DataFrame) -> list[AnomalySignal]:
        matched = df[
            df["log_level"].isin(["WARNING", "ERROR", "CRITICAL", "UNKNOWN"])
            & df["message"].str.contains(_TIMEOUT_RE, regex=True, na=False)
        ]
        if matched.empty:
            return []

        signals: list[AnomalySignal] = []
        for service_name, group in matched.groupby("service_name"):
            if len(group) < self._cfg.min_timeout_count and not bool(group["is_critical"].any()):
                continue

            resolved_svc = None if service_name == "unknown-service" else str(service_name)
            signals.append(
                AnomalySignal(
                    signal_type="connection_timeout",
                    service_name=resolved_svc,
                    window_start=_to_utc(group["ts"].min()),
                    window_end=_to_utc(group["ts"].max()),
                    metric_name="timeout_event_count",
                    observed_value=float(len(group)),
                    baseline_value=0.0,
                    z_score=round(min(5.0, 1.5 + float(len(group)) * 0.5), 2),
                    supporting_entry_ids=list(group["id"]),
                    has_critical=bool(group["is_critical"].any()),
                    sample_messages=list(group["message"].head(3)),
                    details={"timeout_count": int(len(group))},
                )
            )
        return signals

    def _detect_volume_spikes(self, df: pd.DataFrame) -> list[AnomalySignal]:
        if len(df) < self._cfg.min_entries_for_volume_spike:
            return []

        buckets = df.set_index("ts").resample(self._cfg.bucket_freq).size()
        if len(buckets) < 3:
            return []

        counts = buckets.to_numpy(dtype=float)
        mean = float(np.mean(counts))
        std = float(np.std(counts, ddof=0))
        if std <= 0:
            return []

        signals: list[AnomalySignal] = []
        for bucket_ts, count in buckets.items():
            z_score = (float(count) - mean) / std
            if z_score < self._cfg.z_score_threshold or count < max(5, mean * 1.8):
                continue

            win_start = _to_utc(bucket_ts)
            win_end = win_start + timedelta(minutes=1)
            slice_df = df[(df["ts"] >= bucket_ts) & (df["ts"] < bucket_ts + pd.Timedelta(minutes=1))]
            signals.append(
                AnomalySignal(
                    signal_type="log_volume_spike",
                    service_name=None,
                    window_start=win_start,
                    window_end=win_end,
                    metric_name="logs_per_minute",
                    observed_value=float(count),
                    baseline_value=round(mean, 2),
                    z_score=round(float(z_score), 2),
                    supporting_entry_ids=list(slice_df["id"].head(25)),
                    has_critical=bool(slice_df["is_critical"].any()),
                    sample_messages=list(slice_df["message"].head(3)),
                    details={"bucket_mean": round(mean, 2), "bucket_std": round(std, 2)},
                )
            )
        return signals

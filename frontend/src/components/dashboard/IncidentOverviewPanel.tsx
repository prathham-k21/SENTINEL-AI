import { AlertTriangle, ArrowRight } from "lucide-react";
import { Link } from "react-router-dom";
import type { IncidentRead } from "../../types/incidents";
import { formatTimestamp } from "../../utils/formatters";
import { EmptyState } from "../common/EmptyState";
import { SectionCard } from "../common/SectionCard";
import { SeverityBadge } from "../common/SeverityBadge";

interface IncidentOverviewPanelProps {
  incidents: IncidentRead[];
  severityCounts: Record<string, number>;
  totalIncidents: number;
  loading: boolean;
  error: string | null;
}

export function IncidentOverviewPanel({
  incidents,
  severityCounts,
  totalIncidents,
  loading,
  error,
}: IncidentOverviewPanelProps) {
  const buckets = [
    { key: "CRITICAL", label: "Critical", accent: "text-rose-400" },
    { key: "HIGH", label: "High", accent: "text-orange-400" },
    { key: "MEDIUM", label: "Medium", accent: "text-amber-400" },
    { key: "LOW", label: "Low", accent: "text-sky-400" },
  ];

  return (
    <SectionCard
      title="Incident Overview"
      subtitle={`Detected anomalies & severity distribution (${totalIncidents} total)`}
      actions={
        <Link
          to="/incidents"
          className="inline-flex items-center gap-1 text-xs font-medium text-sky-400 hover:text-sky-300"
        >
          <span>View all</span>
          <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
        </Link>
      }
    >
      <div className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
        {buckets.map((bucket) => (
          <div
            key={bucket.key}
            className="rounded-lg border border-borderSubtle bg-panel px-3 py-2.5"
          >
            <p className="text-[11px] uppercase tracking-wider text-slate-400">{bucket.label}</p>
            <p className={`mt-1 font-mono text-lg font-semibold ${bucket.accent}`}>
              {severityCounts[bucket.key] ?? 0}
            </p>
          </div>
        ))}
      </div>

      {error ? (
        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
          {error}
        </p>
      ) : loading && incidents.length === 0 ? (
        <p className="py-6 text-center text-xs text-slate-400">Loading incidents...</p>
      ) : incidents.length === 0 ? (
        <EmptyState
          icon={<AlertTriangle className="h-5 w-5" />}
          title="No incidents detected yet"
          description="Upload application log files on the Logs page to trigger statistical anomaly detection and incident classification."
        />
      ) : (
        <ul className="space-y-2.5">
          {incidents.slice(0, 5).map((incident) => (
            <li
              key={incident.id}
              className="flex items-start justify-between gap-3 rounded-lg border border-borderSubtle bg-panel px-3.5 py-2.5"
            >
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <SeverityBadge value={incident.severity} />
                  <span className="truncate text-xs font-medium text-slate-100">
                    {incident.title}
                  </span>
                </div>
                <p className="mt-1 truncate text-[11px] text-slate-400">
                  {incident.source_service ?? "platform"} · {incident.occurrence_count} occurrences
                  · {formatTimestamp(incident.last_detected_at)}
                </p>
              </div>
              <span className="shrink-0 rounded border border-borderSubtle bg-canvas px-2 py-0.5 font-mono text-[11px] text-slate-300">
                {incident.status}
              </span>
            </li>
          ))}
        </ul>
      )}
    </SectionCard>
  );
}

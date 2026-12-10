import { useCallback, useEffect, useState } from "react";
import { AlertOctagon, CheckCircle2, RotateCcw, XCircle } from "lucide-react";
import { EmptyState } from "../components/common/EmptyState";
import { SectionCard } from "../components/common/SectionCard";
import { SeverityBadge } from "../components/common/SeverityBadge";
import {
  extractApiErrorMessage,
  fetchIncidentDetail,
  fetchIncidents,
  transitionIncidentStatus,
} from "../services/api";
import type { IncidentRead } from "../types/incidents";
import { formatTimestamp } from "../utils/formatters";

type LifecycleAction = "resolve" | "dismiss" | "reopen";

export function Incidents() {
  const [incidents, setIncidents] = useState<IncidentRead[]>([]);
  const [severityCounts, setSeverityCounts] = useState<Record<string, number>>({});
  const [total, setTotal] = useState<number>(0);
  const [severityFilter, setSeverityFilter] = useState<string>("");
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const [selectedIncident, setSelectedIncident] = useState<IncidentRead | null>(null);
  const [detailLoading, setDetailLoading] = useState<boolean>(false);
  const [pendingAction, setPendingAction] = useState<LifecycleAction | null>(null);
  const [transitioning, setTransitioning] = useState<boolean>(false);

  const loadIncidents = useCallback(
    async (keepSelectedId?: string) => {
      setLoading(true);
      setError(null);
      try {
        const data = await fetchIncidents({
          limit: 50,
          offset: 0,
          severity: severityFilter || undefined,
          status: statusFilter || undefined,
        });
        setIncidents(data.items);
        setTotal(data.pagination.total);
        setSeverityCounts(data.severity_counts);

        const targetId = keepSelectedId;
        setSelectedIncident((prev) => {
          const activeId = targetId ?? prev?.id;
          if (activeId) {
            return data.items.find((item) => item.id === activeId) ?? data.items[0] ?? null;
          }
          return data.items[0] ?? null;
        });
      } catch (err) {
        setError(extractApiErrorMessage(err, "Failed to load incidents."));
      } finally {
        setLoading(false);
      }
    },
    [severityFilter, statusFilter]
  );

  useEffect(() => {
    void loadIncidents();
  }, [loadIncidents]);

  async function handleSelectIncident(incidentId: string) {
    setDetailLoading(true);
    setPendingAction(null);
    try {
      const detail = await fetchIncidentDetail(incidentId);
      setSelectedIncident(detail);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to load incident details."));
    } finally {
      setDetailLoading(false);
    }
  }

  async function handleConfirmTransition() {
    if (!selectedIncident || !pendingAction) return;
    setTransitioning(true);
    setError(null);
    try {
      const updated = await transitionIncidentStatus(selectedIncident.id, pendingAction);
      setSelectedIncident(updated);
      setPendingAction(null);
      await loadIncidents(updated.id);
    } catch (err) {
      setError(extractApiErrorMessage(err, `Failed to ${pendingAction} incident.`));
    } finally {
      setTransitioning(false);
    }
  }

  const canResolveOrDismiss =
    selectedIncident && (selectedIncident.status === "open" || selectedIncident.status === "investigating");
  const canReopen =
    selectedIncident && (selectedIncident.status === "resolved" || selectedIncident.status === "dismissed");

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        {[
          { key: "CRITICAL", label: "Critical", accent: "text-rose-400" },
          { key: "HIGH", label: "High", accent: "text-orange-400" },
          { key: "MEDIUM", label: "Medium", accent: "text-amber-400" },
          { key: "LOW", label: "Low", accent: "text-sky-400" },
        ].map((bucket) => (
          <div
            key={bucket.key}
            className="rounded-xl border border-borderSubtle bg-surface px-4 py-3"
          >
            <p className="text-[11px] uppercase tracking-wider text-slate-400">{bucket.label}</p>
            <p className={`mt-1 font-mono text-2xl font-semibold ${bucket.accent}`}>
              {severityCounts[bucket.key] ?? 0}
            </p>
          </div>
        ))}
      </div>

      <div className="grid gap-6 lg:grid-cols-5">
        <div className="lg:col-span-3">
          <SectionCard
            title="Detected Incidents"
            subtitle={`${total} incident(s) matching current filters`}
            actions={
              <div className="flex flex-wrap items-center gap-2">
                <select
                  aria-label="Filter incidents by status"
                  value={statusFilter}
                  onChange={(e) => {
                    setStatusFilter(e.target.value);
                    setSelectedIncident(null);
                    setPendingAction(null);
                  }}
                  className="rounded-lg border border-borderSubtle bg-panel px-2.5 py-1.5 text-xs text-slate-200"
                >
                  <option value="">All statuses</option>
                  <option value="open">open</option>
                  <option value="investigating">investigating</option>
                  <option value="resolved">resolved</option>
                  <option value="dismissed">dismissed</option>
                </select>

                <select
                  aria-label="Filter incidents by severity"
                  value={severityFilter}
                  onChange={(e) => {
                    setSeverityFilter(e.target.value);
                    setSelectedIncident(null);
                    setPendingAction(null);
                  }}
                  className="rounded-lg border border-borderSubtle bg-panel px-2.5 py-1.5 text-xs text-slate-200"
                >
                  <option value="">All severities</option>
                  <option value="CRITICAL">CRITICAL</option>
                  <option value="HIGH">HIGH</option>
                  <option value="MEDIUM">MEDIUM</option>
                  <option value="LOW">LOW</option>
                </select>
              </div>
            }
          >
            {error ? (
              <p className="mb-3 rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-300">
                {error}
              </p>
            ) : null}

            {loading && incidents.length === 0 ? (
              <p className="py-6 text-center text-xs text-slate-400">Loading incidents...</p>
            ) : incidents.length === 0 ? (
              <EmptyState
                icon={<AlertOctagon className="h-5 w-5" />}
                title="No incidents detected"
                description="Ingest application logs on the Logs page or adjust filters to inspect incidents."
              />
            ) : (
              <ul className="space-y-2.5">
                {incidents.map((incident) => {
                  const isSelected = selectedIncident?.id === incident.id;
                  return (
                    <li key={incident.id}>
                      <button
                        type="button"
                        onClick={() => void handleSelectIncident(incident.id)}
                        className={`w-full rounded-lg border px-4 py-3 text-left transition-colors ${
                          isSelected
                            ? "border-sky-500/40 bg-sky-500/10"
                            : "border-borderSubtle bg-panel hover:border-slate-600"
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <div className="flex min-w-0 items-center gap-2">
                            <SeverityBadge value={incident.severity} />
                            <span className="truncate text-xs font-semibold text-slate-100">
                              {incident.title}
                            </span>
                          </div>
                          <div className="flex shrink-0 items-center gap-2">
                            <span className="rounded border border-borderSubtle bg-canvas px-1.5 py-0.5 font-mono text-[10px] text-slate-300">
                              {incident.status}
                            </span>
                            <span className="font-mono text-[11px] text-slate-400">
                              {incident.occurrence_count}x
                            </span>
                          </div>
                        </div>
                        <div className="mt-1.5 flex flex-wrap gap-3 text-[11px] text-slate-400">
                          <span>Service: {incident.source_service ?? "platform"}</span>
                          <span>Category: {incident.category ?? "—"}</span>
                          <span>Detected: {formatTimestamp(incident.last_detected_at)}</span>
                        </div>
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </SectionCard>
        </div>

        <div className="lg:col-span-2">
          <SectionCard title="Incident Evidence" subtitle="Lifecycle actions and supporting evidence">
            {detailLoading ? (
              <p className="py-6 text-center text-xs text-slate-400">Loading evidence...</p>
            ) : !selectedIncident ? (
              <EmptyState
                icon={<AlertOctagon className="h-5 w-5" />}
                title="Select an incident"
                description="Choose an incident from the list to inspect detection timestamps, occurrence counts, and supporting log evidence."
              />
            ) : (
              <div className="space-y-4 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <SeverityBadge value={selectedIncident.severity} />
                    <span
                      className={`rounded border px-2 py-0.5 font-mono text-[11px] ${
                        selectedIncident.status === "resolved"
                          ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                          : selectedIncident.status === "dismissed"
                            ? "border-slate-600 bg-slate-800 text-slate-300"
                            : "border-amber-500/30 bg-amber-500/10 text-amber-300"
                      }`}
                    >
                      status: {selectedIncident.status}
                    </span>
                    {selectedIncident.confidence_score !== null ? (
                      <span className="font-mono text-[11px] text-slate-400">
                        Confidence: {(selectedIncident.confidence_score * 100).toFixed(0)}%
                      </span>
                    ) : null}
                  </div>
                </div>

                {/* Controlled Lifecycle Actions */}
                <div className="flex flex-wrap items-center gap-2 border-y border-borderSubtle py-3">
                  {canResolveOrDismiss ? (
                    <>
                      <button
                        type="button"
                        disabled={transitioning}
                        onClick={() => setPendingAction("resolve")}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/35 bg-emerald-500/10 px-3 py-1.5 text-[11px] font-medium text-emerald-300 hover:bg-emerald-500/20 disabled:opacity-50"
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Resolve</span>
                      </button>
                      <button
                        type="button"
                        disabled={transitioning}
                        onClick={() => setPendingAction("dismiss")}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-slate-600 bg-panel px-3 py-1.5 text-[11px] font-medium text-slate-300 hover:bg-slate-800 disabled:opacity-50"
                      >
                        <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Dismiss</span>
                      </button>
                    </>
                  ) : null}
                  {canReopen ? (
                    <button
                      type="button"
                      disabled={transitioning}
                      onClick={() => setPendingAction("reopen")}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-sky-500/35 bg-sky-500/10 px-3 py-1.5 text-[11px] font-medium text-sky-300 hover:bg-sky-500/20 disabled:opacity-50"
                    >
                      <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Reopen</span>
                    </button>
                  ) : null}
                </div>

                {pendingAction ? (
                  <div className="rounded-lg border border-amber-500/35 bg-amber-500/10 p-3 text-xs text-amber-100">
                    <p className="font-medium">
                      Confirm action: {pendingAction} this incident?
                    </p>
                    <p className="mt-0.5 text-[11px] text-amber-200/80">
                      Investigation history will be preserved.
                    </p>
                    <div className="mt-2.5 flex gap-2">
                      <button
                        type="button"
                        disabled={transitioning}
                        onClick={() => void handleConfirmTransition()}
                        className="rounded bg-amber-400 px-3 py-1 text-[11px] font-semibold text-slate-950 hover:bg-amber-300 disabled:opacity-50"
                      >
                        {transitioning ? "Updating..." : `Confirm ${pendingAction}`}
                      </button>
                      <button
                        type="button"
                        disabled={transitioning}
                        onClick={() => setPendingAction(null)}
                        className="rounded border border-borderSubtle bg-panel px-3 py-1 text-[11px] text-slate-200 hover:bg-slate-800"
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                ) : null}

                <div>
                  <h3 className="text-sm font-semibold text-slate-100">{selectedIncident.title}</h3>
                  {selectedIncident.description ? (
                    <p className="mt-1 text-slate-400">{selectedIncident.description}</p>
                  ) : null}
                </div>

                <dl className="grid grid-cols-2 gap-2 rounded-lg border border-borderSubtle bg-panel p-3 text-[11px]">
                  <div>
                    <dt className="text-slate-400">Service</dt>
                    <dd className="font-mono text-slate-100">
                      {selectedIncident.source_service ?? "platform"}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-slate-400">Occurrences</dt>
                    <dd className="font-mono text-slate-100">{selectedIncident.occurrence_count}</dd>
                  </div>
                  <div>
                    <dt className="text-slate-400">First Detected</dt>
                    <dd className="font-mono text-slate-300">
                      {formatTimestamp(selectedIncident.first_detected_at)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-slate-400">Last Detected</dt>
                    <dd className="font-mono text-slate-300">
                      {formatTimestamp(selectedIncident.last_detected_at)}
                    </dd>
                  </div>
                </dl>

                {selectedIncident.evidence.sample_messages &&
                selectedIncident.evidence.sample_messages.length > 0 ? (
                  <div>
                    <p className="mb-1.5 text-[11px] font-medium uppercase tracking-wider text-slate-400">
                      Supporting Log Samples
                    </p>
                    <ul className="space-y-1.5">
                      {selectedIncident.evidence.sample_messages.map((msg, idx) => (
                        <li
                          key={idx}
                          className="rounded border border-borderSubtle bg-canvas p-2 font-mono text-[11px] text-slate-200"
                        >
                          {msg}
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}

                {selectedIncident.evidence.signals &&
                selectedIncident.evidence.signals.length > 0 ? (
                  <div>
                    <p className="mb-1.5 text-[11px] font-medium uppercase tracking-wider text-slate-400">
                      Anomaly Signals
                    </p>
                    <ul className="space-y-1.5">
                      {selectedIncident.evidence.signals.map((sig, idx) => (
                        <li
                          key={`${sig.signal_type}-${idx}`}
                          className="rounded border border-borderSubtle bg-panel px-2.5 py-2 font-mono text-[11px] text-slate-300"
                        >
                          {sig.signal_type}: {sig.metric_name}={sig.observed_value} (baseline{" "}
                          {sig.baseline_value}, z={sig.z_score})
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}
              </div>
            )}
          </SectionCard>
        </div>
      </div>
    </div>
  );
}

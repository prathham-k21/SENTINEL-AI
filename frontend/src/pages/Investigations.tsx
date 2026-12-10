import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  BookOpen,
  Bot,
  Clock,
  Download,
  FileText,
  History,
  Play,
  SearchCheck,
  ShieldAlert,
} from "lucide-react";
import { EmptyState } from "../components/common/EmptyState";
import { SectionCard } from "../components/common/SectionCard";
import { SeverityBadge } from "../components/common/SeverityBadge";
import {
  exportInvestigationReport,
  extractApiErrorMessage,
  fetchIncidents,
  fetchInvestigationDetail,
  fetchInvestigations,
  runInvestigation,
} from "../services/api";
import type { IncidentRead } from "../types/incidents";
import type { InvestigationRead } from "../types/investigations";
import { formatTimestamp } from "../utils/formatters";

export function Investigations() {
  const [incidents, setIncidents] = useState<IncidentRead[]>([]);
  const [incidentsLoading, setIncidentsLoading] = useState<boolean>(true);
  const [selectedIncidentId, setSelectedIncidentId] = useState<string | null>(null);

  const [history, setHistory] = useState<InvestigationRead[]>([]);
  const [historyLoading, setHistoryLoading] = useState<boolean>(false);
  const [activeReport, setActiveReport] = useState<InvestigationRead | null>(null);

  const [running, setRunning] = useState<boolean>(false);
  const [elapsedSeconds, setElapsedSeconds] = useState<number>(0);
  const [exporting, setExporting] = useState<"markdown" | "json" | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!running) {
      setElapsedSeconds(0);
      return;
    }
    const timer = window.setInterval(() => {
      setElapsedSeconds((prev) => prev + 1);
    }, 1000);
    return () => window.clearInterval(timer);
  }, [running]);

  const loadIncidents = useCallback(async () => {
    setIncidentsLoading(true);
    setError(null);
    try {
      const resp = await fetchIncidents({ limit: 50, offset: 0 });
      setIncidents(resp.items);
      if (resp.items.length > 0) {
        setSelectedIncidentId((prev) => prev ?? resp.items[0]?.id ?? null);
      }
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to load incidents."));
    } finally {
      setIncidentsLoading(false);
    }
  }, []);

  const loadHistory = useCallback(async (incidentId: string, selectNewest: boolean = true) => {
    setHistoryLoading(true);
    try {
      const resp = await fetchInvestigations({ incident_id: incidentId, limit: 20, offset: 0 });
      setHistory(resp.items);
      if (selectNewest) {
        setActiveReport(resp.items[0] ?? null);
      }
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to load investigation history."));
    } finally {
      setHistoryLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadIncidents();
  }, [loadIncidents]);

  useEffect(() => {
    if (!selectedIncidentId) {
      setHistory([]);
      setActiveReport(null);
      return;
    }
    void loadHistory(selectedIncidentId, true);
  }, [selectedIncidentId, loadHistory]);

  async function handleRunInvestigation() {
    if (!selectedIncidentId || running) return;
    setRunning(true);
    setError(null);
    try {
      const result = await runInvestigation(selectedIncidentId, { include_rag: true });
      setActiveReport(result);
      await loadHistory(selectedIncidentId, false);
    } catch (err) {
      setError(extractApiErrorMessage(err, "AI investigation failed."));
      await loadHistory(selectedIncidentId, true);
    } finally {
      setRunning(false);
    }
  }

  async function handleSelectHistoryItem(investigationId: string) {
    setError(null);
    try {
      const report = await fetchInvestigationDetail(investigationId);
      setActiveReport(report);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to load investigation report."));
    }
  }

  async function handleExport(format: "markdown" | "json") {
    if (!activeReport || activeReport.status !== "completed") return;
    setExporting(format);
    setError(null);
    try {
      const file = await exportInvestigationReport(activeReport.id, format);
      const blob = new Blob([file.content], { type: file.contentType });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = file.filename;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(extractApiErrorMessage(err, `Failed to export ${format} report.`));
    } finally {
      setExporting(null);
    }
  }

  const selectedIncident = incidents.find((item) => item.id === selectedIncidentId) ?? null;
  const resolutionSteps =
    activeReport?.recommendations.filter((r) => r.type === "resolution") ?? [];
  const preventiveSteps =
    activeReport?.recommendations.filter((r) => r.type === "preventive") ?? [];

  return (
    <div className="space-y-6">
      <div className="grid gap-6 lg:grid-cols-5">
        <div className="space-y-6 lg:col-span-2">
          <SectionCard
            title="Select Incident"
            subtitle="Choose a detected incident to investigate with LangGraph + Ollama"
          >
            {incidentsLoading && incidents.length === 0 ? (
              <p className="py-6 text-center text-xs text-slate-400">Loading incidents...</p>
            ) : incidents.length === 0 ? (
              <EmptyState
                icon={<ShieldAlert className="h-5 w-5" />}
                title="No incidents available"
                description="Ingest logs on the Logs page to detect incidents before running an AI investigation."
              />
            ) : (
              <div className="space-y-4">
                <ul className="max-h-72 space-y-2 overflow-y-auto pr-1">
                  {incidents.map((incident) => {
                    const isSelected = incident.id === selectedIncidentId;
                    return (
                      <li key={incident.id}>
                        <button
                          type="button"
                          onClick={() => setSelectedIncidentId(incident.id)}
                          className={`w-full rounded-lg border px-3.5 py-2.5 text-left transition-colors ${
                            isSelected
                              ? "border-sky-500/40 bg-sky-500/10"
                              : "border-borderSubtle bg-panel hover:border-slate-600"
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <SeverityBadge value={incident.severity} />
                            <span className="font-mono text-[11px] text-slate-400">
                              {incident.source_service ?? "platform"} · {incident.status}
                            </span>
                          </div>
                          <p className="mt-1.5 truncate text-xs font-medium text-slate-100">
                            {incident.title}
                          </p>
                        </button>
                      </li>
                    );
                  })}
                </ul>

                <button
                  type="button"
                  disabled={!selectedIncident || running}
                  onClick={() => void handleRunInvestigation()}
                  className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-sky-500 px-4 py-2.5 text-xs font-semibold text-slate-950 hover:bg-sky-400 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <Play className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>
                    {running
                      ? `Investigating (${elapsedSeconds}s elapsed)...`
                      : "Investigate Incident"}
                  </span>
                </button>
              </div>
            )}
          </SectionCard>

          {selectedIncidentId ? (
            <SectionCard
              title="Investigation History"
              subtitle="Revisit previous completed or failed runs"
            >
              {historyLoading && history.length === 0 ? (
                <p className="py-4 text-center text-xs text-slate-400">Loading history...</p>
              ) : history.length === 0 ? (
                <p className="py-4 text-center text-xs text-slate-400">
                  No investigations run for this incident yet.
                </p>
              ) : (
                <ul className="space-y-2">
                  {history.map((item) => {
                    const isCurrent = activeReport?.id === item.id;
                    return (
                      <li key={item.id}>
                        <button
                          type="button"
                          onClick={() => void handleSelectHistoryItem(item.id)}
                          className={`flex w-full items-center justify-between gap-2 rounded-lg border px-3 py-2 text-left text-xs ${
                            isCurrent
                              ? "border-sky-500/40 bg-sky-500/10"
                              : "border-borderSubtle bg-panel hover:border-slate-600"
                          }`}
                        >
                          <div className="flex min-w-0 items-center gap-2">
                            <History className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                            <span className="truncate font-mono text-[11px] text-slate-200">
                              {formatTimestamp(item.created_at)}
                            </span>
                          </div>
                          <span
                            className={`rounded border px-2 py-0.5 font-mono text-[10px] uppercase ${
                              item.status === "completed"
                                ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                                : item.status === "failed"
                                  ? "border-rose-500/30 bg-rose-500/10 text-rose-300"
                                  : "border-amber-500/30 bg-amber-500/10 text-amber-300"
                            }`}
                          >
                            {item.status}
                          </span>
                        </button>
                      </li>
                    );
                  })}
                </ul>
              )}
            </SectionCard>
          ) : null}
        </div>

        <div className="lg:col-span-3">
          <SectionCard
            title="Investigation Report"
            subtitle="Observed evidence separated from AI-generated hypotheses and advisory actions"
            actions={
              activeReport?.status === "completed" ? (
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={exporting !== null}
                    onClick={() => void handleExport("markdown")}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-borderSubtle bg-panel px-2.5 py-1.5 text-[11px] font-medium text-slate-200 hover:border-slate-600 disabled:opacity-50"
                  >
                    <Download className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>{exporting === "markdown" ? "Exporting..." : "Export Markdown"}</span>
                  </button>
                  <button
                    type="button"
                    disabled={exporting !== null}
                    onClick={() => void handleExport("json")}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-borderSubtle bg-panel px-2.5 py-1.5 text-[11px] font-medium text-slate-200 hover:border-slate-600 disabled:opacity-50"
                  >
                    <Download className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>{exporting === "json" ? "Exporting..." : "Export JSON"}</span>
                  </button>
                </div>
              ) : null
            }
          >
            {error ? (
              <div className="mb-4 flex items-start gap-2 rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-200">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" aria-hidden="true" />
                <span>{error}</span>
              </div>
            ) : null}

            {running ? (
              <div className="space-y-2 rounded-lg border border-sky-500/30 bg-sky-500/10 p-6 text-center text-xs text-sky-200">
                <div className="inline-flex items-center gap-2 font-medium">
                  <Clock className="h-4 w-4" aria-hidden="true" />
                  <span>Running LangGraph investigation · Elapsed: {elapsedSeconds}s</span>
                </div>
                <p className="text-[11px] text-sky-200/80">
                  Loading log evidence, querying Qdrant runbooks, and running local Ollama CPU
                  inference. You can browse other incidents while avoiding duplicate submissions.
                </p>
              </div>
            ) : !activeReport ? (
              <EmptyState
                icon={<SearchCheck className="h-5 w-5" />}
                title="No investigation report selected"
                description="Select an incident on the left and click Investigate Incident to generate an evidence-grounded root cause analysis."
              />
            ) : activeReport.status === "failed" ? (
              <div className="space-y-4 text-xs">
                <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-4 text-rose-200">
                  <p className="font-semibold">Investigation Failed</p>
                  <p className="mt-1">
                    {String(activeReport.execution_metadata?.error ?? "Unknown execution error.")}
                  </p>
                </div>
                <div className="flex flex-wrap gap-4 font-mono text-[11px] text-slate-400">
                  <span>Model: {activeReport.model_name ?? "—"}</span>
                  <span>Created: {formatTimestamp(activeReport.created_at)}</span>
                  <span>ID: {activeReport.id}</span>
                </div>
              </div>
            ) : (
              <div className="space-y-6 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-borderSubtle bg-panel px-4 py-2.5 font-mono text-[11px] text-slate-300">
                  <span>Model: {activeReport.model_name ?? "—"}</span>
                  <span>
                    Confidence:{" "}
                    {activeReport.evidence.confidence_score !== undefined
                      ? `${Math.round(activeReport.evidence.confidence_score * 100)}%`
                      : "—"}
                  </span>
                  <span>Completed: {formatTimestamp(activeReport.completed_at)}</span>
                </div>

                {/* AI-Generated Hypotheses Section */}
                <div className="space-y-4 rounded-xl border border-sky-500/25 bg-sky-500/5 p-4">
                  <div className="flex items-center gap-2 text-sky-300">
                    <Bot className="h-4 w-4" aria-hidden="true" />
                    <h3 className="text-xs font-semibold uppercase tracking-wider">
                      AI-Generated Analysis (Advisory — Verify Against Evidence)
                    </h3>
                  </div>

                  {activeReport.evidence.incident_summary ? (
                    <div>
                      <p className="text-[11px] font-medium uppercase text-slate-400">
                        Incident Summary
                      </p>
                      <p className="mt-1 leading-relaxed text-slate-200">
                        {activeReport.evidence.incident_summary}
                      </p>
                    </div>
                  ) : null}

                  <div>
                    <p className="text-[11px] font-medium uppercase text-slate-400">
                      Probable Root Cause
                    </p>
                    <p className="mt-1 font-medium text-slate-100">
                      {activeReport.probable_root_cause ?? "—"}
                    </p>
                  </div>

                  <div>
                    <p className="text-[11px] font-medium uppercase text-slate-400">
                      Root Cause Explanation
                    </p>
                    <p className="mt-1 whitespace-pre-wrap leading-relaxed text-slate-200">
                      {activeReport.explanation ?? "—"}
                    </p>
                  </div>

                  {activeReport.evidence.impact_assessment ? (
                    <div>
                      <p className="text-[11px] font-medium uppercase text-slate-400">
                        Impact Assessment
                      </p>
                      <p className="mt-1 leading-relaxed text-slate-200">
                        {activeReport.evidence.impact_assessment}
                      </p>
                    </div>
                  ) : null}

                  {resolutionSteps.length > 0 ? (
                    <div>
                      <p className="text-[11px] font-medium uppercase text-slate-400">
                        Recommended Resolution Steps (Human-Verified)
                      </p>
                      <ol className="mt-1.5 list-inside list-decimal space-y-1 text-slate-200">
                        {resolutionSteps.map((rec, idx) => (
                          <li key={idx}>{rec.step}</li>
                        ))}
                      </ol>
                    </div>
                  ) : null}

                  {preventiveSteps.length > 0 ? (
                    <div>
                      <p className="text-[11px] font-medium uppercase text-slate-400">
                        Preventive Measures
                      </p>
                      <ul className="mt-1.5 list-inside list-disc space-y-1 text-slate-300">
                        {preventiveSteps.map((rec, idx) => (
                          <li key={idx}>{rec.step}</li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                </div>

                {/* Observed Evidence & RAG Sources Section */}
                <div className="space-y-4 rounded-xl border border-borderSubtle bg-panel p-4">
                  <div className="flex items-center gap-2 text-emerald-300">
                    <FileText className="h-4 w-4" aria-hidden="true" />
                    <h3 className="text-xs font-semibold uppercase tracking-wider">
                      Observed Supporting Evidence &amp; Retrieved Knowledge Sources
                    </h3>
                  </div>

                  {activeReport.evidence.cited_supporting_evidence &&
                  activeReport.evidence.cited_supporting_evidence.length > 0 ? (
                    <div>
                      <p className="mb-1.5 text-[11px] font-medium uppercase text-slate-400">
                        Cited Evidence Observations
                      </p>
                      <ul className="space-y-1.5">
                        {activeReport.evidence.cited_supporting_evidence.map((ev, idx) => (
                          <li
                            key={idx}
                            className="rounded border border-borderSubtle bg-canvas px-3 py-2 text-slate-200"
                          >
                            {ev.entry_id ? (
                              <span className="mr-2 font-mono text-[10px] text-sky-300">
                                [{ev.entry_id}]
                              </span>
                            ) : null}
                            <span>{ev.observation}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  ) : null}

                  {activeReport.evidence.observed_log_evidence &&
                  activeReport.evidence.observed_log_evidence.length > 0 ? (
                    <div>
                      <p className="mb-1.5 text-[11px] font-medium uppercase text-slate-400">
                        Observed Log Entries ({activeReport.evidence.observed_log_evidence.length})
                      </p>
                      <ul className="max-h-48 space-y-1 overflow-y-auto">
                        {activeReport.evidence.observed_log_evidence.map((log, idx) => (
                          <li
                            key={`${log.entry_id ?? "sample"}-${idx}`}
                            className="rounded border border-borderSubtle bg-canvas px-2.5 py-1.5 font-mono text-[11px] text-slate-300"
                          >
                            <span className="text-slate-500">{log.log_level ?? "LOG"}</span>{" "}
                            <span className="text-sky-300">{log.service_name ?? "—"}</span>:{" "}
                            {log.message}
                          </li>
                        ))}
                      </ul>
                    </div>
                  ) : null}

                  <div>
                    <div className="mb-1.5 flex items-center gap-1.5 text-[11px] font-medium uppercase text-slate-400">
                      <BookOpen className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>
                        Retrieved Knowledge Sources (
                        {activeReport.evidence.retrieved_knowledge_chunks?.length ?? 0})
                      </span>
                    </div>
                    {activeReport.evidence.retrieved_knowledge_chunks &&
                    activeReport.evidence.retrieved_knowledge_chunks.length > 0 ? (
                      <ul className="space-y-2">
                        {activeReport.evidence.retrieved_knowledge_chunks.map((chunk) => (
                          <li
                            key={`${chunk.document_id}-${chunk.chunk_index}`}
                            className="rounded border border-borderSubtle bg-canvas p-3"
                          >
                            <div className="flex items-center justify-between font-mono text-[11px]">
                              <span className="text-sky-300">
                                {chunk.filename} (chunk #{chunk.chunk_index})
                              </span>
                              <span className="text-emerald-300">
                                score: {chunk.similarity_score.toFixed(4)}
                              </span>
                            </div>
                            <p className="mt-1 line-clamp-3 text-slate-300">{chunk.text}</p>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p className="text-slate-400">
                        No knowledge-base chunks were retrieved for this investigation.
                      </p>
                    )}
                  </div>
                </div>
              </div>
            )}
          </SectionCard>
        </div>
      </div>
    </div>
  );
}

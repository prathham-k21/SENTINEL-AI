import { useEffect, useState } from "react";
import { AlertTriangle, Database, FileText } from "lucide-react";
import { IncidentOverviewPanel } from "../components/dashboard/IncidentOverviewPanel";
import { RecentLogActivityPanel } from "../components/dashboard/RecentLogActivityPanel";
import { SystemStatusPanel } from "../components/dashboard/SystemStatusPanel";
import { extractApiErrorMessage, fetchIncidents, fetchLogFiles } from "../services/api";
import type { IncidentRead } from "../types/incidents";
import type { LogFileRead } from "../types/logs";
import type { HealthReadyResponse, SystemStatusResponse } from "../types/system";

interface DashboardProps {
  systemStatus: SystemStatusResponse | null;
  readiness: HealthReadyResponse | null;
  loading: boolean;
  error: string | null;
}

export function Dashboard({ systemStatus, readiness, loading, error }: DashboardProps) {
  const [logFiles, setLogFiles] = useState<LogFileRead[]>([]);
  const [totalLogFiles, setTotalLogFiles] = useState<number>(0);
  const [totalEntries, setTotalEntries] = useState<number>(0);
  const [incidents, setIncidents] = useState<IncidentRead[]>([]);
  const [totalIncidents, setTotalIncidents] = useState<number>(0);
  const [severityCounts, setSeverityCounts] = useState<Record<string, number>>({});
  const [activityLoading, setActivityLoading] = useState<boolean>(true);
  const [activityError, setActivityError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    async function loadSummary() {
      setActivityLoading(true);
      setActivityError(null);
      try {
        const [logsResp, incidentsResp] = await Promise.all([
          fetchLogFiles({ limit: 5, offset: 0 }),
          fetchIncidents({ limit: 5, offset: 0 }),
        ]);
        if (cancelled) return;
        setLogFiles(logsResp.items);
        setTotalLogFiles(logsResp.pagination.total);
        setTotalEntries(logsResp.total_entries_across_files);
        setIncidents(incidentsResp.items);
        setTotalIncidents(incidentsResp.pagination.total);
        setSeverityCounts(incidentsResp.severity_counts);
      } catch (err) {
        if (!cancelled) {
          setActivityError(extractApiErrorMessage(err, "Failed to load operational metrics."));
        }
      } finally {
        if (!cancelled) {
          setActivityLoading(false);
        }
      }
    }
    void loadSummary();
    return () => {
      cancelled = true;
    };
  }, [systemStatus?.timestamp]);

  const kpis = [
    {
      label: "Uploaded Log Files",
      value: totalLogFiles,
      icon: FileText,
      accent: "text-sky-400",
    },
    {
      label: "Processed Log Entries",
      value: totalEntries,
      icon: Database,
      accent: "text-emerald-400",
    },
    {
      label: "Detected Incidents",
      value: totalIncidents,
      icon: AlertTriangle,
      accent: totalIncidents > 0 ? "text-amber-400" : "text-slate-300",
    },
  ];

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-3">
        {kpis.map(({ label, value, icon: Icon, accent }) => (
          <div
            key={label}
            className="flex items-center justify-between rounded-xl border border-borderSubtle bg-surface px-5 py-4"
          >
            <div>
              <p className="text-xs text-slate-400">{label}</p>
              <p className={`mt-1 font-mono text-2xl font-semibold ${accent}`}>{value}</p>
            </div>
            <div className="rounded-lg border border-borderSubtle bg-panel p-2.5 text-slate-400">
              <Icon className="h-5 w-5" aria-hidden="true" />
            </div>
          </div>
        ))}
      </div>

      <SystemStatusPanel
        systemStatus={systemStatus}
        readiness={readiness}
        loading={loading}
        error={error}
      />

      <div className="grid gap-6 lg:grid-cols-2">
        <IncidentOverviewPanel
          incidents={incidents}
          severityCounts={severityCounts}
          totalIncidents={totalIncidents}
          loading={activityLoading}
          error={activityError}
        />
        <RecentLogActivityPanel
          logFiles={logFiles}
          totalFiles={totalLogFiles}
          loading={activityLoading}
          error={activityError}
        />
      </div>
    </div>
  );
}

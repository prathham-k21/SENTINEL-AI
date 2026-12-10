import { Cpu, Database, HardDrive, ServerCrash } from "lucide-react";
import type { HealthReadyResponse, SystemStatusResponse } from "../../types/system";
import { formatLatency, formatTimestamp } from "../../utils/formatters";
import { SectionCard } from "../common/SectionCard";
import { StatusBadge } from "../common/StatusBadge";

interface SystemStatusPanelProps {
  systemStatus: SystemStatusResponse | null;
  readiness: HealthReadyResponse | null;
  loading: boolean;
  error: string | null;
}

export function SystemStatusPanel({
  systemStatus,
  readiness,
  loading,
  error,
}: SystemStatusPanelProps) {
  if (error) {
    return (
      <SectionCard
        title="System Status"
        subtitle="Live telemetry from /health/ready and /api/v1/system/status"
      >
        <div className="flex items-start gap-3 rounded-lg border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-200">
          <ServerCrash className="mt-0.5 h-5 w-5 shrink-0 text-rose-400" aria-hidden="true" />
          <div>
            <p className="font-medium">Backend API Unreachable</p>
            <p className="mt-1 text-xs text-rose-300/90">{error}</p>
          </div>
        </div>
      </SectionCard>
    );
  }

  if (loading && !systemStatus) {
    return (
      <SectionCard title="System Status" subtitle="Querying backend dependencies...">
        <div className="grid gap-4 sm:grid-cols-3">
          {["PostgreSQL", "Qdrant", "Ollama"].map((name) => (
            <div
              key={name}
              className="rounded-lg border border-borderSubtle bg-panel p-4 text-xs text-slate-400"
            >
              Checking {name}...
            </div>
          ))}
        </div>
      </SectionCard>
    );
  }

  if (!systemStatus) {
    return null;
  }

  const postgres = systemStatus.dependencies.postgres;
  const qdrant = systemStatus.dependencies.qdrant;
  const ollama = systemStatus.dependencies.ollama;

  const cards = [
    {
      key: "postgres",
      name: "PostgreSQL",
      icon: Database,
      health: postgres,
      meta: readiness ? `Readiness: ${readiness.status}` : "Relational metadata store",
    },
    {
      key: "qdrant",
      name: "Qdrant Vector Store",
      icon: HardDrive,
      health: qdrant,
      meta: `${systemStatus.vector_store.host}:${systemStatus.vector_store.port} · ${systemStatus.vector_store.collection_name}`,
    },
    {
      key: "ollama",
      name: "Ollama LLM",
      icon: Cpu,
      health: ollama,
      meta: `Model: ${systemStatus.llm.default_model}`,
    },
  ];

  return (
    <SectionCard
      title="System Status"
      subtitle={`Environment: ${systemStatus.application.environment} · v${systemStatus.application.version}`}
      actions={
        <span className="font-mono text-[11px] text-slate-400">
          Updated {formatTimestamp(systemStatus.timestamp)}
        </span>
      }
    >
      <div className="grid gap-4 md:grid-cols-3">
        {cards.map(({ key, name, icon: Icon, health, meta }) => (
          <div key={key} className="rounded-lg border border-borderSubtle bg-panel p-4">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-sm font-medium text-slate-200">
                <Icon className="h-4 w-4 text-sky-400" aria-hidden="true" />
                <span>{name}</span>
              </div>
              {health ? <StatusBadge state={health.status} /> : null}
            </div>
            <p className="mt-2 truncate font-mono text-xs text-slate-400" title={meta}>
              {meta}
            </p>
            {health ? (
              <div className="mt-3 flex items-center justify-between border-t border-borderSubtle pt-2.5 text-xs text-slate-400">
                <span className="truncate pr-2" title={health.detail}>
                  {health.detail}
                </span>
                <span className="shrink-0 font-mono text-slate-300">
                  {formatLatency(health.latency_ms)}
                </span>
              </div>
            ) : null}
          </div>
        ))}
      </div>
    </SectionCard>
  );
}

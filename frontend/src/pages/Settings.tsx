import { SectionCard } from "../components/common/SectionCard";
import { getApiBaseUrl } from "../services/api";
import type { SystemStatusResponse } from "../types/system";

interface SettingsProps {
  systemStatus: SystemStatusResponse | null;
  error: string | null;
}

export function Settings({ systemStatus, error }: SettingsProps) {
  return (
    <div className="space-y-6">
      <SectionCard
        title="Runtime Configuration"
        subtitle="Non-secret backend and frontend connection settings resolved from environment variables"
      >
        {error ? (
          <p className="text-xs text-rose-300">
            Unable to load backend runtime configuration: {error}
          </p>
        ) : null}

        <dl className="grid gap-4 sm:grid-cols-2">
          <div className="rounded-lg border border-borderSubtle bg-panel p-4">
            <dt className="text-xs text-slate-400">Frontend API Base URL</dt>
            <dd className="mt-1 font-mono text-xs text-slate-100">{getApiBaseUrl()}</dd>
          </div>
          <div className="rounded-lg border border-borderSubtle bg-panel p-4">
            <dt className="text-xs text-slate-400">Ollama Endpoint</dt>
            <dd className="mt-1 font-mono text-xs text-slate-100">
              {systemStatus?.llm.base_url ?? "Unavailable"}
            </dd>
          </div>
          <div className="rounded-lg border border-borderSubtle bg-panel p-4">
            <dt className="text-xs text-slate-400">Configured LLM Model</dt>
            <dd className="mt-1 font-mono text-xs text-slate-100">
              {systemStatus?.llm.default_model ?? "Unavailable"}
            </dd>
          </div>
          <div className="rounded-lg border border-borderSubtle bg-panel p-4">
            <dt className="text-xs text-slate-400">Qdrant Collection</dt>
            <dd className="mt-1 font-mono text-xs text-slate-100">
              {systemStatus
                ? `${systemStatus.vector_store.host}:${systemStatus.vector_store.port}/${systemStatus.vector_store.collection_name}`
                : "Unavailable"}
            </dd>
          </div>
        </dl>
      </SectionCard>
    </div>
  );
}

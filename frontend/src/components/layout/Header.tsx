import { RefreshCw } from "lucide-react";
import { BRAND } from "../../assets/brand";
import type { ComponentState } from "../../types/system";
import { StatusBadge } from "../common/StatusBadge";

interface HeaderProps {
  overallStatus: ComponentState;
  loading: boolean;
  onRefresh: () => void;
}

export function Header({ overallStatus, loading, onRefresh }: HeaderProps) {
  return (
    <header className="flex flex-wrap items-center justify-between gap-4 border-b border-borderSubtle bg-surface/80 px-6 py-4">
      <div>
        <h1 className="text-base font-semibold tracking-tight text-slate-100">{BRAND.name}</h1>
        <p className="text-xs text-slate-400">{BRAND.fullName}</p>
      </div>

      <div className="flex items-center gap-3">
        <StatusBadge state={overallStatus} label={`System: ${overallStatus}`} />
        <button
          type="button"
          onClick={onRefresh}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-lg border border-borderSubtle bg-panel px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-slate-600 hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-60"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} aria-hidden="true" />
          <span>Refresh</span>
        </button>
      </div>
    </header>
  );
}

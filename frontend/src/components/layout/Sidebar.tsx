import {
  Activity,
  AlertTriangle,
  BookOpen,
  FileText,
  SearchCheck,
  Settings,
  Shield,
} from "lucide-react";
import { NavLink } from "react-router-dom";
import { BRAND } from "../../assets/brand";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: Activity, end: true },
  { to: "/logs", label: "Logs", icon: FileText, end: false },
  { to: "/incidents", label: "Incidents", icon: AlertTriangle, end: false },
  { to: "/investigations", label: "Investigations", icon: SearchCheck, end: false },
  { to: "/knowledge-base", label: "Knowledge Base", icon: BookOpen, end: false },
  { to: "/settings", label: "Settings", icon: Settings, end: false },
] as const;

export function Sidebar() {
  return (
    <aside className="flex w-full shrink-0 flex-col border-b border-borderSubtle bg-surface md:w-64 md:border-b-0 md:border-r">
      <div className="flex items-center gap-3 border-b border-borderSubtle px-5 py-4">
        <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-sky-500/30 bg-sky-500/10 text-sky-400">
          <Shield className="h-5 w-5" aria-hidden="true" />
        </div>
        <div className="min-w-0">
          <p className="truncate text-sm font-semibold text-slate-100">{BRAND.name}</p>
          <p className="truncate text-[11px] text-slate-400">{BRAND.milestoneLabel}</p>
        </div>
      </div>

      <nav className="flex flex-1 flex-row gap-1 overflow-x-auto p-3 md:flex-col" aria-label="Primary">
        {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            className={({ isActive }) =>
              `flex items-center gap-2.5 whitespace-nowrap rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                isActive
                  ? "border border-sky-500/30 bg-sky-500/10 text-sky-300"
                  : "border border-transparent text-slate-400 hover:bg-panel hover:text-slate-200"
              }`
            }
          >
            <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{label}</span>
          </NavLink>
        ))}
      </nav>

      <div className="hidden border-t border-borderSubtle px-5 py-3 text-[11px] text-slate-500 md:block">
        Local-First Observability &amp; SRE Intelligence
      </div>
    </aside>
  );
}

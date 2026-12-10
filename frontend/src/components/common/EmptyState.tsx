import type { ReactNode } from "react";

interface EmptyStateProps {
  icon: ReactNode;
  title: string;
  description: string;
  milestoneTag?: string;
}

export function EmptyState({ icon, title, description, milestoneTag }: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-borderSubtle bg-canvas/60 px-6 py-10 text-center">
      <div className="mb-3 rounded-lg border border-borderSubtle bg-surface p-2.5 text-slate-400">
        {icon}
      </div>
      <h3 className="text-sm font-medium text-slate-200">{title}</h3>
      <p className="mt-1 max-w-md text-xs leading-relaxed text-slate-400">{description}</p>
      {milestoneTag ? (
        <span className="mt-3 inline-flex items-center rounded border border-sky-500/20 bg-sky-500/10 px-2 py-0.5 font-mono text-[11px] text-sky-300">
          {milestoneTag}
        </span>
      ) : null}
    </div>
  );
}

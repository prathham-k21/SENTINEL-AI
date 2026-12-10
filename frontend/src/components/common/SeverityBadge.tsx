interface SeverityBadgeProps {
  value: string | null | undefined;
}

const BADGE_STYLES: Record<string, string> = {
  CRITICAL: "border-rose-500/40 bg-rose-500/15 text-rose-300",
  HIGH: "border-orange-500/40 bg-orange-500/15 text-orange-300",
  ERROR: "border-rose-500/35 bg-rose-500/10 text-rose-300",
  MEDIUM: "border-amber-500/35 bg-amber-500/10 text-amber-300",
  WARNING: "border-amber-500/35 bg-amber-500/10 text-amber-300",
  LOW: "border-sky-500/35 bg-sky-500/10 text-sky-300",
  INFO: "border-sky-500/30 bg-sky-500/10 text-sky-300",
  DEBUG: "border-slate-600 bg-slate-800/70 text-slate-300",
  UNKNOWN: "border-slate-700 bg-slate-800/50 text-slate-400",
};

export function SeverityBadge({ value }: SeverityBadgeProps) {
  const normalized = (value || "UNKNOWN").toUpperCase();
  const style = BADGE_STYLES[normalized] ?? BADGE_STYLES.UNKNOWN;
  return (
    <span
      className={`inline-flex items-center rounded border px-2 py-0.5 font-mono text-[11px] font-medium ${style}`}
    >
      {normalized}
    </span>
  );
}

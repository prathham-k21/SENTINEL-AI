import type { ComponentState } from "../../types/system";
import { statusLabel } from "../../utils/formatters";

interface StatusBadgeProps {
  state: ComponentState;
  label?: string;
}

const STATE_STYLES: Record<ComponentState, string> = {
  healthy: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
  degraded: "border-amber-500/30 bg-amber-500/10 text-amber-300",
  unreachable: "border-rose-500/30 bg-rose-500/10 text-rose-300",
};

const DOT_STYLES: Record<ComponentState, string> = {
  healthy: "bg-emerald-400",
  degraded: "bg-amber-400",
  unreachable: "bg-rose-400",
};

export function StatusBadge({ state, label }: StatusBadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${STATE_STYLES[state]}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${DOT_STYLES[state]}`} aria-hidden="true" />
      {label ?? statusLabel(state)}
    </span>
  );
}

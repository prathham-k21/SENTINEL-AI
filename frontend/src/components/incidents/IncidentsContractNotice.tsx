import { AlertOctagon } from "lucide-react";
import { EmptyState } from "../common/EmptyState";

export function IncidentsContractNotice() {
  return (
    <EmptyState
      icon={<AlertOctagon className="h-5 w-5" />}
      title="Incident Grouping & Classification Pending"
      description="Statistical anomaly detection (Pandas/NumPy) and incident severity classification will populate this workspace in Milestone 2."
      milestoneTag="GET /api/v1/incidents · GET /api/v1/incidents/{id}"
    />
  );
}

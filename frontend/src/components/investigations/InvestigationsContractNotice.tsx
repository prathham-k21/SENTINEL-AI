import { SearchCheck } from "lucide-react";
import { EmptyState } from "../common/EmptyState";

export function InvestigationsContractNotice() {
  return (
    <EmptyState
      icon={<SearchCheck className="h-5 w-5" />}
      title="LangGraph Investigation Engine Pending"
      description="Multi-step AI root cause investigation combining log evidence, Qdrant RAG retrieval, and Ollama inference will be implemented in Milestone 4."
      milestoneTag="POST /api/v1/investigations/{incident_id}/run"
    />
  );
}

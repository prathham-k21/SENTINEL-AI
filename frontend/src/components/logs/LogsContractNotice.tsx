import { FileUp } from "lucide-react";
import { EmptyState } from "../common/EmptyState";

export function LogsContractNotice() {
  return (
    <EmptyState
      icon={<FileUp className="h-5 w-5" />}
      title="Log Ingestion Pipeline Not Yet Active"
      description="Supported formats (.log, .txt, .json, .jsonl) and size limits are enforced by backend/app/utils/file_validation.py. Upload and parsing endpoints return 501 Not Implemented until Milestone 2."
      milestoneTag="POST /api/v1/logs/upload · GET /api/v1/logs"
    />
  );
}

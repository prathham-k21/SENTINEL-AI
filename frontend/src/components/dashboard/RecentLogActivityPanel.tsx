import { ArrowRight, FileText } from "lucide-react";
import { Link } from "react-router-dom";
import type { LogFileRead } from "../../types/logs";
import { formatTimestamp } from "../../utils/formatters";
import { EmptyState } from "../common/EmptyState";
import { SectionCard } from "../common/SectionCard";

interface RecentLogActivityPanelProps {
  logFiles: LogFileRead[];
  totalFiles: number;
  loading: boolean;
  error: string | null;
}

export function RecentLogActivityPanel({
  logFiles,
  totalFiles,
  loading,
  error,
}: RecentLogActivityPanelProps) {
  return (
    <SectionCard
      title="Recent Log Activity"
      subtitle={`Uploaded application log files (${totalFiles} total)`}
      actions={
        <Link
          to="/logs"
          className="inline-flex items-center gap-1 text-xs font-medium text-sky-400 hover:text-sky-300"
        >
          <span>Manage logs</span>
          <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
        </Link>
      }
    >
      {error ? (
        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
          {error}
        </p>
      ) : loading && logFiles.length === 0 ? (
        <p className="py-6 text-center text-xs text-slate-400">Loading log activity...</p>
      ) : logFiles.length === 0 ? (
        <EmptyState
          icon={<FileText className="h-5 w-5" />}
          title="No log files uploaded"
          description="Upload .log, .txt, .json, or .jsonl application log files to inspect normalized entries and detect incidents."
        />
      ) : (
        <ul className="space-y-2.5">
          {logFiles.slice(0, 5).map((file) => (
            <li
              key={file.id}
              className="flex items-center justify-between gap-3 rounded-lg border border-borderSubtle bg-panel px-3.5 py-2.5"
            >
              <div className="min-w-0">
                <p className="truncate font-mono text-xs font-medium text-slate-100">
                  {file.original_filename}
                </p>
                <p className="mt-0.5 text-[11px] text-slate-400">
                  {file.total_entries} entries · .{file.file_type} ·{" "}
                  {formatTimestamp(file.uploaded_at)}
                </p>
              </div>
              <span className="shrink-0 rounded border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 font-mono text-[11px] text-emerald-300">
                {file.processing_status}
              </span>
            </li>
          ))}
        </ul>
      )}
    </SectionCard>
  );
}

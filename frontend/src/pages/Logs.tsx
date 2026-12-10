import { useCallback, useEffect, useState } from "react";
import { AlertCircle, CheckCircle2, FileText, FileUp } from "lucide-react";
import { EmptyState } from "../components/common/EmptyState";
import { SectionCard } from "../components/common/SectionCard";
import { SeverityBadge } from "../components/common/SeverityBadge";
import {
  extractApiErrorMessage,
  fetchLogFileDetail,
  fetchLogFiles,
  uploadLogFile,
} from "../services/api";
import type {
  LogFileDetailResponse,
  LogFileRead,
  LogUploadResponse,
} from "../types/logs";
import { formatTimestamp } from "../utils/formatters";

const SUPPORTED_EXTENSIONS = [".log", ".txt", ".json", ".jsonl"];

export function Logs() {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState<boolean>(false);
  const [uploadProgress, setUploadProgress] = useState<number>(0);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadResult, setUploadResult] = useState<LogUploadResponse | null>(null);

  const [files, setFiles] = useState<LogFileRead[]>([]);
  const [filesLoading, setFilesLoading] = useState<boolean>(true);
  const [filesError, setFilesError] = useState<string | null>(null);

  const [activeFileId, setActiveFileId] = useState<string | null>(null);
  const [detail, setDetail] = useState<LogFileDetailResponse | null>(null);
  const [detailLoading, setDetailLoading] = useState<boolean>(false);
  const [levelFilter, setLevelFilter] = useState<string>("");
  const [serviceFilter, setServiceFilter] = useState<string>("");
  const [entryOffset, setEntryOffset] = useState<number>(0);
  const entryLimit = 50;

  const loadFiles = useCallback(async (selectId?: string) => {
    setFilesLoading(true);
    setFilesError(null);
    try {
      const data = await fetchLogFiles({ limit: 50, offset: 0 });
      setFiles(data.items);
      if (selectId) {
        setActiveFileId(selectId);
      } else if (data.items.length > 0 && !activeFileId) {
        setActiveFileId(data.items[0]?.id ?? null);
      }
    } catch (err) {
      setFilesError(extractApiErrorMessage(err, "Failed to load uploaded log files."));
    } finally {
      setFilesLoading(false);
    }
  }, [activeFileId]);

  useEffect(() => {
    void loadFiles();
  }, [loadFiles]);

  useEffect(() => {
    if (!activeFileId) {
      setDetail(null);
      return;
    }
    let cancelled = false;
    async function loadDetail() {
      setDetailLoading(true);
      try {
        const resp = await fetchLogFileDetail(activeFileId!, {
          limit: entryLimit,
          offset: entryOffset,
          log_level: levelFilter || undefined,
          service_name: serviceFilter || undefined,
        });
        if (!cancelled) {
          setDetail(resp);
        }
      } catch (err) {
        if (!cancelled) {
          setFilesError(extractApiErrorMessage(err, "Failed to load log entries."));
        }
      } finally {
        if (!cancelled) {
          setDetailLoading(false);
        }
      }
    }
    void loadDetail();
    return () => {
      cancelled = true;
    };
  }, [activeFileId, entryOffset, levelFilter, serviceFilter]);

  async function handleUpload(event: React.FormEvent) {
    event.preventDefault();
    if (!selectedFile) return;

    setUploading(true);
    setUploadProgress(0);
    setUploadError(null);
    setUploadResult(null);

    try {
      const result = await uploadLogFile(selectedFile, setUploadProgress);
      setUploadResult(result);
      setSelectedFile(null);
      setEntryOffset(0);
      setLevelFilter("");
      setServiceFilter("");
      await loadFiles(result.log_file.id);
    } catch (err) {
      setUploadError(extractApiErrorMessage(err, "Log file upload failed."));
    } finally {
      setUploading(false);
    }
  }

  return (
    <div className="space-y-6">
      <SectionCard
        title="Upload Application Logs"
        subtitle={`Supported formats: ${SUPPORTED_EXTENSIONS.join(", ")} · Max 25 MB`}
      >
        <form onSubmit={(e) => void handleUpload(e)} className="space-y-4">
          <div className="flex flex-wrap items-center gap-3">
            <label className="flex flex-1 cursor-pointer items-center gap-3 rounded-lg border border-dashed border-borderSubtle bg-panel px-4 py-3 text-xs text-slate-300 hover:border-sky-500/50">
              <FileUp className="h-4 w-4 shrink-0 text-sky-400" aria-hidden="true" />
              <span className="truncate">
                {selectedFile ? selectedFile.name : "Choose a .log, .txt, .json, or .jsonl file"}
              </span>
              <input
                type="file"
                accept={SUPPORTED_EXTENSIONS.join(",")}
                onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
                className="sr-only"
              />
            </label>

            <button
              type="submit"
              disabled={!selectedFile || uploading}
              className="rounded-lg bg-sky-500 px-4 py-2.5 text-xs font-semibold text-slate-950 hover:bg-sky-400 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {uploading ? `Uploading (${uploadProgress}%)` : "Upload & Analyze"}
            </button>
          </div>

          {uploading ? (
            <div className="h-1.5 w-full overflow-hidden rounded-full bg-panel">
              <div
                className="h-full bg-sky-400 transition-all"
                style={{ width: `${uploadProgress}%` }}
              />
            </div>
          ) : null}

          {uploadError ? (
            <div className="flex items-start gap-2 rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-200">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" aria-hidden="true" />
              <span>{uploadError}</span>
            </div>
          ) : null}

          {uploadResult ? (
            <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-3.5 text-xs text-emerald-100">
              <div className="flex items-center gap-2 font-medium">
                <CheckCircle2 className="h-4 w-4 text-emerald-400" aria-hidden="true" />
                <span>
                  Processed <span className="font-mono">{uploadResult.log_file.original_filename}</span>{" "}
                  ({uploadResult.log_file.processing_status})
                </span>
              </div>
              <div className="mt-2 flex flex-wrap gap-4 font-mono text-[11px] text-emerald-200/90">
                <span>Parsed: {uploadResult.processing_summary.parsed_entries}</span>
                <span>Skipped: {uploadResult.processing_summary.skipped_records}</span>
                <span>New incidents: {uploadResult.processing_summary.incidents_detected}</span>
                <span>Updated incidents: {uploadResult.processing_summary.incidents_updated}</span>
              </div>
              {uploadResult.processing_summary.parsing_errors.length > 0 ? (
                <div className="mt-2 rounded border border-amber-500/30 bg-amber-500/10 p-2 text-[11px] text-amber-200">
                  <p className="font-medium">Malformed records reported:</p>
                  <ul className="mt-1 space-y-0.5 font-mono">
                    {uploadResult.processing_summary.parsing_errors.slice(0, 5).map((errItem) => (
                      <li key={`${errItem.line_number}-${errItem.error}`}>
                        Line {errItem.line_number}: {errItem.error}
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </div>
          ) : null}
        </form>
      </SectionCard>

      <SectionCard title="Uploaded Log Files" subtitle="Select a file to inspect normalized log entries">
        {filesError ? (
          <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-300">
            {filesError}
          </p>
        ) : filesLoading && files.length === 0 ? (
          <p className="py-6 text-center text-xs text-slate-400">Loading uploaded files...</p>
        ) : files.length === 0 ? (
          <EmptyState
            icon={<FileText className="h-5 w-5" />}
            title="No log files uploaded yet"
            description="Upload an application log file above to parse entries and run anomaly detection."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-borderSubtle text-[11px] uppercase text-slate-400">
                <tr>
                  <th className="py-2 pr-4">Filename</th>
                  <th className="py-2 pr-4">Type</th>
                  <th className="py-2 pr-4">Entries</th>
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2">Uploaded</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-borderSubtle">
                {files.map((file) => {
                  const selected = file.id === activeFileId;
                  return (
                    <tr
                      key={file.id}
                      onClick={() => {
                        setActiveFileId(file.id);
                        setEntryOffset(0);
                        setLevelFilter("");
                        setServiceFilter("");
                      }}
                      className={`cursor-pointer transition-colors ${
                        selected ? "bg-sky-500/10" : "hover:bg-panel"
                      }`}
                    >
                      <td className="py-2.5 pr-4 font-mono text-slate-100">
                        {file.original_filename}
                      </td>
                      <td className="py-2.5 pr-4 font-mono text-slate-400">.{file.file_type}</td>
                      <td className="py-2.5 pr-4 font-mono text-slate-200">{file.total_entries}</td>
                      <td className="py-2.5 pr-4">
                        <span className="rounded border border-borderSubtle bg-canvas px-2 py-0.5 font-mono text-[11px] text-slate-300">
                          {file.processing_status}
                        </span>
                      </td>
                      <td className="py-2.5 text-slate-400">{formatTimestamp(file.uploaded_at)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </SectionCard>

      {activeFileId ? (
        <SectionCard
          title="Normalized Log Entries"
          subtitle={
            detail ? `Showing ${detail.entries.length} of ${detail.pagination.total} entries` : "Loading..."
          }
          actions={
            <div className="flex flex-wrap items-center gap-2">
              <select
                aria-label="Filter by service"
                value={serviceFilter}
                onChange={(e) => {
                  setServiceFilter(e.target.value);
                  setEntryOffset(0);
                }}
                className="rounded-lg border border-borderSubtle bg-panel px-2.5 py-1.5 text-xs text-slate-200"
              >
                <option value="">All services</option>
                {detail?.available_services.map((svc) => (
                  <option key={svc} value={svc}>
                    {svc}
                  </option>
                ))}
              </select>

              <select
                aria-label="Filter by severity"
                value={levelFilter}
                onChange={(e) => {
                  setLevelFilter(e.target.value);
                  setEntryOffset(0);
                }}
                className="rounded-lg border border-borderSubtle bg-panel px-2.5 py-1.5 text-xs text-slate-200"
              >
                <option value="">All levels</option>
                {(detail?.available_levels ?? ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL", "UNKNOWN"]).map(
                  (lvl) => (
                    <option key={lvl} value={lvl}>
                      {lvl}
                    </option>
                  )
                )}
              </select>
            </div>
          }
        >
          {detailLoading ? (
            <p className="py-6 text-center text-xs text-slate-400">Loading log entries...</p>
          ) : !detail || detail.entries.length === 0 ? (
            <EmptyState
              icon={<FileText className="h-5 w-5" />}
              title="No matching log entries"
              description="Adjust service or severity filters to view normalized records."
            />
          ) : (
            <div className="space-y-3">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-borderSubtle text-[11px] uppercase text-slate-400">
                    <tr>
                      <th className="py-2 pr-3">Timestamp</th>
                      <th className="py-2 pr-3">Level</th>
                      <th className="py-2 pr-3">Service</th>
                      <th className="py-2">Message</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-borderSubtle">
                    {detail.entries.map((entry) => (
                      <tr key={entry.id} className="hover:bg-panel/60">
                        <td className="whitespace-nowrap py-2 pr-3 font-mono text-[11px] text-slate-400">
                          {formatTimestamp(entry.timestamp)}
                        </td>
                        <td className="py-2 pr-3">
                          <SeverityBadge value={entry.log_level} />
                        </td>
                        <td className="whitespace-nowrap py-2 pr-3 font-mono text-[11px] text-sky-300">
                          {entry.service_name ?? "—"}
                        </td>
                        <td className="py-2 font-mono text-[11px] text-slate-200">
                          {entry.message}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {detail.pagination.total > entryLimit ? (
                <div className="flex items-center justify-between border-t border-borderSubtle pt-3 text-xs text-slate-400">
                  <span>
                    Offset {entryOffset + 1}–
                    {Math.min(entryOffset + entryLimit, detail.pagination.total)} of{" "}
                    {detail.pagination.total}
                  </span>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      disabled={entryOffset === 0}
                      onClick={() => setEntryOffset(Math.max(0, entryOffset - entryLimit))}
                      className="rounded border border-borderSubtle bg-panel px-3 py-1 text-slate-200 disabled:opacity-40"
                    >
                      Previous
                    </button>
                    <button
                      type="button"
                      disabled={entryOffset + entryLimit >= detail.pagination.total}
                      onClick={() => setEntryOffset(entryOffset + entryLimit)}
                      className="rounded border border-borderSubtle bg-panel px-3 py-1 text-slate-200 disabled:opacity-40"
                    >
                      Next
                    </button>
                  </div>
                </div>
              ) : null}
            </div>
          )}
        </SectionCard>
      ) : null}
    </div>
  );
}

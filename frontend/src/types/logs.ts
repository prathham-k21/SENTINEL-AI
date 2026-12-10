export interface PaginationMeta {
  total: number;
  limit: number;
  offset: number;
}

export interface LogFileRead {
  id: string;
  filename: string;
  original_filename: string;
  file_type: string;
  file_size: number;
  total_entries: number;
  processing_status: string;
  uploaded_at: string;
  processed_at: string | null;
}

export interface LogEntryRead {
  id: string;
  log_file_id: string;
  timestamp: string | null;
  service_name: string | null;
  log_level: string | null;
  message: string;
  source: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface ParsingErrorDetail {
  line_number: number;
  error: string;
  raw_preview: string;
}

export interface LogUploadSummary {
  total_records: number;
  parsed_entries: number;
  skipped_records: number;
  parsing_errors: ParsingErrorDetail[];
  incidents_detected: number;
  incidents_updated: number;
}

export interface LogUploadResponse {
  log_file: LogFileRead;
  processing_summary: LogUploadSummary;
}

export interface LogFileListResponse {
  items: LogFileRead[];
  pagination: PaginationMeta;
  total_entries_across_files: number;
}

export interface LogFileDetailResponse {
  log_file: LogFileRead;
  entries: LogEntryRead[];
  pagination: PaginationMeta;
  available_services: string[];
  available_levels: string[];
}

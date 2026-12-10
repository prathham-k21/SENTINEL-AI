import type { PaginationMeta } from "./logs";

export type IncidentSeverity = "CRITICAL" | "HIGH" | "MEDIUM" | "LOW";

export interface IncidentSignalEvidence {
  signal_type: string;
  metric_name: string;
  observed_value: number;
  baseline_value: number;
  z_score: number;
  details?: Record<string, unknown>;
}

export interface IncidentEvidence {
  log_file_ids?: string[];
  log_entry_ids?: string[];
  sample_messages?: string[];
  signals?: IncidentSignalEvidence[];
}

export interface IncidentRead {
  id: string;
  title: string;
  description: string | null;
  severity: string;
  status: string;
  category: string | null;
  source_service: string | null;
  first_detected_at: string;
  last_detected_at: string;
  occurrence_count: number;
  confidence_score: number | null;
  evidence: IncidentEvidence;
  created_at: string;
  updated_at: string;
}

export interface IncidentListResponse {
  items: IncidentRead[];
  pagination: PaginationMeta;
  severity_counts: Record<string, number>;
}

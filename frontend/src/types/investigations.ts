import type { PaginationMeta } from "./logs";

export interface InvestigationRecommendation {
  type: "resolution" | "preventive" | string;
  step: string;
}

export interface SupportingEvidenceCitation {
  entry_id: string | null;
  observation: string;
}

export interface KnowledgeSourceCitation {
  document_id: string;
  filename: string;
  chunk_index: number;
  relevance_note?: string;
}

export interface ObservedLogEvidenceItem {
  entry_id: string | null;
  timestamp?: string | null;
  service_name?: string | null;
  log_level?: string | null;
  message: string;
  source?: string | null;
}

export interface RetrievedChunkItem {
  document_id: string;
  filename: string;
  document_type: string;
  chunk_index: number;
  text: string;
  similarity_score: number;
}

export interface InvestigationEvidence {
  incident_summary?: string;
  impact_assessment?: string;
  confidence_score?: number;
  observed_log_evidence?: ObservedLogEvidenceItem[];
  cited_supporting_evidence?: SupportingEvidenceCitation[];
  retrieved_knowledge_chunks?: RetrievedChunkItem[];
  knowledge_sources_used?: KnowledgeSourceCitation[];
}

export interface InvestigationRead {
  id: string;
  incident_id: string;
  status: string;
  probable_root_cause: string | null;
  explanation: string | null;
  recommendations: InvestigationRecommendation[];
  evidence: InvestigationEvidence;
  model_name: string | null;
  execution_metadata: Record<string, unknown>;
  created_at: string;
  completed_at: string | null;
}

export interface InvestigationListResponse {
  items: InvestigationRead[];
  pagination: PaginationMeta;
}

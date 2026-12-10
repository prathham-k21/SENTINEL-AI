import type { PaginationMeta } from "./logs";

export interface KnowledgeDocumentRead {
  id: string;
  filename: string;
  document_type: string;
  content_hash: string;
  processing_status: string;
  chunk_count: number;
  created_at: string;
  updated_at: string;
}

export interface KnowledgeDocumentListResponse {
  items: KnowledgeDocumentRead[];
  pagination: PaginationMeta;
}

export interface KnowledgeSearchHit {
  document_id: string;
  filename: string;
  document_type: string;
  chunk_index: number;
  chunk_text: string;
  similarity_score: number;
}

export interface KnowledgeSearchResponse {
  query: string;
  top_k: number;
  results: KnowledgeSearchHit[];
}

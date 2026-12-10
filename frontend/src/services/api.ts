import axios from "axios";
import type { IncidentListResponse, IncidentRead } from "../types/incidents";
import type {
  InvestigationListResponse,
  InvestigationRead,
} from "../types/investigations";
import type {
  KnowledgeDocumentListResponse,
  KnowledgeDocumentRead,
  KnowledgeSearchResponse,
} from "../types/knowledgeBase";
import type {
  LogFileDetailResponse,
  LogFileListResponse,
  LogUploadResponse,
} from "../types/logs";
import type {
  HealthLiveResponse,
  HealthReadyResponse,
  SystemStatusResponse,
} from "../types/system";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.trim().replace(/\/+$/, "") || "http://localhost:8000";

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30000,
  headers: {
    "Content-Type": "application/json",
  },
});

export function getApiBaseUrl(): string {
  return API_BASE_URL;
}

export function extractApiErrorMessage(err: unknown, fallback: string): string {
  if (axios.isAxiosError(err)) {
    const data = err.response?.data as { error?: { message?: string }; detail?: string } | undefined;
    if (data?.error?.message) {
      return data.error.message;
    }
    if (typeof data?.detail === "string") {
      return data.detail;
    }
    return err.message || fallback;
  }
  return err instanceof Error ? err.message : fallback;
}

export async function fetchLiveness(): Promise<HealthLiveResponse> {
  const response = await apiClient.get<HealthLiveResponse>("/health/live");
  return response.data;
}

export async function fetchReadiness(): Promise<HealthReadyResponse> {
  const response = await apiClient.get<HealthReadyResponse>("/health/ready", {
    validateStatus: (status) => status === 200 || status === 503,
  });
  return response.data;
}

export async function fetchSystemStatus(): Promise<SystemStatusResponse> {
  const response = await apiClient.get<SystemStatusResponse>("/api/v1/system/status");
  return response.data;
}

export async function uploadLogFile(
  file: File,
  onProgress?: (percent: number) => void
): Promise<LogUploadResponse> {
  const formData = new FormData();
  formData.append("file", file);
  const response = await apiClient.post<LogUploadResponse>("/api/v1/logs/upload", formData, {
    headers: { "Content-Type": "multipart/form-data" },
    onUploadProgress: (event) => {
      if (onProgress && event.total) {
        onProgress(Math.round((event.loaded * 100) / event.total));
      }
    },
  });
  return response.data;
}

export async function fetchLogFiles(params?: {
  limit?: number;
  offset?: number;
  status?: string;
}): Promise<LogFileListResponse> {
  const response = await apiClient.get<LogFileListResponse>("/api/v1/logs", { params });
  return response.data;
}

export async function fetchLogFileDetail(
  logFileId: string,
  params?: {
    limit?: number;
    offset?: number;
    log_level?: string;
    service_name?: string;
  }
): Promise<LogFileDetailResponse> {
  const response = await apiClient.get<LogFileDetailResponse>(`/api/v1/logs/${logFileId}`, {
    params,
  });
  return response.data;
}

export async function fetchIncidents(params?: {
  limit?: number;
  offset?: number;
  severity?: string;
  status?: string;
  source_service?: string;
}): Promise<IncidentListResponse> {
  const response = await apiClient.get<IncidentListResponse>("/api/v1/incidents", { params });
  return response.data;
}

export async function fetchIncidentDetail(incidentId: string): Promise<IncidentRead> {
  const response = await apiClient.get<IncidentRead>(`/api/v1/incidents/${incidentId}`);
  return response.data;
}

export async function transitionIncidentStatus(
  incidentId: string,
  action: "resolve" | "dismiss" | "reopen",
  note?: string
): Promise<IncidentRead> {
  const response = await apiClient.patch<IncidentRead>(
    `/api/v1/incidents/${incidentId}/${action}`,
    note ? { note } : {}
  );
  return response.data;
}

export async function uploadKnowledgeDocument(
  file: File,
  onProgress?: (percent: number) => void
): Promise<KnowledgeDocumentRead> {
  const formData = new FormData();
  formData.append("file", file);
  const response = await apiClient.post<KnowledgeDocumentRead>(
    "/api/v1/knowledge-base/upload",
    formData,
    {
      headers: { "Content-Type": "multipart/form-data" },
      onUploadProgress: (event) => {
        if (onProgress && event.total) {
          onProgress(Math.round((event.loaded * 100) / event.total));
        }
      },
    }
  );
  return response.data;
}

export async function fetchKnowledgeDocuments(params?: {
  limit?: number;
  offset?: number;
}): Promise<KnowledgeDocumentListResponse> {
  const response = await apiClient.get<KnowledgeDocumentListResponse>(
    "/api/v1/knowledge-base",
    { params }
  );
  return response.data;
}

export async function deleteKnowledgeDocument(documentId: string): Promise<void> {
  await apiClient.delete(`/api/v1/knowledge-base/${documentId}`);
}

export async function searchKnowledgeBase(
  query: string,
  top_k: number = 5
): Promise<KnowledgeSearchResponse> {
  const response = await apiClient.post<KnowledgeSearchResponse>(
    "/api/v1/knowledge-base/search",
    { query, top_k }
  );
  return response.data;
}

export async function runInvestigation(
  incidentId: string,
  options?: { model_name?: string; include_rag?: boolean }
): Promise<InvestigationRead> {
  const response = await apiClient.post<InvestigationRead>(
    `/api/v1/investigations/${incidentId}/run`,
    options ?? { include_rag: true },
    { timeout: 180000 }
  );
  return response.data;
}

export async function fetchInvestigations(params?: {
  limit?: number;
  offset?: number;
  incident_id?: string;
}): Promise<InvestigationListResponse> {
  const response = await apiClient.get<InvestigationListResponse>("/api/v1/investigations", {
    params,
  });
  return response.data;
}

export async function fetchInvestigationDetail(
  investigationId: string
): Promise<InvestigationRead> {
  const response = await apiClient.get<InvestigationRead>(
    `/api/v1/investigations/${investigationId}`
  );
  return response.data;
}

export async function exportInvestigationReport(
  investigationId: string,
  format: "markdown" | "json"
): Promise<{ content: string; filename: string; contentType: string }> {
  const response = await apiClient.get<string>(
    `/api/v1/investigations/${investigationId}/export`,
    {
      params: { format },
      responseType: "text",
      transformResponse: [(data) => data],
    }
  );
  const ext = format === "markdown" ? "md" : "json";
  const contentType =
    format === "markdown" ? "text/markdown; charset=utf-8" : "application/json";
  return {
    content: response.data,
    filename: `investigation-${investigationId}.${ext}`,
    contentType,
  };
}

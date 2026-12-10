import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "./App";
import * as api from "./services/api";
import type { IncidentListResponse, IncidentRead } from "./types/incidents";
import type { InvestigationRead } from "./types/investigations";
import type {
  KnowledgeDocumentRead,
  KnowledgeSearchResponse,
} from "./types/knowledgeBase";
import type { LogFileDetailResponse, LogFileListResponse, LogUploadResponse } from "./types/logs";
import type { HealthReadyResponse, SystemStatusResponse } from "./types/system";

const MOCK_STATUS: SystemStatusResponse = {
  application: { name: "Sentinel AI", version: "0.1.0", environment: "test" },
  overall_status: "degraded",
  dependencies: {
    postgres: { status: "healthy", latency_ms: 1.5, detail: "Connected" },
    qdrant: { status: "healthy", latency_ms: 3.1, detail: "Connected (0 collections)" },
    ollama: {
      status: "degraded",
      latency_ms: 4.2,
      detail: "Connected; model 'llama3.2:3b' not pulled yet",
    },
  },
  llm: {
    base_url: "http://ollama:11434",
    default_model: "llama3.2:3b",
    configured_model_available: false,
    available_models: [],
  },
  vector_store: {
    host: "qdrant",
    port: 6333,
    collection_name: "sentinel_knowledge_base",
    collection_exists: false,
  },
  timestamp: "2026-12-10T15:45:00Z",
};

const MOCK_READINESS: HealthReadyResponse = {
  status: "ready",
  database: { status: "healthy", latency_ms: 1.5, detail: "Connected" },
  qdrant: { status: "healthy", latency_ms: 3.1, detail: "Connected (0 collections)" },
  ollama: {
    status: "degraded",
    latency_ms: 4.2,
    detail: "Connected; model 'llama3.2:3b' not pulled yet",
  },
  timestamp: "2026-12-10T15:45:00Z",
};

const EMPTY_LOGS: LogFileListResponse = {
  items: [],
  pagination: { total: 0, limit: 5, offset: 0 },
  total_entries_across_files: 0,
};

const EMPTY_INCIDENTS: IncidentListResponse = {
  items: [],
  pagination: { total: 0, limit: 5, offset: 0 },
  severity_counts: { CRITICAL: 0, HIGH: 0, MEDIUM: 0, LOW: 0 },
};

describe("Sentinel AI Application", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(api, "fetchSystemStatus").mockResolvedValue(MOCK_STATUS);
    vi.spyOn(api, "fetchReadiness").mockResolvedValue(MOCK_READINESS);
  });

  it("renders dashboard with live system status and honest empty states", async () => {
    vi.spyOn(api, "fetchLogFiles").mockResolvedValue(EMPTY_LOGS);
    vi.spyOn(api, "fetchIncidents").mockResolvedValue(EMPTY_INCIDENTS);

    render(
      <MemoryRouter initialEntries={["/"]}>
        <AppRoutes />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("PostgreSQL")).toBeInTheDocument();
    });

    expect(screen.getByText("Uploaded Log Files")).toBeInTheDocument();
    expect(screen.getByText("Processed Log Entries")).toBeInTheDocument();
    expect(screen.getByText("Detected Incidents")).toBeInTheDocument();
    expect(screen.getByText("No incidents detected yet")).toBeInTheDocument();
    expect(screen.getByText("No log files uploaded")).toBeInTheDocument();
  });

  it("renders error banner when backend API communication fails", async () => {
    vi.spyOn(api, "fetchSystemStatus").mockRejectedValue(new Error("Network Error"));
    vi.spyOn(api, "fetchReadiness").mockRejectedValue(new Error("Network Error"));
    vi.spyOn(api, "fetchLogFiles").mockResolvedValue(EMPTY_LOGS);
    vi.spyOn(api, "fetchIncidents").mockResolvedValue(EMPTY_INCIDENTS);

    render(
      <MemoryRouter initialEntries={["/"]}>
        <AppRoutes />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("Backend API Unreachable")).toBeInTheDocument();
    });
  });

  it("supports uploading logs and inspecting normalized entries on the Logs page", async () => {
    const fileRecord = {
      id: "11111111-1111-1111-1111-111111111111",
      filename: "abc.log",
      original_filename: "sample.log",
      file_type: "log",
      file_size: 256,
      total_entries: 1,
      processing_status: "completed",
      uploaded_at: "2026-12-10T10:01:00Z",
      processed_at: "2026-12-10T10:01:01Z",
    };
    const uploadResponse: LogUploadResponse = {
      log_file: fileRecord,
      processing_summary: {
        total_records: 1,
        parsed_entries: 1,
        skipped_records: 0,
        parsing_errors: [],
        incidents_detected: 1,
        incidents_updated: 0,
      },
    };
    const detailResponse: LogFileDetailResponse = {
      log_file: fileRecord,
      entries: [
        {
          id: "22222222-2222-2222-2222-222222222222",
          log_file_id: fileRecord.id,
          timestamp: "2026-12-10T10:01:03Z",
          service_name: "payment-service",
          log_level: "ERROR",
          message: "Database connection timeout",
          source: null,
          metadata: { line_number: 1 },
          created_at: "2026-12-10T10:01:04Z",
        },
      ],
      pagination: { total: 1, limit: 50, offset: 0 },
      available_services: ["payment-service"],
      available_levels: ["ERROR"],
    };

    vi.spyOn(api, "fetchLogFiles")
      .mockResolvedValueOnce(EMPTY_LOGS)
      .mockResolvedValue({
        items: [fileRecord],
        pagination: { total: 1, limit: 50, offset: 0 },
        total_entries_across_files: 1,
      });
    vi.spyOn(api, "uploadLogFile").mockResolvedValue(uploadResponse);
    vi.spyOn(api, "fetchLogFileDetail").mockResolvedValue(detailResponse);

    render(
      <MemoryRouter initialEntries={["/logs"]}>
        <AppRoutes />
      </MemoryRouter>
    );

    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    const testFile = new File(["2026-12-10 10:01:03 ERROR payment-service Database connection timeout"], "sample.log", {
      type: "text/plain",
    });
    fireEvent.change(fileInput, { target: { files: [testFile] } });
    fireEvent.click(screen.getByRole("button", { name: /Upload & Analyze/i }));

    await waitFor(() => {
      expect(screen.getByText("Database connection timeout")).toBeInTheDocument();
    });
    expect(screen.getByText(/New incidents: 1/)).toBeInTheDocument();
  });

  it("renders incidents and supporting evidence on the Incidents page", async () => {
    const incident: IncidentRead = {
      id: "33333333-3333-3333-3333-333333333333",
      title: "Connection timeout & pool degradation in payment-service",
      description: "Detected 4 supporting log event(s).",
      severity: "CRITICAL",
      status: "open",
      category: "connectivity",
      source_service: "payment-service",
      first_detected_at: "2026-12-10T10:01:03Z",
      last_detected_at: "2026-12-10T10:01:15Z",
      occurrence_count: 4,
      confidence_score: 0.88,
      evidence: {
        sample_messages: ["Database connection timeout after 5000ms"],
        signals: [
          {
            signal_type: "connection_timeout",
            metric_name: "timeout_event_count",
            observed_value: 4,
            baseline_value: 0,
            z_score: 3.5,
          },
        ],
      },
      created_at: "2026-12-10T10:01:16Z",
      updated_at: "2026-12-10T10:01:16Z",
    };

    const resolvedIncident = { ...incident, status: "resolved" };
    vi.spyOn(api, "fetchIncidents")
      .mockResolvedValueOnce({
        items: [incident],
        pagination: { total: 1, limit: 50, offset: 0 },
        severity_counts: { CRITICAL: 1, HIGH: 0, MEDIUM: 0, LOW: 0 },
      })
      .mockResolvedValue({
        items: [resolvedIncident],
        pagination: { total: 1, limit: 50, offset: 0 },
        severity_counts: { CRITICAL: 1, HIGH: 0, MEDIUM: 0, LOW: 0 },
      });

    render(
      <MemoryRouter initialEntries={["/incidents"]}>
        <AppRoutes />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/Database connection timeout after 5000ms/)).toBeInTheDocument();
    });
    expect(screen.getByText(/Confidence: 88%/)).toBeInTheDocument();

    vi.spyOn(api, "transitionIncidentStatus").mockResolvedValue(resolvedIncident);
    fireEvent.click(screen.getByRole("button", { name: /^Resolve$/i }));
    expect(screen.getByText(/Confirm action: resolve this incident\?/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Confirm resolve/i }));

    await waitFor(() => {
      expect(screen.getByText(/status: resolved/i)).toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: /^Reopen$/i })).toBeInTheDocument();
  });

  it("supports uploading, searching, and deleting documents on Knowledge Base page", async () => {
    const doc: KnowledgeDocumentRead = {
      id: "44444444-4444-4444-4444-444444444444",
      filename: "postgres_runbook.md",
      document_type: "md",
      content_hash: "a".repeat(64),
      processing_status: "indexed",
      chunk_count: 2,
      created_at: "2026-12-10T11:00:00Z",
      updated_at: "2026-12-10T11:00:01Z",
    };
    const searchResp: KnowledgeSearchResponse = {
      query: "connection pool",
      top_k: 5,
      results: [
        {
          document_id: doc.id,
          filename: doc.filename,
          document_type: "md",
          chunk_index: 0,
          chunk_text: "Terminate idle in transaction sessions to free pool slots.",
          similarity_score: 0.8712,
        },
      ],
    };

    vi.spyOn(api, "fetchKnowledgeDocuments").mockResolvedValue({
      items: [doc],
      pagination: { total: 1, limit: 50, offset: 0 },
    });
    vi.spyOn(api, "searchKnowledgeBase").mockResolvedValue(searchResp);
    vi.spyOn(api, "deleteKnowledgeDocument").mockResolvedValue();

    render(
      <MemoryRouter initialEntries={["/knowledge-base"]}>
        <AppRoutes />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("postgres_runbook.md")).toBeInTheDocument();
    });
    expect(screen.getByText("indexed")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Semantic search query"), {
      target: { value: "connection pool" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^Search$/i }));

    await waitFor(() => {
      expect(
        screen.getByText("Terminate idle in transaction sessions to free pool slots.")
      ).toBeInTheDocument();
    });
    expect(screen.getByText(/score: 0.8712/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Delete postgres_runbook.md/i }));
    await waitFor(() => {
      expect(screen.getByText("No knowledge documents indexed")).toBeInTheDocument();
    });
  });

  it("runs an AI investigation and renders separated evidence and hypotheses", async () => {
    const incident: IncidentRead = {
      id: "55555555-5555-5555-5555-555555555555",
      title: "Connection timeout in payment-service",
      description: "Pool timeouts",
      severity: "CRITICAL",
      status: "open",
      category: "connectivity",
      source_service: "payment-service",
      first_detected_at: "2026-12-10T10:01:03Z",
      last_detected_at: "2026-12-10T10:01:15Z",
      occurrence_count: 4,
      confidence_score: 0.9,
      evidence: {},
      created_at: "2026-12-10T10:01:16Z",
      updated_at: "2026-12-10T10:01:16Z",
    };

    const report: InvestigationRead = {
      id: "66666666-6666-6666-6666-666666666666",
      incident_id: incident.id,
      status: "completed",
      probable_root_cause: "Connection pool exhausted on primary PostgreSQL.",
      explanation: "Four consecutive 5000ms timeouts point to pool saturation.",
      recommendations: [
        { type: "resolution", step: "Inspect pg_stat_activity for blocked transactions." },
        { type: "preventive", step: "Set statement_timeout and pool_timeout." },
      ],
      evidence: {
        incident_summary: "payment-service failed to acquire DB connections.",
        impact_assessment: "Checkout requests degraded.",
        confidence_score: 0.86,
        observed_log_evidence: [
          {
            entry_id: "e1",
            log_level: "ERROR",
            service_name: "payment-service",
            message: "Database connection timeout after 5000ms",
          },
        ],
        cited_supporting_evidence: [
          { entry_id: "e1", observation: "Repeated 5000ms DB timeout." },
        ],
        retrieved_knowledge_chunks: [
          {
            document_id: "d1",
            filename: "postgres_connection_pool_runbook.md",
            document_type: "md",
            chunk_index: 0,
            text: "Terminate idle in transaction sessions.",
            similarity_score: 0.4844,
          },
        ],
      },
      model_name: "llama3.2:3b",
      execution_metadata: {},
      created_at: "2026-12-10T12:00:00Z",
      completed_at: "2026-12-10T12:00:12Z",
    };

    vi.spyOn(api, "fetchIncidents").mockResolvedValue({
      items: [incident],
      pagination: { total: 1, limit: 50, offset: 0 },
      severity_counts: { CRITICAL: 1, HIGH: 0, MEDIUM: 0, LOW: 0 },
    });
    vi.spyOn(api, "fetchInvestigations")
      .mockResolvedValueOnce({ items: [], pagination: { total: 0, limit: 20, offset: 0 } })
      .mockResolvedValue({ items: [report], pagination: { total: 1, limit: 20, offset: 0 } });
    vi.spyOn(api, "runInvestigation").mockResolvedValue(report);

    render(
      <MemoryRouter initialEntries={["/investigations"]}>
        <AppRoutes />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("Connection timeout in payment-service")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Investigate Incident/i }));

    await waitFor(() => {
      expect(
        screen.getByText("Connection pool exhausted on primary PostgreSQL.")
      ).toBeInTheDocument();
    });
    expect(screen.getByText(/Confidence: 86%/)).toBeInTheDocument();
    expect(screen.getByText(/postgres_connection_pool_runbook.md/)).toBeInTheDocument();
    expect(screen.getByText(/Database connection timeout after 5000ms/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Export Markdown/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Export JSON/i })).toBeInTheDocument();
  });
});

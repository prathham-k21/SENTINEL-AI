export type ComponentState = "healthy" | "degraded" | "unreachable";

export interface ComponentHealth {
  status: ComponentState;
  latency_ms: number | null;
  detail: string;
}

export interface HealthLiveResponse {
  status: "alive";
  service: string;
  version: string;
  timestamp: string;
}

export interface HealthReadyResponse {
  status: "ready" | "not_ready";
  database: ComponentHealth;
  qdrant: ComponentHealth;
  ollama: ComponentHealth;
  timestamp: string;
}

export interface ApplicationInfo {
  name: string;
  version: string;
  environment: string;
}

export interface LLMStatusInfo {
  base_url: string;
  default_model: string;
  configured_model_available: boolean;
  available_models: string[];
}

export interface VectorStoreStatusInfo {
  host: string;
  port: number;
  collection_name: string;
  collection_exists: boolean;
}

export interface SystemStatusResponse {
  application: ApplicationInfo;
  overall_status: ComponentState;
  dependencies: Record<string, ComponentHealth>;
  llm: LLMStatusInfo;
  vector_store: VectorStoreStatusInfo;
  timestamp: string;
}

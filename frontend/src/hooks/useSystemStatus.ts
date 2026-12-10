import { useCallback, useEffect, useState } from "react";
import { fetchReadiness, fetchSystemStatus } from "../services/api";
import type { HealthReadyResponse, SystemStatusResponse } from "../types/system";

export interface UseSystemStatusResult {
  systemStatus: SystemStatusResponse | null;
  readiness: HealthReadyResponse | null;
  loading: boolean;
  error: string | null;
  refresh: () => Promise<void>;
}

export function useSystemStatus(): UseSystemStatusResult {
  const [systemStatus, setSystemStatus] = useState<SystemStatusResponse | null>(null);
  const [readiness, setReadiness] = useState<HealthReadyResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [statusData, readinessData] = await Promise.all([
        fetchSystemStatus(),
        fetchReadiness(),
      ]);
      setSystemStatus(statusData);
      setReadiness(readinessData);
    } catch (err) {
      const message =
        err instanceof Error
          ? err.message
          : "Unable to reach the Sentinel AI backend API.";
      setError(message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return { systemStatus, readiness, loading, error, refresh };
}

import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppLayout } from "./components/layout/AppLayout";
import { useSystemStatus } from "./hooks/useSystemStatus";
import { Dashboard } from "./pages/Dashboard";
import { Incidents } from "./pages/Incidents";
import { Investigations } from "./pages/Investigations";
import { KnowledgeBase } from "./pages/KnowledgeBase";
import { Logs } from "./pages/Logs";
import { Settings } from "./pages/Settings";
import type { ComponentState } from "./types/system";

export function AppRoutes() {
  const { systemStatus, readiness, loading, error, refresh } = useSystemStatus();
  const overallStatus: ComponentState = error
    ? "unreachable"
    : systemStatus?.overall_status ?? "degraded";

  return (
    <AppLayout overallStatus={overallStatus} loading={loading} onRefresh={() => void refresh()}>
      <Routes>
        <Route
          path="/"
          element={
            <Dashboard
              systemStatus={systemStatus}
              readiness={readiness}
              loading={loading}
              error={error}
            />
          }
        />
        <Route path="/logs" element={<Logs />} />
        <Route path="/incidents" element={<Incidents />} />
        <Route path="/investigations" element={<Investigations />} />
        <Route path="/knowledge-base" element={<KnowledgeBase />} />
        <Route path="/settings" element={<Settings systemStatus={systemStatus} error={error} />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </AppLayout>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AppRoutes />
    </BrowserRouter>
  );
}

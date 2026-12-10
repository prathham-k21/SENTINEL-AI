import type { ReactNode } from "react";
import type { ComponentState } from "../../types/system";
import { Header } from "./Header";
import { Sidebar } from "./Sidebar";

interface AppLayoutProps {
  overallStatus: ComponentState;
  loading: boolean;
  onRefresh: () => void;
  children: ReactNode;
}

export function AppLayout({ overallStatus, loading, onRefresh, children }: AppLayoutProps) {
  return (
    <div className="flex min-h-screen flex-col bg-canvas text-slate-100 md:flex-row">
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <Header overallStatus={overallStatus} loading={loading} onRefresh={onRefresh} />
        <main className="flex-1 p-6">{children}</main>
      </div>
    </div>
  );
}

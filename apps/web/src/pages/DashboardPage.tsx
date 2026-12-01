import { MetricCard } from "../components/common/MetricCard";
import { StatusCard } from "../components/common/StatusCard";

export function DashboardPage() {
  return (
    <div>
      <div className="page-heading"><div><span className="eyebrow">Overview</span><h1>Good morning, Demo Admin</h1></div><span className="demo-badge">Demonstration data</span></div>
      <section className="metrics" aria-label="Demonstration metrics">
        <MetricCard label="WhatsApp accounts" value="0" detail="No accounts connected" />
        <MetricCard label="MCP connections" value="0" detail="Foundation not connected" />
        <MetricCard label="Recent activity" value="—" detail="No live activity" />
      </section>
      <section className="dashboard-grid">
        <StatusCard title="WhatsApp Account" status="Not configured" detail="Account connection is intentionally unavailable in Phase 0." />
        <StatusCard title="MCP Connection" status="Foundation ready" detail="Tool and authorization implementation belongs to future phases." />
        <StatusCard title="System Status" status="Local environment" detail="Infrastructure health will appear here when dependencies are running." />
      </section>
    </div>
  );
}

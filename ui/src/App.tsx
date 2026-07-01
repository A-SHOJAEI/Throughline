import { useEffect, useMemo, useState } from "react";

import { Button, Eyebrow, Icon } from "./components/ui";
import { createClient } from "./lib/api";
import { BaselineCompare } from "./screens/BaselineCompare";
import { BaselineLifecycle } from "./screens/BaselineLifecycle";
import { FlowlineLBMS } from "./screens/FlowlineLBMS";
import { ForecastDashboard } from "./screens/ForecastDashboard";
import { GanttNetwork } from "./screens/GanttNetwork";
import { NarrativeReview } from "./screens/NarrativeReview";
import { Optioneering } from "./screens/Optioneering";
import { PortfolioRollup } from "./screens/PortfolioRollup";
import { ReportPackage } from "./screens/ReportPackage";
import { StatusUpdate } from "./screens/StatusUpdate";

const NAV = [
  { key: "portfolio", label: "Portfolio", icon: "layout-grid" },
  { key: "schedule", label: "Schedule", icon: "chart-gantt" },
  { key: "flowline", label: "Flowline", icon: "trending-up" },
  { key: "forecast", label: "Forecast & risk", icon: "activity" },
  { key: "update", label: "Status update", icon: "calendar-check" },
  { key: "optioneer", label: "What-if", icon: "layers" },
  { key: "compare", label: "Compare", icon: "git-compare" },
  { key: "baselines", label: "Baselines", icon: "git-branch" },
  { key: "reports", label: "Reports", icon: "file-down" },
  { key: "narrative", label: "Narrative", icon: "file-text" },
] as const;

const API_URL = (import.meta.env.VITE_API_URL as string | undefined) ?? "";

/**
 * App shell — fixed sidebar + top bar, with a dev "connect" bar (API token + project/narrative ids)
 * so the workspace can be driven against a live API. Screens mount in the main area, each bound to
 * the typed client. Theme persists to localStorage.
 */
export default function App() {
  const [active, setActive] = useState<string>("forecast");
  const [theme, setTheme] = useState<"light" | "dark">(
    () => (localStorage.getItem("tl-theme") as "light" | "dark") || "light",
  );
  const [token, setToken] = useState(() => localStorage.getItem("tl-token") ?? "");
  const [projectId, setProjectId] = useState(() => localStorage.getItem("tl-project") ?? "");
  const [narrativeId, setNarrativeId] = useState(() => localStorage.getItem("tl-narrative") ?? "");
  const [baselineId, setBaselineId] = useState(() => localStorage.getItem("tl-baseline") ?? "");

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("tl-theme", theme);
  }, [theme]);
  useEffect(() => { localStorage.setItem("tl-token", token); }, [token]);
  useEffect(() => { localStorage.setItem("tl-project", projectId); }, [projectId]);
  useEffect(() => { localStorage.setItem("tl-narrative", narrativeId); }, [narrativeId]);
  useEffect(() => { localStorage.setItem("tl-baseline", baselineId); }, [baselineId]);

  const client = useMemo(() => createClient({ baseUrl: API_URL, token }), [token]);

  const field: React.CSSProperties = {
    height: 28, padding: "0 8px", borderRadius: 6, border: "1px solid var(--border-1)",
    background: "var(--bg-surface)", fontFamily: "var(--font-mono)", fontSize: 12, color: "var(--fg-1)",
  };

  return (
    <div className="tl" style={{ display: "flex", height: "100vh", overflow: "hidden" }}>
      <aside style={{ width: 222, flex: "0 0 222px", borderRight: "1px solid var(--border-1)",
        background: "var(--bg-surface)", padding: 16, display: "flex", flexDirection: "column", gap: 6 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 8, fontWeight: 600, fontSize: 16,
          color: "var(--fg-1)", marginBottom: 12 }}>
          <Icon name="git-commit-horizontal" size={18} color="var(--primary-500)" /> Throughline
        </div>
        {NAV.map((n) => (
          <button key={n.key} onClick={() => setActive(n.key)}
            style={{ display: "flex", alignItems: "center", gap: 9, height: 34, padding: "0 10px", borderRadius: 6,
              border: "none", cursor: "pointer", textAlign: "left", fontSize: 13,
              background: active === n.key ? "var(--bg-selected)" : "transparent",
              color: active === n.key ? "var(--primary-700)" : "var(--fg-2)" }}>
            <Icon name={n.icon} size={18} />{n.label}
          </button>
        ))}
      </aside>

      <div style={{ flex: 1, display: "flex", flexDirection: "column", minWidth: 0 }}>
        <header style={{ height: 56, flex: "0 0 56px", borderBottom: "1px solid var(--border-1)",
          background: "var(--bg-surface)", display: "flex", alignItems: "center", gap: 10, padding: "0 16px" }}>
          <Eyebrow>Controls workspace</Eyebrow>
          <div style={{ flex: 1 }} />
          <input style={field} placeholder="bearer token" value={token} onChange={(e) => setToken(e.target.value)} />
          <input style={field} placeholder="project id" value={projectId} onChange={(e) => setProjectId(e.target.value)} />
          {active === "narrative" ? (
            <input style={field} placeholder="narrative id" value={narrativeId} onChange={(e) => setNarrativeId(e.target.value)} />
          ) : null}
          {active === "compare" ? (
            <input style={field} placeholder="baseline id" value={baselineId} onChange={(e) => setBaselineId(e.target.value)} />
          ) : null}
          <Button variant="ghost" icon={theme === "light" ? "moon" : "sun"} size="compact"
            onClick={() => setTheme(theme === "light" ? "dark" : "light")} />
        </header>

        <main style={{ flex: 1, overflow: "auto", minHeight: 0 }}>
          {active === "portfolio" ? (
            <PortfolioRollup client={client} onOpenProject={(id) => { setProjectId(id); setActive("forecast"); }} />
          ) : null}
          {active === "forecast" && projectId ? <ForecastDashboard client={client} projectId={projectId} /> : null}
          {active === "update" && projectId ? <StatusUpdate client={client} projectId={projectId} /> : null}
          {active === "optioneer" && projectId ? <Optioneering client={client} projectId={projectId} /> : null}
          {active === "baselines" && projectId ? <BaselineLifecycle client={client} projectId={projectId} /> : null}
          {active === "reports" && projectId ? <ReportPackage client={client} projectId={projectId} /> : null}
          {active === "schedule" && projectId ? <GanttNetwork client={client} projectId={projectId} /> : null}
          {active === "flowline" && projectId ? <FlowlineLBMS client={client} projectId={projectId} /> : null}
          {active === "compare" && projectId && baselineId ? (
            <BaselineCompare client={client} projectId={projectId} baselineId={baselineId} />
          ) : null}
          {active === "compare" && projectId && !baselineId ? (
            <div style={{ padding: 20, color: "var(--fg-3)" }}>Enter a baseline id to compare against.</div>
          ) : null}
          {active === "narrative" && narrativeId ? <NarrativeReview client={client} narrativeId={narrativeId} /> : null}
          {!projectId && active !== "narrative" && active !== "portfolio" ? (
            <div style={{ padding: 20, color: "var(--fg-3)" }}>Enter a bearer token + project id to begin.</div>
          ) : null}
          {active === "narrative" && !narrativeId ? (
            <div style={{ padding: 20, color: "var(--fg-3)" }}>Enter a narrative id to review.</div>
          ) : null}
        </main>
      </div>
    </div>
  );
}

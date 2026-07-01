import { useEffect, useMemo, useState } from "react";

import { Badge, Card, Eyebrow, Icon, Mono, Segmented, StatusDot } from "../components/ui";
import type { Client } from "../lib/api";
import type { PortfolioOut, PortfolioProject } from "../lib/types";

/**
 * Portfolio rollup — risk across all projects at once. A read projection over immutable per-project
 * snapshots (ADR 0002), never a live solver recompute: every number rolls up from a project's own
 * forecast. Milestone confidence (from the SRA P-bands) drives a RAG status; sort surfaces the at-risk
 * few first; click a project to drill into its forecast dashboard.
 */
type Rag = "red" | "amber" | "green";
type SortKey = "risk" | "exposure" | "drift";

function rag(confidence: number): Rag {
  if (confidence >= 0.8) return "green";
  if (confidence >= 0.6) return "amber";
  return "red";
}
const RAG_TONE: Record<Rag, "ok" | "warn" | "bad"> = { green: "ok", amber: "warn", red: "bad" };

const SORTERS: Record<SortKey, (a: PortfolioProject, b: PortfolioProject) => number> = {
  risk: (a, b) => a.milestone_confidence - b.milestone_confidence, // lowest confidence = most at risk
  exposure: (a, b) => b.delay_exposure_wd - a.delay_exposure_wd, // biggest exposure first
  drift: (a, b) => a.productivity_drift - b.productivity_drift, // most negative (worsening) first
};

export function PortfolioRollup({ client, onOpenProject }: {
  client: Client;
  onOpenProject: (projectId: string) => void;
}) {
  const [data, setData] = useState<PortfolioOut | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const [sort, setSort] = useState<SortKey>("risk");

  useEffect(() => {
    let alive = true;
    setLoading(true);
    setError(false);
    client.getPortfolio()
      .then((d) => { if (alive) { setData(d); setLoading(false); } })
      .catch(() => { if (alive) { setError(true); setLoading(false); } });
    return () => { alive = false; };
  }, [client]);

  const rows = useMemo(
    () => (data ? [...data.projects].sort(SORTERS[sort]) : []),
    [data, sort],
  );
  const atRisk = useMemo(
    () => (data ? data.projects.filter((p) => rag(p.milestone_confidence) !== "green").length : 0),
    [data],
  );

  if (loading) return <div style={{ padding: 20, color: "var(--fg-3)" }}>Loading the portfolio…</div>;
  if (error || !data) return <div style={{ padding: 20, color: "var(--bad-600)" }}>Couldn't load the portfolio.</div>;
  if (data.projects.length === 0) {
    return (
      <div style={{ maxWidth: 1120, margin: "0 auto", padding: 20 }}>
        <Eyebrow>Portfolio</Eyebrow>
        <Card style={{ marginTop: 16, padding: 32, textAlign: "center", color: "var(--fg-3)" }}>
          No projects in the portfolio yet.
        </Card>
      </div>
    );
  }

  return (
    <div style={{ maxWidth: 1120, margin: "0 auto", padding: 20 }}>
      <header style={{ display: "flex", alignItems: "flex-end", gap: 12, marginBottom: 16 }}>
        <div>
          <Eyebrow>Portfolio</Eyebrow>
          <h1 style={{ fontSize: 24, fontWeight: 600, color: "var(--fg-1)", margin: "4px 0 0" }}>
            Risk across the portfolio
          </h1>
        </div>
        <div style={{ flex: 1 }} />
        <Badge tone="neutral" icon="camera">snapshot projection</Badge>
      </header>

      <div style={{ display: "flex", gap: 12, marginBottom: 12 }}>
        <Tile label="Projects" value={data.project_count} />
        <Tile label="At risk" value={atRisk} tone={atRisk > 0 ? "bad" : undefined} testid="at-risk-count" />
        <Tile label="Total delay exposure"
          value={<><Mono>{data.total_delay_exposure_wd}</Mono> <span style={{ fontSize: 13, color: "var(--fg-3)" }}>wd</span></>}
          testid="total-exposure" />
      </div>

      <Card pad={0}>
        <div style={{ display: "flex", alignItems: "center", gap: 12, padding: "10px 16px", borderBottom: "1px solid var(--border-1)" }}>
          <Eyebrow style={{ flex: 1 }}>{data.project_count} projects</Eyebrow>
          <Eyebrow>Sort</Eyebrow>
          <Segmented<SortKey>
            value={sort} onChange={setSort}
            options={[{ value: "risk", label: "Risk" }, { value: "exposure", label: "Exposure" }, { value: "drift", label: "Drift" }]}
          />
        </div>

        <div style={{ display: "flex", height: 30, alignItems: "center", padding: "0 16px", gap: 0,
          fontFamily: "var(--font-mono)", fontSize: 10, textTransform: "uppercase", letterSpacing: "0.06em",
          color: "var(--fg-4)", borderBottom: "1px solid var(--border-2)" }}>
          <span style={{ width: 21 }} />
          <span style={{ width: 250 }}>Project</span>
          <span style={{ width: 150 }}>Confidence</span>
          <span style={{ width: 110 }}>Delay exposure</span>
          <span style={{ flex: 1 }}>Productivity drift</span>
        </div>

        {rows.map((p) => {
          const r = rag(p.milestone_confidence);
          return (
            <button key={p.project_id} data-testid="portfolio-row" data-rag={r} onClick={() => onOpenProject(p.project_id)}
              style={{ display: "flex", alignItems: "center", height: 52, width: "100%", padding: "0 16px", gap: 0,
                border: "none", borderBottom: "1px solid var(--border-2)", background: "transparent", cursor: "pointer", textAlign: "left" }}>
              <span style={{ width: 21 }}><StatusDot tone={RAG_TONE[r]} size={9} /></span>
              <span style={{ width: 250, minWidth: 0 }}>
                <div style={{ fontSize: 13.5, fontWeight: 500, color: "var(--fg-1)" }}>{p.name}</div>
                <Mono style={{ fontSize: 11, color: "var(--fg-3)" }}>{p.project_id}</Mono>
              </span>
              <span style={{ width: 150 }}>
                <div style={{ height: 8, borderRadius: 4, background: "var(--bg-sunken)", overflow: "hidden", marginBottom: 3 }}>
                  <div style={{ width: `${Math.round(p.milestone_confidence * 100)}%`, height: "100%", background: `var(--${RAG_TONE[r]}-500)`, opacity: 0.7 }} />
                </div>
                <Mono style={{ fontSize: 10, color: "var(--fg-3)" }}>P-band {Math.round(p.milestone_confidence * 100)}%</Mono>
              </span>
              <span style={{ width: 110 }}>
                <Mono tone={p.delay_exposure_wd > 0 ? "bad" : undefined} style={{ fontSize: 13, fontWeight: 500 }}>
                  {p.delay_exposure_wd} wd
                </Mono>
              </span>
              <span style={{ flex: 1, display: "flex", alignItems: "center", gap: 6 }}>
                <Icon name={p.productivity_drift > 0 ? "trending-up" : p.productivity_drift < 0 ? "trending-down" : "minus"}
                  size={15} color={p.productivity_drift > 0 ? "var(--ok-500)" : p.productivity_drift < 0 ? "var(--bad-500)" : "var(--fg-4)"} />
                <Mono style={{ fontSize: 12 }}>{(p.productivity_drift * 100).toFixed(0)}%</Mono>
                <span style={{ flex: 1 }} />
                <Icon name="chevron-right" size={16} color="var(--fg-4)" />
              </span>
            </button>
          );
        })}

        <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "11px 16px", fontSize: 11.5, color: "var(--fg-3)" }}>
          <Icon name="lock" size={13} color="var(--fg-4)" />
          A read projection over immutable per-project records — every number rolls up from a project&apos;s
          own forecast, not a live solver recompute (ADR 0002).
        </div>
      </Card>
    </div>
  );
}

function Tile({ label, value, tone, testid }: {
  label: string; value: React.ReactNode; tone?: "bad"; testid?: string;
}) {
  return (
    <div data-testid={testid} style={{ flex: 1, background: "var(--bg-surface)", border: "1px solid var(--border-1)",
      borderRadius: 8, padding: "13px 15px" }}>
      <Eyebrow style={{ marginBottom: 8 }}>{label}</Eyebrow>
      <div style={{ fontFamily: "var(--font-mono)", fontVariantNumeric: "tabular-nums", fontSize: 21, fontWeight: 500,
        color: tone === "bad" ? "var(--bad-600)" : "var(--fg-1)", whiteSpace: "nowrap" }}>{value}</div>
    </div>
  );
}

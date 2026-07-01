import { useState } from "react";

import { Badge, Button, Card, Eyebrow, Icon, Mono } from "../components/ui";
import type { Client } from "../lib/api";
import type { ForecastArtifact, ScenarioResult } from "../lib/types";

/**
 * B3 optioneering / what-if — run a scenario over the RCPSP/Pareto engine, compare the NON-DOMINATED
 * time / cost / peak-resource options, and promote a chosen one to a FORECAST (never a baseline, ADR
 * 0001). Bound to the scenario job + promote endpoints. The engine guarantees feasibility + dominance;
 * the screen lets a PM compare and choose.
 */
export function Optioneering({ client, projectId }: { client: Client; projectId: string }) {
  const [result, setResult] = useState<ScenarioResult | null>(null);
  const [forecast, setForecast] = useState<ForecastArtifact | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const [compress, setCompress] = useState("0.4");
  const [extra, setExtra] = useState("1");

  async function run() {
    setBusy(true); setError(false); setForecast(null);
    try {
      const r = await client.runScenario(projectId, {
        objectives: ["time", "cost", "peak_resource"],
        compress: Number(compress), extra_capacity: Number(extra),
      });
      setResult(r);
    } catch { setError(true); }
    finally { setBusy(false); }
  }

  async function promote(i: number) {
    if (!result?.job_id) return;
    setBusy(true);
    try { setForecast(await client.promoteScenario(projectId, result.job_id, i)); }
    finally { setBusy(false); }
  }

  const fieldStyle: React.CSSProperties = {
    height: 28, padding: "0 8px", borderRadius: 6, border: "1px solid var(--border-1)",
    background: "var(--bg-surface)", fontFamily: "var(--font-mono)", fontSize: 12, color: "var(--fg-1)", width: 70,
  };

  return (
    <div style={{ maxWidth: 1000, margin: "0 auto", padding: 20 }}>
      <header style={{ marginBottom: 16 }}>
        <Eyebrow>Optioneering</Eyebrow>
        <h1 style={{ fontSize: 24, fontWeight: 600, color: "var(--fg-1)", margin: "4px 0 0" }}>What-if &amp; trade-offs</h1>
      </header>

      <Card style={{ marginBottom: 14, display: "flex", alignItems: "flex-end", gap: 12, flexWrap: "wrap" }}>
        <Labeled label="Compress (crash)"><input style={fieldStyle} value={compress} onChange={(e) => setCompress(e.target.value)} /></Labeled>
        <Labeled label="Extra crew"><input style={fieldStyle} value={extra} onChange={(e) => setExtra(e.target.value)} /></Labeled>
        <Button variant="primary" icon="play" onClick={run} disabled={busy}>Run what-if</Button>
        <div style={{ flex: 1 }} />
        <span style={{ fontSize: 12, color: "var(--fg-3)" }}>
          options are the engine's non-dominated frontier — feasible by construction
        </span>
      </Card>

      {error ? (
        <Card style={{ padding: 20, color: "var(--bad-600)" }}>Couldn't run the what-if. Try again.</Card>
      ) : null}

      {forecast ? (
        <Card style={{ marginBottom: 14, display: "flex", alignItems: "center", gap: 10 }}>
          <Icon name="check" size={16} color="var(--ok-500)" />
          <span data-testid="promoted-forecast" style={{ color: "var(--fg-1)" }}>
            Promoted option to a <strong>forecast</strong> (origin scenario, status {forecast.status}) — never a baseline.
          </span>
        </Card>
      ) : null}

      {result ? (
        <Card pad={0}>
          <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "10px 16px",
            borderBottom: "1px solid var(--border-2)" }}>
            <Badge tone="primary" icon="layers">scenario frontier</Badge>
            <Mono style={{ color: "var(--fg-3)" }}>{result.options.length} non-dominated</Mono>
            <div style={{ flex: 1 }} />
            <span style={{ fontSize: 11.5, color: "var(--fg-4)" }}>objectives: {result.objectives.join(" · ")}</span>
          </div>
          <div style={{ display: "flex", gap: 12, padding: "6px 16px", fontSize: 10.5, textTransform: "uppercase",
            letterSpacing: 0.5, color: "var(--fg-4)", borderBottom: "1px solid var(--border-2)" }}>
            <span style={{ width: 70 }}>Time (wd)</span><span style={{ width: 70 }}>Cost</span>
            <span style={{ width: 90 }}>Peak crew</span><span style={{ flex: 1 }} />
          </div>
          {result.options.map((o, i) => (
            <div key={`${o.time}-${o.cost}-${o.peak_resource}`} data-testid="option-row"
              style={{ display: "flex", alignItems: "center", gap: 12,
              padding: "10px 16px", borderBottom: "1px solid var(--border-2)" }}>
              <Mono style={{ width: 70, fontSize: 14, fontWeight: 600, color: "var(--fg-1)" }}>{o.time}</Mono>
              <Mono style={{ width: 70, fontSize: 13, color: "var(--fg-2)" }}>{o.cost}</Mono>
              <Mono style={{ width: 90, fontSize: 13, color: "var(--fg-2)" }}>{o.peak_resource}</Mono>
              <Badge tone="neutral">{o.artifact}</Badge>
              <div style={{ flex: 1 }} />
              <Button variant="secondary" icon="arrow-up-right" size="compact" onClick={() => promote(i)} disabled={busy}>
                Promote
              </Button>
            </div>
          ))}
          <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "11px 16px", fontSize: 11.5, color: "var(--fg-3)" }}>
            <Icon name="lock" size={13} color="var(--fg-4)" />
            Promoting an option creates a forecast — re-baselining stays a separate governed action (ADR 0001).
          </div>
        </Card>
      ) : (!error ? <div style={{ padding: 20, color: "var(--fg-3)" }}>Run a what-if to compare options.</div> : null)}
    </div>
  );
}

function Labeled({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label style={{ display: "flex", flexDirection: "column", gap: 3 }}>
      <span style={{ fontSize: 10.5, textTransform: "uppercase", letterSpacing: 0.5, color: "var(--fg-4)" }}>{label}</span>
      {children}
    </label>
  );
}

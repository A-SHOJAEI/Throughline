import { useEffect, useState } from "react";

import { Card, CriticalityChip, Eyebrow, MetricTile, Mono, heatColor } from "../components/ui";
import type { Client } from "../lib/api";
import type { ForecastResult, Metrics } from "../lib/types";

/**
 * Forecast & risk dashboard — "why did the finish date move." Runs the Monte Carlo forecast via the
 * job-handle helper, then renders the percentile metric tiles, a finish-date probability fan, and the
 * driver-attribution tornado (bar width ∝ contribution score, fill = criticality heat), bound directly
 * to the SRA output the API returns.
 */
export function ForecastDashboard({ client, projectId }: { client: Client; projectId: string }) {
  const [fc, setFc] = useState<ForecastResult | null>(null);
  const [metrics, setMetrics] = useState<Metrics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    setError(false);
    Promise.all([client.runForecast(projectId), client.getMetrics(projectId)])
      .then(([r, m]) => { if (alive) { setFc(r); setMetrics(m); setLoading(false); } })
      .catch(() => { if (alive) { setError(true); setLoading(false); } });
    return () => { alive = false; };
  }, [client, projectId]);

  if (loading) return <div style={{ padding: 20, color: "var(--fg-3)" }}>Running forecast…</div>;
  if (error || !fc || !metrics) return <div style={{ padding: 20, color: "var(--bad-600)" }}>Couldn't run the forecast.</div>;

  const drivers = [...fc.drivers].sort((a, b) => b.score - a.score);
  const maxScore = Math.max(...drivers.map((d) => d.score), 1e-9);

  return (
    <div style={{ maxWidth: 1120, margin: "0 auto", padding: 20 }}>
      <header style={{ marginBottom: 16 }}>
        <Eyebrow>Forecast & risk</Eyebrow>
        <h1 style={{ fontSize: 24, fontWeight: 600, color: "var(--fg-1)", margin: "4px 0 0" }}>
          Probabilistic finish & driver attribution
        </h1>
      </header>

      <div style={{ display: "flex", gap: 12, marginBottom: 12 }}>
        <MetricTile label="P50" value={fc.percentiles.p50} />
        <MetricTile label="P80" value={fc.percentiles.p80} accent sub="commitment line" subTone="primary" />
        <MetricTile label="P90" value={fc.percentiles.p90} />
        <MetricTile label="SPI(t)" value={metrics.spi_t.toFixed(2)}
          sub={`SV(t) ${metrics.sv_t} wd`} subTone={metrics.sv_t < 0 ? "bad" : "ok"} />
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "1.35fr 1fr", gap: 12 }}>
        <Card>
          <Eyebrow style={{ marginBottom: 12 }}>Finish-date probability</Eyebrow>
          {/* Probability fan — P10→P90 markers along a baseline (blue prob scale). */}
          <svg viewBox="0 0 320 90" width="100%" height="110" role="img" aria-label="finish date probability fan">
            <rect x="40" y="20" width="250" height="50" fill="var(--prob-band)" />
            <line x1="8" y1="70" x2="312" y2="70" stroke="var(--border-2)" />
            {([["p10", 40, 3.5, "var(--prob-p10)"], ["p50", 140, 3.5, "var(--prob-p50)"],
               ["p80", 220, 5, "var(--prob-p80)"], ["p90", 290, 3.5, "var(--prob-p90)"]] as const).map(
              ([p, x, r, color]) => <circle key={p} cx={x} cy={70} r={r} fill={color} />,
            )}
          </svg>
        </Card>

        <Card>
          <Eyebrow style={{ marginBottom: 8 }}>Driver attribution</Eyebrow>
          {drivers.map((d) => (
            <div key={d.id} data-testid="driver-row"
              style={{ display: "flex", alignItems: "center", gap: 10, padding: "8px 0", borderBottom: "1px solid var(--border-2)" }}>
              <Mono style={{ fontSize: 12, width: 32, color: "var(--fg-3)" }}>{d.id}</Mono>
              <span style={{ fontSize: 12.5, width: 120, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                {d.name}
              </span>
              <CriticalityChip ci={d.criticality} />
              <div style={{ flex: 1, height: 18, background: "var(--bg-sunken)", borderRadius: 3, overflow: "hidden" }}>
                <div style={{ width: `${(d.score / maxScore) * 100}%`, height: "100%", background: heatColor(d.criticality) }} />
              </div>
              <Mono style={{ fontSize: 12, width: 44, textAlign: "right" }}>{d.score.toFixed(2)}</Mono>
            </div>
          ))}
        </Card>
      </div>
    </div>
  );
}

import { useEffect, useMemo, useState } from "react";

import { Badge, Card, Eyebrow, Icon, Mono } from "../components/ui";
import type { Client } from "../lib/api";
import type { Flowline, FlowlineOut } from "../lib/types";

/**
 * LBMS flowline — crew flow through locations over time. Location/zone on the Y axis, time on the X
 * axis; one polyline per activity whose slope literally is the production rate (steeper = faster). Bound
 * to GET /projects/{id}/flowline (a CPM projection over the one location model). Planned only for now —
 * actual flowlines + collision/continuity flags arrive with the reality-capture loop (Phase 4).
 */
const W = 920;
const PAD = { l: 96, r: 40, t: 18, b: 34 };
const ROW_H = 46;
const CAT = ["--cat-1", "--cat-2", "--cat-3", "--cat-4", "--cat-5", "--cat-6"];

export function FlowlineLBMS({ client, projectId }: { client: Client; projectId: string }) {
  const [data, setData] = useState<FlowlineOut | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    setError(false);
    client.getFlowline(projectId)
      .then((d) => { if (alive) { setData(d); setLoading(false); } })
      .catch(() => { if (alive) { setError(true); setLoading(false); } });
    return () => { alive = false; };
  }, [client, projectId]);

  const tMax = useMemo(() => {
    if (!data) return 1;
    return Math.max(1, ...data.flowlines.flatMap((f) => f.points.map(([t]) => t)));
  }, [data]);

  if (loading) return <div style={{ padding: 20, color: "var(--fg-3)" }}>Loading the flowline…</div>;
  if (error || !data) return <div style={{ padding: 20, color: "var(--bad-600)" }}>Couldn't load the flowline.</div>;
  if (data.locations.length === 0 || data.flowlines.length === 0) {
    return (
      <div style={{ maxWidth: 1120, margin: "0 auto", padding: 20 }}>
        <Eyebrow>Flowline</Eyebrow>
        <Card style={{ marginTop: 16, padding: 32, textAlign: "center", color: "var(--fg-3)" }}>
          No location-loaded schedule to chart yet — load a takt/flow plan with zones to see crew flow.
        </Card>
      </div>
    );
  }

  const locsN = data.locations.length;
  const plotH = locsN * ROW_H;
  const H = PAD.t + PAD.b + plotH;
  const plotW = W - PAD.l - PAD.r;
  const xOf = (t: number) => PAD.l + (t / tMax) * plotW;
  // location index 0 at the bottom (L1), top floors up; single zone sits mid-band.
  const yOf = (loc: number) => (locsN === 1 ? PAD.t + plotH / 2 : PAD.t + plotH * (1 - loc / (locsN - 1)));
  const strokeOf = (f: Flowline, i: number) => (f.critical ? "var(--crit-500)" : `var(${CAT[i % CAT.length]})`);

  return (
    <div style={{ maxWidth: 1180, margin: "0 auto", padding: 20 }}>
      <header style={{ display: "flex", alignItems: "flex-end", gap: 12, marginBottom: 16 }}>
        <div>
          <Eyebrow>Flowline · LBMS</Eyebrow>
          <h1 style={{ fontSize: 24, fontWeight: 600, color: "var(--fg-1)", margin: "4px 0 0" }}>
            Crew flow through locations
          </h1>
        </div>
        <div style={{ flex: 1 }} />
        <Badge tone="neutral" icon="layers">{locsN} zones · {data.flowlines.length} lines</Badge>
      </header>

      <div style={{ display: "grid", gridTemplateColumns: "1fr 290px", gap: 12, alignItems: "start" }}>
        <Card>
          <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label="LBMS flowline chart">
            {/* location bands + Y labels */}
            {data.locations.map((loc, i) => (
              <g key={loc}>
                <rect x={PAD.l} y={yOf(i) - ROW_H / 2} width={plotW} height={ROW_H}
                  fill={i % 2 === 0 ? "var(--bg-sunken)" : "transparent"} opacity={0.5} />
                <text x={PAD.l - 10} y={yOf(i) + 4} textAnchor="end"
                  style={{ fontFamily: "var(--font-mono)", fontSize: 11, fill: "var(--fg-3)" }}>{loc}</text>
              </g>
            ))}
            {/* X axis baseline */}
            <line x1={PAD.l} y1={PAD.t + plotH} x2={W - PAD.r} y2={PAD.t + plotH} stroke="var(--border-2)" />
            <text x={PAD.l} y={H - 8} style={{ fontFamily: "var(--font-mono)", fontSize: 10, fill: "var(--fg-4)" }}>data date</text>
            <text x={W - PAD.r} y={H - 8} textAnchor="end" style={{ fontFamily: "var(--font-mono)", fontSize: 10, fill: "var(--fg-4)" }}>
              +{Math.round(tMax)} wd
            </text>
            {/* flowlines — slope == production rate */}
            {data.flowlines.map((f, i) => (
              <polyline key={f.id} data-testid={`flowline-${f.id}`} data-points={JSON.stringify(f.points)}
                data-critical={String(f.critical)} fill="none" stroke={strokeOf(f, i)}
                strokeWidth={f.critical ? 3 : 2.25} strokeLinejoin="round"
                points={f.points.map(([t, loc]) => `${xOf(t)},${yOf(loc)}`).join(" ")} />
            ))}
            {data.flowlines.flatMap((f, i) => f.points.map(([t, loc], k) => (
              <circle key={`${f.id}-${k}`} cx={xOf(t)} cy={yOf(loc)} r={2.6} fill={strokeOf(f, i)} />
            )))}
          </svg>
        </Card>

        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <Card pad={14}>
            <div data-testid="flowline-legend">
              <Eyebrow style={{ marginBottom: 10 }}>Reading the chart</Eyebrow>
              <div style={{ fontSize: 12.5, color: "var(--fg-2)", lineHeight: 1.5 }}>
                Each line is one activity; its <strong>slope is the production rate</strong> (steeper = faster,
                locations per working day). Critical lines are drawn in <span style={{ color: "var(--crit-600)" }}>red</span>.
              </div>
            </div>
          </Card>

          <Card pad={14}>
            <Eyebrow style={{ marginBottom: 10 }}>Lines</Eyebrow>
            {data.flowlines.map((f, i) => (
              <div key={f.id} style={{ display: "flex", alignItems: "center", gap: 8, padding: "6px 0",
                borderBottom: "1px solid var(--border-2)" }}>
                <span style={{ width: 10, height: 10, borderRadius: 2, background: strokeOf(f, i) }} />
                <span style={{ flex: 1, fontSize: 12.5, color: "var(--fg-1)" }}>{f.name}</span>
                {f.critical ? <Badge tone="crit">critical</Badge> : null}
                <Mono style={{ fontSize: 11.5, color: "var(--fg-3)" }}>{f.production_rate.toFixed(2)}/wd</Mono>
              </div>
            ))}
          </Card>

          <div style={{ display: "flex", gap: 8, padding: "10px 12px", background: "var(--bg-sunken)",
            borderRadius: 8, fontSize: 11, color: "var(--fg-3)" }}>
            <Icon name="layers" size={14} color="var(--fg-4)" />
            Zones come from the one location model the reality-capture aggregation uses. Actual flowlines +
            collision/continuity flags arrive with field capture.
          </div>
        </div>
      </div>
    </div>
  );
}

import { useEffect, useState } from "react";

import { Mono, Segmented, StatusDot } from "../components/ui";
import type { Client } from "../lib/api";
import type { CpmActivity, CpmResult, RelationshipOut } from "../lib/types";

const ROW_H = 38;
const OVERSCAN = 6;

function floatTone(tf: number): "neg" | "zero" | "pos" {
  return tf < 0 ? "neg" : tf === 0 ? "zero" : "pos";
}

/**
 * Schedule — Gantt + network. Binds GET /cpm (signed total float + critical = TF<=0) and
 * /relationships. The Gantt is virtualized (only a window of rows is in the DOM over a full-height
 * spacer) so a 10k-activity schedule stays responsive. Float is colored by tone (neg/zero/pos);
 * critical bars use the crit-red thread. Bryntum is the production option — this canvas/SVG build
 * matches the visual spec without the commercial dependency.
 */
export function GanttNetwork({ client, projectId, viewportHeight = 640 }: {
  client: Client; projectId: string; viewportHeight?: number;
}) {
  const [cpm, setCpm] = useState<CpmResult | null>(null);
  const [rels, setRels] = useState<RelationshipOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const [view, setView] = useState<"gantt" | "network">("gantt");
  const [scrollTop, setScrollTop] = useState(0);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    setError(false);
    Promise.all([client.getCpm(projectId), client.getRelationships(projectId)])
      .then(([c, r]) => { if (alive) { setCpm(c); setRels(r); setLoading(false); } })
      .catch(() => { if (alive) { setError(true); setLoading(false); } });
    return () => { alive = false; };
  }, [client, projectId]);

  if (loading) return <div style={{ padding: 20, color: "var(--fg-3)" }}>Loading schedule…</div>;
  if (error || !cpm) return <div style={{ padding: 20, color: "var(--bad-600)" }}>Couldn't load the schedule.</div>;
  if (cpm.activities.length === 0) {
    return <div style={{ padding: 20, color: "var(--fg-3)" }}>No schedule imported yet. Connect a P6 / MSP file to begin.</div>;
  }

  const acts = cpm.activities;
  const total = acts.length;
  const first = Math.max(0, Math.floor(scrollTop / ROW_H) - OVERSCAN);
  const last = Math.min(total, first + Math.ceil(viewportHeight / ROW_H) + OVERSCAN * 2);
  const windowRows = acts.slice(first, last);
  const criticalCount = acts.filter((a) => a.critical).length;

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%" }}>
      <div style={{ display: "flex", alignItems: "center", gap: 10, padding: "12px 20px", borderBottom: "1px solid var(--border-1)" }}>
        <Segmented options={[{ value: "gantt", label: "Gantt" }, { value: "network", label: "Network" }]}
          value={view} onChange={setView} />
        <div style={{ flex: 1 }} />
        <Mono style={{ fontSize: 12, color: "var(--crit-600)" }}>{criticalCount} critical</Mono>
      </div>

      {view === "gantt" ? (
        <div data-testid="gantt-scroll" onScroll={(e) => setScrollTop((e.target as HTMLDivElement).scrollTop)}
          style={{ flex: 1, overflow: "auto", height: viewportHeight }}>
          <div data-testid="gantt-spacer" style={{ height: total * ROW_H, position: "relative" }}>
            {windowRows.map((a, i) => <GanttRow key={a.id} a={a} top={(first + i) * ROW_H} />)}
          </div>
        </div>
      ) : (
        <NetworkView acts={acts} rels={rels} />
      )}
    </div>
  );
}

function GanttRow({ a, top }: { a: CpmActivity; top: number }) {
  const tone = floatTone(a.total_float);
  const toneColor = tone === "neg" ? "var(--negfloat-500)" : tone === "zero" ? "var(--crit-600)" : "var(--fg-3)";
  return (
    <div data-testid="gantt-row" style={{ position: "absolute", top, left: 0, right: 0, height: ROW_H,
      display: "flex", alignItems: "center", gap: 10, padding: "0 14px", borderBottom: "1px solid var(--border-2)" }}>
      <Mono style={{ fontSize: 11.5, width: 56, color: "var(--fg-3)" }}>{a.source_code}</Mono>
      <span style={{ flex: 1, fontSize: 12.5, display: "flex", alignItems: "center", gap: 8,
        whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
        {a.critical ? <StatusDot tone="crit" size={6} style={{ flex: "0 0 auto" }} /> : null}
        {a.name}
      </span>
      <Mono style={{ fontSize: 11.5, width: 52, textAlign: "right", color: "var(--fg-2)" }}>{a.duration_days} d</Mono>
      <span data-tone={tone} style={{ fontFamily: "var(--font-mono)", fontVariantNumeric: "tabular-nums slashed-zero",
        fontSize: 11.5, width: 64, textAlign: "right", color: toneColor, fontWeight: tone === "pos" ? 400 : 500 }}>
        {a.total_float > 0 ? "+" : ""}{a.total_float} wd
      </span>
      <div style={{ flex: "0 0 200px", height: 16, position: "relative", background: "var(--bg-sunken)", borderRadius: 3 }}>
        {a.critical ? (
          <span data-testid="crit-marker" style={{ position: "absolute", left: 0, top: 0, height: "100%", width: "60%", background: "var(--crit-500)", borderRadius: 3 }} />
        ) : (
          <span style={{ position: "absolute", left: 0, top: 0, height: "100%", width: "50%", background: "var(--cat-1)", borderRadius: 3 }} />
        )}
      </div>
    </div>
  );
}

function NetworkView({ acts, rels }: { acts: CpmActivity[]; rels: RelationshipOut[] }) {
  const critCodes = new Set(acts.filter((a) => a.critical).map((a) => a.source_code));
  const pos = new Map(acts.map((a, i) => [a.source_code, { x: 20 + (i % 4) * 180, y: 20 + Math.floor(i / 4) * 110 }]));
  return (
    <div style={{ flex: 1, overflow: "auto", position: "relative", padding: 20, minHeight: 200 }}>
      <svg style={{ position: "absolute", inset: 0, width: "100%", height: "100%", pointerEvents: "none" }}>
        {rels.map((r) => {
          const a = pos.get(r.predecessor);
          const b = pos.get(r.successor);
          if (!a || !b) return null;
          const crit = critCodes.has(r.predecessor) && critCodes.has(r.successor);
          return <line key={r.id} data-testid="network-edge" x1={a.x + 148} y1={a.y + 31} x2={b.x} y2={b.y + 31}
            stroke={crit ? "var(--crit-500)" : "var(--border-3)"} strokeWidth={crit ? 2 : 1.25} />;
        })}
      </svg>
      {acts.map((a) => {
        const p = pos.get(a.source_code)!;
        return (
          <div key={a.id} data-testid="network-node" style={{ position: "absolute", left: p.x, top: p.y, width: 148, height: 62,
            background: "var(--bg-surface)", border: "1px solid var(--border-1)",
            borderLeft: `3px solid ${a.critical ? "var(--crit-500)" : "var(--cat-1)"}`, borderRadius: 6, padding: 8 }}>
            <Mono style={{ fontSize: 11, color: "var(--fg-3)" }}>{a.source_code}</Mono>
            <div style={{ fontSize: 11.5, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{a.name}</div>
          </div>
        );
      })}
    </div>
  );
}

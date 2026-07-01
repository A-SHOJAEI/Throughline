import { useEffect, useState } from "react";

import { Badge, Card, Eyebrow, Icon, Mono } from "../components/ui";
import type { Client } from "../lib/api";
import type { CompareOut } from "../lib/types";

/**
 * Baseline-vs-current compare — exactly what changed between the approved baseline and the current /
 * forecast schedule, for change control and claim support. Bound to GET /projects/{id}/compare (the
 * serialized cpm.diff). The baseline is an immutable read-only reference (ADR 0001); only the current
 * side moved. Every change is attributed in working days. Grouped by change type (the engine diff has
 * no WBS column, so we don't fabricate one).
 */
const signed = (n: number) => (n > 0 ? `+${n}` : `${n}`);

type Tone = "ok" | "bad" | "warn" | "primary" | "neutral";

function isEmpty(d: CompareOut): boolean {
  return (
    d.added_activities.length + d.removed_activities.length + d.duration_changes.length +
    d.constraint_changes.length + d.date_shifts.length + d.logic_added.length +
    d.logic_removed.length + d.logic_retyped.length + d.lag_changes.length
  ) === 0;
}

export function BaselineCompare({ client, projectId, baselineId }: {
  client: Client; projectId: string; baselineId: string;
}) {
  const [data, setData] = useState<CompareOut | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    setError(false);
    client.getCompare(projectId, baselineId)
      .then((d) => { if (alive) { setData(d); setLoading(false); } })
      .catch(() => { if (alive) { setError(true); setLoading(false); } });
    return () => { alive = false; };
  }, [client, projectId, baselineId]);

  if (loading) return <div style={{ padding: 20, color: "var(--fg-3)" }}>Loading the comparison…</div>;
  if (error || !data) return <div style={{ padding: 20, color: "var(--bad-600)" }}>Couldn't load the comparison.</div>;

  const logicCount = data.logic_added.length + data.logic_removed.length + data.logic_retyped.length + data.lag_changes.length;
  const counts: { key: string; label: string; n: number; icon: string; tone: Tone }[] = [
    { key: "added", label: "Added", n: data.added_activities.length, icon: "plus", tone: "ok" },
    { key: "removed", label: "Removed", n: data.removed_activities.length, icon: "minus", tone: "bad" },
    { key: "duration", label: "Duration", n: data.duration_changes.length, icon: "clock", tone: "warn" },
    { key: "shift", label: "Shifted", n: data.date_shifts.length, icon: "move-horizontal", tone: "warn" },
    { key: "logic", label: "Logic", n: logicCount, icon: "waypoints", tone: "primary" },
    { key: "constraint", label: "Constraint", n: data.constraint_changes.length, icon: "anchor", tone: "neutral" },
  ];

  return (
    <div style={{ maxWidth: 1120, margin: "0 auto", padding: 20 }}>
      <header style={{ marginBottom: 16 }}>
        <Eyebrow>Change control</Eyebrow>
        <h1 style={{ fontSize: 24, fontWeight: 600, color: "var(--fg-1)", margin: "4px 0 0" }}>Baseline vs. current</h1>
      </header>

      {/* Reference ↔ compared header — make it unmistakable the baseline is the fixed side. */}
      <div style={{ display: "flex", alignItems: "stretch", marginBottom: 14, border: "1px solid var(--border-1)",
        borderRadius: 8, overflow: "hidden", background: "var(--bg-surface)", boxShadow: "var(--shadow-1)" }}>
        <div style={{ flex: 1, padding: "13px 16px", background: "var(--bg-sunken)" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
            <Icon name="lock" size={13} color="var(--fg-4)" />
            <Eyebrow>Baseline · read-only</Eyebrow>
          </div>
          <div style={{ fontSize: 14, fontWeight: 600, color: "var(--fg-1)", marginTop: 4 }}>Approved baseline</div>
          <Mono style={{ fontSize: 11.5, color: "var(--fg-3)" }}>immutable reference (ADR 0001)</Mono>
        </div>
        <div style={{ display: "flex", alignItems: "center", padding: "0 14px" }}>
          <Icon name="arrow-right" size={18} color="var(--fg-4)" />
        </div>
        <div style={{ flex: 1, padding: "13px 16px" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
            <span style={{ width: 8, height: 8, borderRadius: 999, background: "var(--primary-500)" }} />
            <Eyebrow style={{ color: "var(--primary-600)" }}>Current · moved</Eyebrow>
          </div>
          <div style={{ fontSize: 14, fontWeight: 600, color: "var(--fg-1)", marginTop: 4 }}>Current forecast</div>
          <Mono style={{ fontSize: 11.5, color: "var(--fg-3)" }}>the only side that moved</Mono>
        </div>
      </div>

      {/* summary counts */}
      <div style={{ display: "flex", gap: 10, marginBottom: 14, flexWrap: "wrap" }}>
        {counts.map((c) => (
          <div key={c.key} data-testid={`count-${c.key}`} style={{ flex: 1, minWidth: 120, background: "var(--bg-surface)",
            border: "1px solid var(--border-1)", borderRadius: 8, padding: "11px 14px", display: "flex", alignItems: "center", gap: 10 }}>
            <Icon name={c.icon} size={15} color={`var(--${c.tone === "neutral" ? "fg-3" : c.tone + "-600"})`} />
            <div>
              <Mono style={{ fontSize: 18, fontWeight: 600, color: "var(--fg-1)" }}>{c.n}</Mono>
              <div style={{ fontSize: 11, color: "var(--fg-3)" }}>{c.label}</div>
            </div>
          </div>
        ))}
      </div>

      {isEmpty(data) ? (
        <Card style={{ padding: 32, textAlign: "center", color: "var(--fg-3)" }}>
          <Icon name="check" size={20} color="var(--ok-500)" />
          <div style={{ marginTop: 6 }}>No differences — the current schedule is identical to the baseline.</div>
        </Card>
      ) : (
        <Card pad={0}>
          <Section title="Added" tone="ok" icon="plus"
            rows={data.added_activities.map((code) => ({ code, detail: "new activity" }))} />
          <Section title="Removed" tone="bad" icon="minus"
            rows={data.removed_activities.map((code) => ({ code, detail: "removed activity" }))} />
          <Section title="Duration" tone="warn" icon="clock"
            rows={data.duration_changes.map((c) => ({
              code: c.code, detail: `Duration ${c.baseline} d → ${c.current} d`, deltaWd: c.current - c.baseline }))} />
          {/* Start AND finish are each attributed in the detail; no single delta chip — they can differ. */}
          <Section title="Date shifts" tone="warn" icon="move-horizontal"
            rows={data.date_shifts.map((s) => ({
              code: s.code, detail: `Start ${signed(s.es_shift_wd)} wd · Finish ${signed(s.ef_shift_wd)} wd` }))} />
          <Section title="Logic" tone="primary" icon="waypoints"
            rows={[
              ...data.logic_added.map((r) => ({ code: `${r.predecessor} → ${r.successor}`, detail: `added ${r.type}` })),
              ...data.logic_removed.map((r) => ({ code: `${r.predecessor} → ${r.successor}`, detail: `removed ${r.type}` })),
              ...data.logic_retyped.map((r) => ({ code: `${r.predecessor} → ${r.successor}`, detail: `${r.from} → ${r.to}` })),
              ...data.lag_changes.map((r) => ({ code: `${r.predecessor} → ${r.successor}`, detail: `lag ${r.from} → ${r.to} d` })),
            ]} />
          <Section title="Constraint" tone="neutral" icon="anchor"
            rows={data.constraint_changes.map((c) => ({
              code: c.code, detail: `${c.baseline?.type ?? "none"} → ${c.current?.type ?? "none"}` }))} />

          <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "11px 16px", fontSize: 11.5, color: "var(--fg-3)" }}>
            <Icon name="lock" size={13} color="var(--fg-4)" />
            The baseline never moves; re-baselining is a separate, governed multi-approval action (ADR 0001).
          </div>
        </Card>
      )}
    </div>
  );
}

function Section({ title, tone, icon, rows }: {
  title: string; tone: Tone; icon: string; rows: { code: string; detail: string; deltaWd?: number }[];
}) {
  if (rows.length === 0) return null;
  return (
    <>
      <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "8px 16px",
        background: "var(--bg-canvas)", borderBottom: "1px solid var(--border-2)" }}>
        <Badge tone={tone === "neutral" ? "neutral" : tone} icon={icon}>{title}</Badge>
        <span style={{ fontSize: 11, color: "var(--fg-4)" }}>{rows.length}</span>
      </div>
      {rows.map((r, i) => (
        <div key={`${r.code}-${i}`} style={{ display: "flex", alignItems: "center", gap: 12, padding: "10px 16px",
          borderBottom: "1px solid var(--border-2)" }}>
          <Mono style={{ width: 90, flex: "0 0 90px", fontSize: 12.5, color: "var(--fg-2)" }}>{r.code}</Mono>
          <span style={{ flex: 1, fontFamily: "var(--font-mono)", fontSize: 12, color: "var(--fg-2)" }}>{r.detail}</span>
          {r.deltaWd != null ? (
            <Mono tone={r.deltaWd > 0 ? "bad" : r.deltaWd < 0 ? "ok" : undefined}
              style={{ width: 60, textAlign: "right", fontSize: 12.5, fontWeight: 500 }}>
              {signed(r.deltaWd)} wd
            </Mono>
          ) : null}
        </div>
      ))}
    </>
  );
}

/* Throughline web kit — Baseline-vs-current compare (from cpm.diff) */
const { useState: useStateBc } = React;

const CHANGE_META = {
  added: { label: "Added", icon: "plus", tone: "ok" },
  removed: { label: "Removed", icon: "minus", tone: "bad" },
  shift: { label: "Shifted", icon: "move-horizontal", tone: "warn" },
  logic: { label: "Logic", icon: "waypoints", tone: "primary" },
  duration: { label: "Duration", icon: "clock", tone: "warn" },
  constraint: { label: "Constraint", icon: "anchor", tone: "neutral" },
};

function ChangeRow({ c }) {
  const m = CHANGE_META[c.type];
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 12, padding: "10px 16px", borderBottom: "1px solid var(--border-2)", background: c.movedFinish ? "var(--bad-50)" : "transparent" }}>
      <div style={{ width: 26, height: 26, flex: "0 0 auto", borderRadius: 6, background: `var(--${m.tone === "neutral" ? "n-100" : m.tone === "primary" ? "primary-50" : m.tone + "-50"})`, display: "flex", alignItems: "center", justifyContent: "center" }}>
        <Icon name={m.icon} size={14} color={`var(--${m.tone === "neutral" ? "fg-3" : m.tone + "-600"})`} />
      </div>
      <Mono style={{ width: 52, flex: "0 0 52px", fontSize: 12, color: "var(--fg-3)" }}>{c.id}</Mono>
      <div style={{ width: 220, flex: "0 0 220px", minWidth: 0 }}>
        <div style={{ fontSize: 13, color: "var(--fg-1)", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{c.name}</div>
        <span style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-4)", textTransform: "uppercase", letterSpacing: "0.04em" }}>{m.label}</span>
      </div>
      <div style={{ flex: 1, minWidth: 0, fontFamily: "var(--font-mono)", fontSize: 12, color: "var(--fg-2)", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{c.detail}</div>
      {c.deltaWd != null && <Mono style={{ width: 54, textAlign: "right", fontSize: 12.5, fontWeight: 500, color: c.deltaWd > 0 ? "var(--bad-500)" : "var(--ok-600)" }}>{c.deltaWd > 0 ? "+" : ""}{c.deltaWd} wd</Mono>}
      <div style={{ width: 118, flex: "0 0 118px", display: "flex", justifyContent: "flex-end", gap: 5 }}>
        {c.movedCritical && <Badge tone="crit" mono style={{ height: 19, fontSize: 9.5 }}>critical path</Badge>}
        {c.movedFinish && <Badge tone="bad" mono style={{ height: 19, fontSize: 9.5 }}>finish</Badge>}
      </div>
    </div>
  );
}

function BaselineCompareScreen() {
  const d = window.TL.diff;
  const [filter, setFilter] = useStateBc("All");
  const filters = ["All", "Added", "Removed", "Shifted", "Logic", "Constraint"];
  const filterKey = { Added: "added", Removed: "removed", Shifted: "shift", Logic: "logic", Constraint: "constraint" };
  const groups = d.groups.map((g) => ({ ...g, changes: filter === "All" ? g.changes : g.changes.filter((c) => c.type === filterKey[filter]) })).filter((g) => g.changes.length);
  const s = d.summary;

  return (
    <div style={{ padding: 20, maxWidth: 1080, margin: "0 auto" }}>
      <div style={{ display: "flex", alignItems: "flex-end", gap: 12, marginBottom: 16 }}>
        <div>
          <Eyebrow style={{ marginBottom: 6 }}>Change control</Eyebrow>
          <h1 style={{ fontSize: 24, fontWeight: 600, color: "var(--fg-1)", margin: 0, letterSpacing: "-0.01em" }}>Baseline vs. current</h1>
        </div>
        <div style={{ flex: 1 }} />
        <Button variant="secondary" size="sm" icon="download">Export diff</Button>
      </div>

      {/* baseline ↔ current header */}
      <div style={{ display: "flex", alignItems: "stretch", gap: 0, marginBottom: 12, border: "1px solid var(--border-1)", borderRadius: 8, overflow: "hidden", background: "var(--bg-surface)", boxShadow: "var(--shadow-1)" }}>
        <div style={{ flex: 1, padding: "13px 16px", background: "var(--bg-sunken)" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 7, marginBottom: 3 }}>
            <Icon name="lock" size={13} color="var(--fg-4)" />
            <Eyebrow>Reference · read-only</Eyebrow>
          </div>
          <div style={{ fontSize: 14, fontWeight: 600, color: "var(--fg-1)" }}>{d.baseline}</div>
          <Mono style={{ fontSize: 11.5, color: "var(--fg-3)" }}>approved {d.baselineDate}</Mono>
        </div>
        <div style={{ display: "flex", alignItems: "center", padding: "0 14px", background: "var(--bg-surface)" }}>
          <Icon name="arrow-right" size={18} color="var(--fg-4)" />
        </div>
        <div style={{ flex: 1, padding: "13px 16px" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 7, marginBottom: 3 }}>
            <span style={{ width: 8, height: 8, borderRadius: "50%", background: "var(--primary-500)" }} />
            <Eyebrow style={{ color: "var(--primary-600)" }}>Compared · moved</Eyebrow>
          </div>
          <div style={{ fontSize: 14, fontWeight: 600, color: "var(--fg-1)" }}>{d.current}</div>
          <Mono style={{ fontSize: 11.5, color: "var(--fg-3)" }}>data date {d.currentDate}</Mono>
        </div>
      </div>

      {/* summary counts */}
      <div style={{ display: "flex", gap: 10, marginBottom: 14, flexWrap: "wrap" }}>
        {[["added", s.added, "Added"], ["removed", s.removed, "Removed"], ["shift", s.shifted, "Shifted"], ["logic", s.logic, "Logic"], ["duration", s.duration, "Duration"], ["constraint", s.constraint, "Constraint"]].map(([k, n, lbl]) => {
          const m = CHANGE_META[k];
          return (
            <div key={k} style={{ flex: 1, minWidth: 96, display: "flex", alignItems: "center", gap: 9, padding: "9px 12px", border: "1px solid var(--border-1)", borderRadius: 8, background: "var(--bg-surface)" }}>
              <Icon name={m.icon} size={15} color={`var(--${m.tone === "neutral" ? "fg-3" : m.tone + "-600"})`} />
              <div><Mono style={{ fontSize: 18, fontWeight: 600, color: "var(--fg-1)" }}>{n}</Mono><div style={{ fontSize: 11, color: "var(--fg-3)" }}>{lbl}</div></div>
            </div>
          );
        })}
      </div>

      {/* "what moved the date" callout */}
      <div style={{ display: "flex", alignItems: "center", gap: 12, padding: "12px 16px", marginBottom: 14, background: "var(--crit-bg)", border: "1px solid var(--bad-100)", borderRadius: 8 }}>
        <Icon name="git-commit-horizontal" size={18} color="var(--crit-600)" />
        <div style={{ fontSize: 13, color: "var(--fg-2)", lineHeight: 1.5, flex: 1 }}>
          <b style={{ color: "var(--fg-1)" }}>{s.movedCritical} changes moved the critical path</b> and <b style={{ color: "var(--fg-1)" }}>{s.movedFinish} moved substantial completion</b> (+9 wd). These are the changes that matter for the claim — the rest are housekeeping.
        </div>
      </div>

      {/* diff table */}
      <Card pad={0}>
        <div style={{ display: "flex", alignItems: "center", gap: 12, padding: "10px 16px", borderBottom: "1px solid var(--border-1)", background: "var(--bg-sunken)" }}>
          <Eyebrow style={{ flex: 1 }}>Changes · grouped by WBS</Eyebrow>
          <Segmented options={filters} value={filter} onChange={setFilter} />
        </div>
        {groups.length === 0 ? (
          <div style={{ padding: "32px 16px", textAlign: "center", color: "var(--fg-3)", fontSize: 13 }}>No changes of this type.</div>
        ) : groups.map((g) => (
          <div key={g.wbs}>
            <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "8px 16px", background: "var(--bg-canvas)", borderBottom: "1px solid var(--border-2)" }}>
              <Icon name="folder" size={13} color="var(--fg-4)" />
              <span style={{ fontFamily: "var(--font-mono)", fontSize: 11.5, color: "var(--fg-2)", fontWeight: 500 }}>{g.wbs}</span>
              <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--fg-4)" }}>· {g.changes.length}</span>
            </div>
            {g.changes.map((c, i) => <ChangeRow key={c.id + i} c={c} />)}
          </div>
        ))}
        <div style={{ padding: "11px 16px", display: "flex", alignItems: "center", gap: 8 }}>
          <Icon name="lock" size={13} color="var(--fg-4)" />
          <span style={{ fontSize: 11.5, color: "var(--fg-3)" }}>The baseline is immutable (ADR 0001) — only the current/forecast side moved. Re-baselining is a separate governed, multi-approval action.</span>
        </div>
      </Card>
    </div>
  );
}

Object.assign(window, { BaselineCompareScreen });

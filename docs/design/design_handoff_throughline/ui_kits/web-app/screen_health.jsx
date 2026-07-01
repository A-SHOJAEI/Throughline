/* Throughline web kit — Schedule health report (DCMA-14 + GAO) */
function GaoCard({ g }) {
  return (
    <div style={{ flex: 1, background: "var(--bg-surface)", border: `1px solid ${g.pass ? "var(--border-1)" : "var(--bad-100)"}`, borderRadius: 8, padding: "12px 14px", boxShadow: "var(--shadow-1)" }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 8 }}>
        <StatusDot tone={g.pass ? "ok" : "bad"} />
        <span style={{ fontSize: 13.5, fontWeight: 600, color: "var(--fg-1)" }}>{g.label}</span>
      </div>
      <div style={{ fontFamily: "var(--font-mono)", fontSize: 10.5, color: "var(--fg-3)", lineHeight: 1.4 }}>{g.of}</div>
    </div>
  );
}

function CheckRow({ c }) {
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 12, padding: "11px 16px", borderBottom: "1px solid var(--border-2)", background: c.pass ? "transparent" : "var(--bad-50)" }}>
      <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--fg-4)", width: 20, flex: "0 0 20px" }}>{String(c.n).padStart(2, "0")}</span>
      <StatusDot tone={c.pass ? "ok" : "bad"} />
      <div style={{ width: 196, flex: "0 0 196px" }}>
        <div style={{ fontSize: 13, color: "var(--fg-1)", fontWeight: 500 }}>{c.label}</div>
      </div>
      <div style={{ flex: 1, minWidth: 0, fontSize: 12, color: "var(--fg-3)", lineHeight: 1.4, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{c.detail}</div>
      <Mono style={{ width: 64, textAlign: "right", fontSize: 13, fontWeight: 500, color: c.pass ? "var(--fg-1)" : "var(--bad-600)" }}>{c.value}</Mono>
      <Mono style={{ width: 64, textAlign: "right", fontSize: 11.5, color: "var(--fg-4)" }}>{c.thr}</Mono>
      <Badge tone={c.pass ? "ok" : "bad"} style={{ width: 52, justifyContent: "center", height: 20 }}>{c.pass ? "Pass" : "Fail"}</Badge>
    </div>
  );
}

function HealthScreen() {
  const d = window.TL.dcma;
  return (
    <div style={{ padding: 20, maxWidth: 1060, margin: "0 auto" }}>
      <div style={{ display: "flex", alignItems: "flex-end", gap: 12, marginBottom: 16 }}>
        <div>
          <Eyebrow style={{ marginBottom: 6 }}>Schedule health</Eyebrow>
          <h1 style={{ fontSize: 24, fontWeight: 600, color: "var(--fg-1)", margin: 0, letterSpacing: "-0.01em" }}>DCMA-14 &amp; GAO assessment</h1>
        </div>
        <div style={{ flex: 1 }} />
        <Button variant="secondary" size="sm" icon="download">Export report</Button>
        <Button variant="secondary" size="sm" icon="git-compare">Compare run</Button>
      </div>

      {/* overall + GAO */}
      <Card pad={16} style={{ marginBottom: 12 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 16, marginBottom: 14 }}>
          <div style={{ display: "flex", alignItems: "baseline", gap: 10 }}>
            <span style={{ fontFamily: "var(--font-mono)", fontSize: 34, fontWeight: 600, color: "var(--fg-1)", lineHeight: 1 }}>{d.passCount}<span style={{ color: "var(--fg-4)", fontSize: 22 }}>/{d.total}</span></span>
            <span style={{ fontSize: 13, color: "var(--fg-3)" }}>checks pass</span>
          </div>
          <Badge tone="bad" icon="triangle-alert" style={{ height: 24 }}>3 checks need attention</Badge>
          <div style={{ flex: 1 }} />
          <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--fg-4)" }}>Hygiene baseline · not proof of quality (Winter)</span>
        </div>
        <div style={{ display: "flex", gap: 10 }}>
          {d.gao.map((g) => <GaoCard key={g.key} g={g} />)}
        </div>
      </Card>

      {/* DCMA table */}
      <Card pad={0}>
        <div style={{ display: "flex", alignItems: "center", gap: 12, padding: "10px 16px", borderBottom: "1px solid var(--border-1)", background: "var(--bg-sunken)" }}>
          <Eyebrow style={{ flex: 1 }}>The 14-point assessment</Eyebrow>
          <span style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-4)", width: 64, textAlign: "right" }}>Value</span>
          <span style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-4)", width: 64, textAlign: "right" }}>Threshold</span>
          <span style={{ width: 52 }} />
        </div>
        {d.checks.map((c) => <CheckRow key={c.n} c={c} />)}
        <div style={{ padding: "12px 16px", display: "flex", alignItems: "center", gap: 8 }}>
          <Icon name="lock" size={13} color="var(--fg-4)" />
          <span style={{ fontSize: 11.5, color: "var(--fg-3)" }}>Thresholds are pinned by a contract test — they do not drift between runs (ADR 0006). Assessed against {window.TL.project.activitiesTotal.toLocaleString()} activities at data date {window.TL.project.dataDate}.</span>
        </div>
      </Card>
    </div>
  );
}

Object.assign(window, { HealthScreen });

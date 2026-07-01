/* Throughline web kit — Portfolio rollup (cross-project, read projection over snapshots) */
const { useState: useStatePf } = React;

const RAG = { red: "bad", amber: "warn", green: "ok" };

function ProjectRow({ p, onOpen }) {
  const tone = RAG[p.rag];
  const slipNeg = p.slipWd > 0;
  return (
    <button onClick={() => onOpen(p)} style={{ display: "flex", alignItems: "center", gap: 0, width: "100%", height: 52, padding: "0 16px", border: "none", borderBottom: "1px solid var(--border-2)", background: "transparent", cursor: "pointer", textAlign: "left" }}
      onMouseEnter={(e) => e.currentTarget.style.background = "var(--bg-hover)"} onMouseLeave={(e) => e.currentTarget.style.background = "transparent"}>
      <StatusDot tone={tone} size={9} style={{ marginRight: 12 }} />
      <div style={{ width: 250, flex: "0 0 250px", minWidth: 0 }}>
        <div style={{ fontSize: 13.5, fontWeight: 500, color: "var(--fg-1)", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{p.name}</div>
        <Mono style={{ fontSize: 11, color: "var(--fg-3)" }}>{p.id}</Mono>
      </div>
      {/* milestone confidence */}
      <div style={{ width: 132, flex: "0 0 132px" }}>
        <Mono style={{ fontSize: 12.5, color: "var(--fg-1)" }}>{p.p80}</Mono>
        <div style={{ fontFamily: "var(--font-mono)", fontSize: 10.5, color: "var(--fg-3)" }}>vs {p.milestone}</div>
      </div>
      {/* slip */}
      <div style={{ width: 70, flex: "0 0 70px" }}>
        {p.conf === "low" ? <Badge tone="neutral" mono style={{ height: 19, fontSize: 10 }}>low conf</Badge>
          : <Mono style={{ fontSize: 13, fontWeight: 500, color: slipNeg ? "var(--bad-500)" : "var(--ok-600)" }}>{slipNeg ? "+" : ""}{p.slipWd} wd</Mono>}
      </div>
      {/* confidence band (P-band width) */}
      <div style={{ width: 130, flex: "0 0 130px", paddingRight: 14 }}>
        <div style={{ height: 8, borderRadius: 4, background: "var(--bg-sunken)", position: "relative", overflow: "hidden" }}>
          <div style={{ position: "absolute", left: 0, top: 0, bottom: 0, width: `${Math.min(100, p.band * 2.2)}%`, background: p.conf === "low" ? "repeating-linear-gradient(90deg,var(--n-300),var(--n-300) 3px,transparent 3px,transparent 6px)" : `var(--${tone}-500)`, opacity: p.conf === "low" ? 0.7 : 0.55, borderRadius: 4 }} />
        </div>
        <div style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-4)", marginTop: 3 }}>±{p.band} wd band</div>
      </div>
      {/* productivity drift */}
      <div style={{ width: 72, flex: "0 0 72px", display: "flex", alignItems: "center", gap: 5 }}>
        <Icon name={p.drift > 0 ? "trending-up" : p.drift < 0 ? "trending-down" : "minus"} size={15} color={p.drift > 0 ? "var(--ok-500)" : p.drift < 0 ? "var(--bad-500)" : "var(--fg-4)"} />
        <Mono style={{ fontSize: 12, color: p.drift > 0 ? "var(--ok-600)" : p.drift < 0 ? "var(--bad-500)" : "var(--fg-3)" }}>{p.drift > 0 ? "+" : ""}{p.drift}%</Mono>
      </div>
      <div style={{ flex: 1, minWidth: 0, fontSize: 12, color: "var(--fg-3)", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis", paddingLeft: 8 }}>{p.driver}</div>
      <Icon name="chevron-right" size={16} color="var(--fg-4)" />
    </button>
  );
}

function PortfolioScreen({ onOpenProject }) {
  const pf = window.TL.portfolio;
  const [asOf, setAsOf] = useStatePf(pf.asOf);
  const [sort, setSort] = useStatePf("Risk");
  const order = { red: 0, amber: 1, green: 2 };
  const projects = [...pf.projects].sort((a, b) =>
    sort === "Exposure" ? b.exposureWd - a.exposureWd : sort === "Drift" ? a.drift - b.drift : order[a.rag] - order[b.rag] || b.exposureWd - a.exposureWd);
  const maxExp = Math.max(...pf.exposure.map((e) => e.wd));

  return (
    <div style={{ padding: 20, maxWidth: 1180, margin: "0 auto" }}>
      <div style={{ display: "flex", alignItems: "flex-end", gap: 12, marginBottom: 16 }}>
        <div>
          <Eyebrow style={{ marginBottom: 6 }}>Portfolio</Eyebrow>
          <h1 style={{ fontSize: 24, fontWeight: 600, color: "var(--fg-1)", margin: 0, letterSpacing: "-0.01em" }}>Risk across all projects</h1>
        </div>
        <div style={{ flex: 1 }} />
        <div style={{ display: "flex", alignItems: "center", gap: 8, height: 32, padding: "0 4px 0 11px", borderRadius: 7, border: "1px solid var(--border-1)", background: "var(--bg-surface)" }}>
          <Icon name="calendar-clock" size={14} color="var(--fg-4)" />
          <span style={{ fontSize: 11.5, color: "var(--fg-3)" }}>As of</span>
          <select value={asOf} onChange={(e) => setAsOf(e.target.value)} style={{ height: 26, border: "none", background: "transparent", fontFamily: "var(--font-mono)", fontSize: 12, color: "var(--fg-1)", cursor: "pointer" }}>
            {window.TL.snapshots.map((s) => <option key={s}>{s}</option>)}
          </select>
        </div>
      </div>

      {/* summary tiles */}
      <div style={{ display: "flex", gap: 12, marginBottom: 12 }}>
        <MetricTile label="Projects at risk" value={`${pf.summary.atRisk} / ${pf.summary.projects}`} sub="amber or red" subTone="warn" />
        <MetricTile label="Total delay exposure" value={`${pf.summary.exposureWd} wd`} sub={`≈ $${pf.summary.exposureUSD}M liquidated damages`} subTone="bad" accent />
        <MetricTile label="Movers since last snapshot" value={`${pf.summary.moversDown} worse`} sub={`${pf.summary.moversUp} improved`} subTone="muted" />
        <div style={{ flex: 1.4, background: "var(--bg-surface)", border: "1px solid var(--border-1)", borderRadius: 8, padding: "13px 15px", boxShadow: "var(--shadow-1)" }}>
          <Eyebrow style={{ marginBottom: 9 }}>Delay exposure by package</Eyebrow>
          <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            {pf.exposure.map((e) => (
              <div key={e.name} style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <span style={{ width: 70, flex: "0 0 70px", fontSize: 11.5, color: "var(--fg-2)" }}>{e.name}</span>
                <div style={{ flex: 1, height: 10, background: "var(--bg-sunken)", borderRadius: 3, overflow: "hidden" }}>
                  <div style={{ width: `${(e.wd / maxExp) * 100}%`, height: "100%", background: `var(${e.cat})`, borderRadius: 3 }} />
                </div>
                <Mono style={{ width: 40, textAlign: "right", fontSize: 11.5, color: "var(--fg-1)" }}>{e.wd} wd</Mono>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* project table */}
      <Card pad={0}>
        <div style={{ display: "flex", alignItems: "center", gap: 12, padding: "10px 16px", borderBottom: "1px solid var(--border-1)", background: "var(--bg-sunken)" }}>
          <Eyebrow style={{ flex: 1 }}>Projects · {projects.length}</Eyebrow>
          <span style={{ fontSize: 11.5, color: "var(--fg-3)" }}>Sort</span>
          <Segmented options={["Risk", "Exposure", "Drift"]} value={sort} onChange={setSort} />
        </div>
        {/* column header */}
        <div style={{ display: "flex", alignItems: "center", height: 30, padding: "0 16px", background: "var(--bg-canvas)", borderBottom: "1px solid var(--border-2)", fontFamily: "var(--font-mono)", fontSize: 10, letterSpacing: "0.04em", textTransform: "uppercase", color: "var(--fg-4)" }}>
          <span style={{ width: 21, flex: "0 0 21px" }} /><span style={{ width: 250, flex: "0 0 250px" }}>Project</span>
          <span style={{ width: 132, flex: "0 0 132px" }}>P80 finish</span><span style={{ width: 70, flex: "0 0 70px" }}>Slip</span>
          <span style={{ width: 130, flex: "0 0 130px" }}>Confidence band</span><span style={{ width: 72, flex: "0 0 72px" }}>Drift</span>
          <span style={{ flex: 1, paddingLeft: 8 }}>Top driver</span><span style={{ width: 16 }} />
        </div>
        {projects.map((p) => <ProjectRow key={p.id} p={p} onOpen={onOpenProject} />)}
        <div style={{ padding: "11px 16px", display: "flex", alignItems: "center", gap: 8 }}>
          <Icon name="lock" size={13} color="var(--fg-4)" />
          <span style={{ fontSize: 11.5, color: "var(--fg-3)" }}>A read projection over immutable snapshots (as of {asOf}) — not a live recompute. Every number rolls up from a project's own forecast; open one to see its drivers.</span>
        </div>
      </Card>
    </div>
  );
}

Object.assign(window, { PortfolioScreen });

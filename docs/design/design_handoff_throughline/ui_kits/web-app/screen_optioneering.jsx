/* Throughline web kit — Optioneering / Pareto explorer */
const { useState: useStateO } = React;

function ParetoPlot({ scenarios, selected, onSelect }) {
  const W = 440, H = 300, padL = 52, padR = 18, padT = 18, padB = 42;
  const days = scenarios.map((s) => -s.makespan);
  const costs = scenarios.map((s) => s.cost);
  const xMax = Math.max(...days) + 1, xMin = Math.min(...days, 0) - 0.5;
  const yMax = Math.max(...costs) + 40, yMin = Math.min(...costs) - 40;
  const X = (d) => padL + ((d - xMin) / (xMax - xMin)) * (W - padL - padR);
  const Y = (c) => padT + (1 - (c - yMin) / (yMax - yMin)) * (H - padT - padB);
  const pareto = scenarios.filter((s) => s.pareto).sort((a, b) => -a.makespan - -b.makespan);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" style={{ display: "block" }}>
      {/* grid */}
      {[0, 0.25, 0.5, 0.75, 1].map((t) => {
        const yy = padT + t * (H - padT - padB);
        return <line key={t} x1={padL} y1={yy} x2={W - padR} y2={yy} stroke="var(--border-2)" strokeWidth="1" />;
      })}
      {/* zero-cost line */}
      <line x1={padL} y1={Y(0)} x2={W - padR} y2={Y(0)} stroke="var(--border-3)" strokeWidth="1" strokeDasharray="3 3" />
      {/* axes labels */}
      <text x={(padL + W - padR) / 2} y={H - 8} textAnchor="middle" fontFamily="var(--font-mono)" fontSize="10.5" fill="var(--fg-3)">Working days saved →</text>
      <text x={14} y={(padT + H - padB) / 2} textAnchor="middle" fontFamily="var(--font-mono)" fontSize="10.5" fill="var(--fg-3)" transform={`rotate(-90 14 ${(padT + H - padB) / 2})`}>Cost delta (k$) →</text>
      {/* pareto frontier line */}
      <path d={"M " + pareto.map((s) => `${X(-s.makespan)} ${Y(s.cost)}`).join(" L ")} fill="none" stroke="var(--primary-400)" strokeWidth="1.5" strokeDasharray="5 3" opacity="0.7" />
      {/* points */}
      {scenarios.map((s) => {
        const r = 7 + Math.abs(s.peak) * 0.6;
        const on = selected === s.id;
        const fill = s.current ? "var(--n-500)" : s.pareto ? "var(--primary-500)" : "var(--n-300)";
        return (
          <g key={s.id} style={{ cursor: "pointer" }} onClick={() => onSelect(s.id)}>
            <circle cx={X(-s.makespan)} cy={Y(s.cost)} r={r} fill={fill} opacity={on ? 1 : 0.82} stroke={on ? "var(--fg-1)" : "#fff"} strokeWidth={on ? 2 : 1.5} />
            <text x={X(-s.makespan)} y={Y(s.cost) - r - 5} textAnchor="middle" fontFamily="var(--font-mono)" fontSize="10" fontWeight="600" fill="var(--fg-2)">{s.id}</text>
          </g>
        );
      })}
    </svg>
  );
}

function ScenarioCard({ s, selected, onSelect }) {
  const delta = (v, unit, goodNeg) => {
    const good = goodNeg ? v < 0 : v > 0;
    const tone = v === 0 ? "var(--fg-4)" : good ? "var(--ok-600)" : "var(--bad-500)";
    return <Mono style={{ color: tone, fontSize: 12, fontWeight: 500 }}>{v > 0 ? "+" : ""}{v}{unit}</Mono>;
  };
  return (
    <button onClick={() => onSelect(s.id)} style={{ textAlign: "left", width: "100%", display: "block", padding: "11px 13px", borderRadius: 8, cursor: "pointer",
      border: `1px solid ${selected === s.id ? "var(--primary-400)" : "var(--border-1)"}`, background: selected === s.id ? "var(--primary-50)" : "var(--bg-surface)",
      boxShadow: selected === s.id ? "var(--ring-focus)" : "var(--shadow-1)", marginBottom: 8 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 8 }}>
        <Mono style={{ fontSize: 11, color: "var(--fg-3)" }}>{s.id}</Mono>
        <span style={{ fontSize: 13, fontWeight: 500, color: "var(--fg-1)", flex: 1 }}>{s.name}</span>
        {s.current && <Badge tone="neutral" style={{ height: 18, fontSize: 10 }}>Current</Badge>}
        {s.pareto && <Badge tone="primary" style={{ height: 18, fontSize: 10 }}>Pareto</Badge>}
      </div>
      <div style={{ display: "flex", gap: 16 }}>
        <div><div style={{ fontFamily: "var(--font-mono)", fontSize: 9.5, color: "var(--fg-4)", textTransform: "uppercase", letterSpacing: "0.04em", marginBottom: 2 }}>Finish</div>{delta(s.makespan, " wd", true)}</div>
        <div><div style={{ fontFamily: "var(--font-mono)", fontSize: 9.5, color: "var(--fg-4)", textTransform: "uppercase", letterSpacing: "0.04em", marginBottom: 2 }}>Cost</div>{delta(s.cost, "k", true)}</div>
        <div><div style={{ fontFamily: "var(--font-mono)", fontSize: 9.5, color: "var(--fg-4)", textTransform: "uppercase", letterSpacing: "0.04em", marginBottom: 2 }}>Peak crew</div>{delta(s.peak, "", false)}</div>
      </div>
    </button>
  );
}

function OptioneeringScreen() {
  const scenarios = window.TL.scenarios;
  const [sel, setSel] = useStateO("S1");
  return (
    <div style={{ padding: 20, maxWidth: 1060, margin: "0 auto" }}>
      <div style={{ display: "flex", alignItems: "flex-end", gap: 12, marginBottom: 16 }}>
        <div>
          <Eyebrow style={{ marginBottom: 6 }}>Optioneering</Eyebrow>
          <h1 style={{ fontSize: 24, fontWeight: 600, color: "var(--fg-1)", margin: 0, letterSpacing: "-0.01em" }}>What-if scenarios &amp; Pareto frontier</h1>
        </div>
        <div style={{ flex: 1 }} />
        <Button variant="secondary" size="sm" icon="plus">New recipe</Button>
        <Button variant="primary" size="sm" icon="cpu">Solve (CP-SAT)</Button>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "1.1fr 1fr", gap: 12, alignItems: "start" }}>
        <Card pad={16}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 6 }}>
            <Eyebrow>Time · cost · resource trade-off</Eyebrow>
            <span style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-4)" }}>bubble = peak crew Δ</span>
          </div>
          <ParetoPlot scenarios={scenarios} selected={sel} onSelect={setSel} />
          <div style={{ display: "flex", gap: 16, paddingTop: 10, borderTop: "1px solid var(--border-2)", fontSize: 11, color: "var(--fg-3)" }}>
            <span style={{ display: "flex", alignItems: "center", gap: 6 }}><span style={{ width: 10, height: 10, borderRadius: "50%", background: "var(--primary-500)" }} />On frontier</span>
            <span style={{ display: "flex", alignItems: "center", gap: 6 }}><span style={{ width: 10, height: 10, borderRadius: "50%", background: "var(--n-300)" }} />Dominated</span>
            <span style={{ display: "flex", alignItems: "center", gap: 6 }}><span style={{ width: 10, height: 10, borderRadius: "50%", background: "var(--n-500)" }} />Current</span>
          </div>
        </Card>

        <div>
          {scenarios.map((s) => <ScenarioCard key={s.id} s={s} selected={sel} onSelect={setSel} />)}
          <div style={{ display: "flex", alignItems: "center", gap: 10, padding: "12px 13px", marginTop: 4, background: "var(--bg-sunken)", borderRadius: 8, border: "1px solid var(--border-2)" }}>
            <Icon name="shield-check" size={15} color="var(--fg-4)" />
            <span style={{ fontSize: 11.5, color: "var(--fg-3)", flex: 1 }}>Every generated scenario is validated against DCMA-14 before it can be promoted. Promotion creates a forecast — never a baseline edit.</span>
            <Button variant="secondary" size="compact" icon="arrow-right">Promote to forecast</Button>
          </div>
        </div>
      </div>
    </div>
  );
}

Object.assign(window, { OptioneeringScreen });

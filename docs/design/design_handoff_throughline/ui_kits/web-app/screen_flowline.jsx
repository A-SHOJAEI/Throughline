/* Throughline web kit — LBMS Flowline (location-based, full brief) */
const { useState: useStateFl, useMemo: useMemoFl } = React;

const FL_MONTHS = ["Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep"];

function FlowlineChart({ rows, locs, showPlanned, showActual, flags, dataDateT, onPick }) {
  const W = 920, padL = 96, padR = 150, padT = 18, padB = 36;
  const rowH = 46;
  const H = padT + padB + locs.length * rowH;
  const plotH = locs.length * rowH;
  const plotW = W - padL - padR;
  const X = (t) => padL + (t / 100) * plotW;
  const Y = (loc) => padT + plotH - ((loc + 0.5) / locs.length) * plotH;
  const seg = (pts) => pts.map((p, i) => `${i ? "L" : "M"} ${X(p[0])} ${Y(p[1])}`).join(" ");
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" style={{ maxWidth: 1040, display: "block" }}>
      {/* location bands */}
      {locs.map((l, i) => (
        <g key={l}>
          {i % 2 === 0 && <rect x={padL} y={padT + plotH - ((i + 1) / locs.length) * plotH} width={plotW} height={rowH} fill="var(--bg-sunken)" opacity="0.5" />}
          <line x1={padL} y1={padT + plotH - (i / locs.length) * plotH} x2={W - padR} y2={padT + plotH - (i / locs.length) * plotH} stroke="var(--border-2)" strokeWidth="1" />
          <text x={padL - 12} y={Y(i) + 4} textAnchor="end" fontFamily="var(--font-mono)" fontSize="11.5" fill="var(--fg-2)">{l}</text>
        </g>
      ))}
      <line x1={padL} y1={padT} x2={W - padR} y2={padT} stroke="var(--border-2)" strokeWidth="1" />
      {/* month grid */}
      {FL_MONTHS.map((m, i) => (
        <g key={m}>
          <line x1={padL + (i / FL_MONTHS.length) * plotW} y1={padT} x2={padL + (i / FL_MONTHS.length) * plotW} y2={padT + plotH} stroke="var(--border-2)" strokeWidth="1" strokeDasharray="2 3" />
          <text x={padL + (i / FL_MONTHS.length) * plotW + 6} y={H - 12} fontFamily="var(--font-mono)" fontSize="10.5" fill="var(--fg-3)">{m}</text>
        </g>
      ))}
      {/* data date */}
      <line x1={X(dataDateT)} y1={padT} x2={X(dataDateT)} y2={padT + plotH} stroke="var(--primary-400)" strokeWidth="1.5" opacity="0.65" />
      <text x={X(dataDateT)} y={padT - 5} textAnchor="middle" fontFamily="var(--font-mono)" fontSize="9.5" fill="var(--primary-600)">data date</text>

      {/* flowlines */}
      {rows.map((f) => {
        const col = f.crit ? "var(--crit-500)" : `var(${f.cat})`;
        const last = f.planned[f.planned.length - 1];
        return (
          <g key={f.id} style={{ cursor: "pointer" }} onClick={() => onPick && onPick(f)}>
            {showPlanned && (
              <polyline points={f.planned.map((p) => `${X(p[0])},${Y(p[1])}`).join(" ")} fill="none" stroke={col} strokeWidth={f.crit ? 3.5 : 2.5} strokeLinecap="round" strokeLinejoin="round" opacity={f.done ? 0.55 : 0.95} />
            )}
            {showActual && f.actual && (
              <polyline points={f.actual.map((p) => `${X(p[0])},${Y(p[1])}`).join(" ")} fill="none" stroke={col} strokeWidth={f.crit ? 3.5 : 2.5} strokeLinecap="round" strokeLinejoin="round" strokeDasharray="1 6" style={{ filter: "saturate(0.6)" }} />
            )}
            {showPlanned && f.planned.map((p, k) => <circle key={k} cx={X(p[0])} cy={Y(p[1])} r="2.6" fill={col} opacity={f.done ? 0.55 : 1} />)}
            <text x={X(last[0]) + 8} y={Y(last[1]) + 3.5} fontFamily="var(--font-sans)" fontSize="10.5" fontWeight="500" fill="var(--fg-2)" style={{ whiteSpace: "pre" }}>{f.name}</text>
          </g>
        );
      })}

      {/* engine-flagged problems */}
      {flags.map((fl, i) => {
        const tone = fl.kind === "collision" ? "var(--bad-500)" : fl.kind === "break" ? "var(--warn-500)" : "var(--crit-500)";
        return (
          <g key={i}>
            {fl.kind === "collision" ? (
              <g transform={`translate(${X(fl.t)},${Y(fl.loc)})`}>
                <circle r="9" fill="var(--bg-surface)" stroke={tone} strokeWidth="1.5" />
                <path d="M0 -4.5 L0 1.5 M0 4 L0 4.5" stroke={tone} strokeWidth="1.8" strokeLinecap="round" />
              </g>
            ) : fl.kind === "break" ? (
              <rect x={X(fl.t) - 7} y={Y(fl.loc) - 7} width="14" height="14" rx="3" fill="var(--warn-50)" stroke={tone} strokeWidth="1.5" />
            ) : (
              <circle cx={X(fl.t)} cy={Y(fl.loc)} r="5" fill="none" stroke={tone} strokeWidth="2" strokeDasharray="2 2" />
            )}
          </g>
        );
      })}
    </svg>
  );
}

function FlowlineFull() {
  const all = window.TL.flowlinesFull;
  const flags = window.TL.flowFlags;
  const locs = window.TL.locations;
  const trades = useMemoFl(() => [...new Set(all.map((f) => f.trade))], []);
  const [trade, setTrade] = useStateFl("All");
  const [showPlanned, setShowPlanned] = useStateFl(true);
  const [showActual, setShowActual] = useStateFl(true);
  const [picked, setPicked] = useStateFl(null);
  const rows = trade === "All" ? all : all.filter((f) => f.trade === trade);

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%" }}>
      {/* sub-toolbar */}
      <div style={{ display: "flex", alignItems: "center", gap: 10, padding: "10px 20px", borderBottom: "1px solid var(--border-1)", background: "var(--bg-surface)", flexWrap: "wrap" }}>
        <Eyebrow style={{ marginRight: 4 }}>Group</Eyebrow>
        <Segmented options={["By level", "By trade"]} value="By level" onChange={() => {}} />
        <div style={{ width: 1, height: 22, background: "var(--border-1)" }} />
        <select value={trade} onChange={(e) => setTrade(e.target.value)} style={{ height: 30, borderRadius: 6, border: "1px solid var(--border-1)", background: "var(--bg-surface)", padding: "0 9px", fontSize: 12.5, color: "var(--fg-1)", fontFamily: "var(--font-sans)" }}>
          <option>All</option>{trades.map((t) => <option key={t}>{t}</option>)}
        </select>
        <div style={{ flex: 1 }} />
        <label style={{ display: "flex", alignItems: "center", gap: 7, fontSize: 12.5, color: showPlanned ? "var(--fg-1)" : "var(--fg-3)", cursor: "pointer" }} onClick={() => setShowPlanned(!showPlanned)}>
          <span style={{ width: 18, height: 3, background: "var(--fg-2)", borderRadius: 2, opacity: showPlanned ? 1 : 0.3 }} />Planned
        </label>
        <label style={{ display: "flex", alignItems: "center", gap: 7, fontSize: 12.5, color: showActual ? "var(--fg-1)" : "var(--fg-3)", cursor: "pointer" }} onClick={() => setShowActual(!showActual)}>
          <span style={{ width: 18, height: 3, background: "repeating-linear-gradient(90deg,var(--fg-2),var(--fg-2) 1px,transparent 1px,transparent 5px)", opacity: showActual ? 1 : 0.3 }} />Actual
        </label>
      </div>

      <div style={{ flex: 1, overflow: "auto", padding: 20 }}>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 290px", gap: 12, alignItems: "start" }}>
          <Card pad={16}>
            <FlowlineChart rows={rows} locs={locs} showPlanned={showPlanned} showActual={showActual} flags={flags} dataDateT={46} onPick={setPicked} />
            <div style={{ display: "flex", gap: 16, marginTop: 10, paddingTop: 12, borderTop: "1px solid var(--border-2)", fontSize: 11.5, color: "var(--fg-3)", flexWrap: "wrap" }}>
              <span style={{ display: "flex", alignItems: "center", gap: 6 }}><span style={{ width: 18, height: 4, background: "var(--crit-500)", borderRadius: 2 }} />Critical · steeper = faster production</span>
              <span style={{ display: "flex", alignItems: "center", gap: 6 }}><span style={{ width: 16, height: 14, borderRadius: 3, border: "1.5px solid var(--bad-500)", display: "inline-flex", alignItems: "center", justifyContent: "center", fontSize: 9, color: "var(--bad-500)" }}>!</span>Collision</span>
              <span style={{ display: "flex", alignItems: "center", gap: 6 }}><span style={{ width: 14, height: 14, borderRadius: 3, background: "var(--warn-50)", border: "1.5px solid var(--warn-500)" }} />Continuity break</span>
            </div>
          </Card>

          {/* right rail: flags + picked detail */}
          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <Card pad={14}>
              <Eyebrow style={{ marginBottom: 10 }}>Flagged by the engine</Eyebrow>
              {flags.map((fl, i) => {
                const tone = fl.kind === "collision" ? "bad" : fl.kind === "break" ? "warn" : "crit";
                const icon = fl.kind === "collision" ? "users" : fl.kind === "break" ? "unlink" : "trending-down";
                return (
                  <div key={i} style={{ display: "flex", gap: 9, padding: "9px 0", borderBottom: i < flags.length - 1 ? "1px solid var(--border-2)" : "none" }}>
                    <div style={{ width: 26, height: 26, flex: "0 0 auto", borderRadius: 6, background: `var(--${tone === "crit" ? "crit-bg" : tone + "-50"})`, display: "flex", alignItems: "center", justifyContent: "center" }}>
                      <Icon name={icon} size={14} color={`var(--${tone}-600)`} />
                    </div>
                    <div>
                      <div style={{ fontSize: 12.5, fontWeight: 500, color: "var(--fg-1)" }}>{fl.label}</div>
                      <div style={{ fontSize: 11.5, color: "var(--fg-3)", lineHeight: 1.4, marginTop: 1 }}>{fl.detail}</div>
                    </div>
                  </div>
                );
              })}
            </Card>

            {picked ? (
              <Card pad={14}>
                <Eyebrow style={{ marginBottom: 8 }}>Selected line</Eyebrow>
                <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 8 }}>
                  <span style={{ width: 10, height: 10, borderRadius: 2, background: picked.crit ? "var(--crit-500)" : `var(${picked.cat})` }} />
                  <span style={{ fontSize: 14, fontWeight: 600, color: "var(--fg-1)" }}>{picked.name}</span>
                  {picked.crit && <Badge tone="crit" mono style={{ height: 18, fontSize: 10 }}>Critical</Badge>}
                </div>
                <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12.5, padding: "5px 0", borderBottom: "1px solid var(--border-2)" }}><span style={{ color: "var(--fg-3)" }}>Trade</span><span style={{ color: "var(--fg-1)" }}>{picked.trade}</span></div>
                <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12.5, padding: "5px 0", borderBottom: "1px solid var(--border-2)" }}><span style={{ color: "var(--fg-3)" }}>Actual vs plan</span><Mono tone={picked.actual ? "bad" : "muted"}>{picked.actual ? "0.81× rate" : "not started"}</Mono></div>
                <Button variant="secondary" size="compact" icon="chart-gantt" style={{ marginTop: 10, width: "100%" }}>Open in Gantt</Button>
              </Card>
            ) : (
              <div style={{ padding: "12px 14px", background: "var(--bg-sunken)", border: "1px solid var(--border-2)", borderRadius: 8, fontSize: 11.5, color: "var(--fg-3)", lineHeight: 1.5 }}>
                <Icon name="mouse-pointer-click" size={14} color="var(--fg-4)" style={{ marginBottom: 4 }} />
                <div>Click a flowline to see the activity + zone detail and jump to the Gantt.</div>
              </div>
            )}

            <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "10px 12px", background: "var(--bg-sunken)", borderRadius: 8 }}>
              <Icon name="layers" size={14} color="var(--fg-4)" />
              <span style={{ fontSize: 11, color: "var(--fg-3)", lineHeight: 1.4 }}>Zones share the location model the reality-capture aggregation uses — one source of locations.</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

Object.assign(window, { FlowlineFull });

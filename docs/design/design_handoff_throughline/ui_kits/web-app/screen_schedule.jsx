/* Throughline web kit — Schedule view (Gantt + activity grid) */
const { useState: useStateS } = React;

const TL_MONTHS = ["Mar", "Apr", "May", "Jun", "Jul", "Aug"];

function GanttBar({ a }) {
  const trail = a.tf > 0 ? a.tf * 0.8 : 0; // float trail width in %
  const barColor = a.crit ? "var(--crit-500)" : `var(${a.cat})`;
  if (a.milestone) {
    return (
      <div style={{ position: "absolute", left: `${a.start}%`, top: "50%", transform: "translate(-50%,-50%)" }}>
        <div style={{ width: 13, height: 13, background: "var(--crit-500)", transform: "rotate(45deg)", borderRadius: 2 }} />
      </div>
    );
  }
  return (
    <>
      <div style={{ position: "absolute", left: `${a.start}%`, width: `${a.dur}%`, top: "50%", transform: "translateY(-50%)", height: 16, background: barColor, borderRadius: 3, opacity: a.status === "done" ? 0.45 : 1, overflow: "hidden" }}>
        {a.pct > 0 && a.pct < 100 && <div style={{ position: "absolute", left: 0, top: 0, bottom: 0, width: `${a.pct}%`, background: "rgba(0,0,0,0.22)" }} />}
      </div>
      {trail > 0 && (
        <div style={{ position: "absolute", left: `${a.start + a.dur}%`, width: `${trail}%`, top: "50%", transform: "translateY(-50%)", height: 8, background: "repeating-linear-gradient(90deg,var(--n-300),var(--n-300) 2px,transparent 2px,transparent 4px)" }} />
      )}
      {a.tf < 0 && (
        <div style={{ position: "absolute", left: `${a.start + a.dur}%`, width: `${-a.tf * 0.8}%`, top: "50%", transform: "translateY(-50%)", height: 16, border: "1.5px dashed var(--negfloat-500)", borderRadius: 3 }} />
      )}
    </>
  );
}

function ScheduleRow({ a, even }) {
  return (
    <div style={{ display: "flex", height: 38, background: even ? "var(--bg-surface)" : "var(--bg-canvas)", borderBottom: "1px solid var(--border-2)" }}>
      {/* grid columns */}
      <div style={{ width: 56, flex: "0 0 56px", display: "flex", alignItems: "center", paddingLeft: 14, fontFamily: "var(--font-mono)", fontSize: 11.5, color: "var(--fg-3)" }}>{a.id}</div>
      <div style={{ flex: 1, minWidth: 0, display: "flex", alignItems: "center", gap: 8, paddingRight: 10 }}>
        {a.crit && <StatusDot tone="crit" size={6} />}
        {a.milestone && <Icon name="diamond" size={12} color="var(--crit-500)" />}
        <span style={{ fontSize: 12.5, color: "var(--fg-1)", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{a.name}</span>
      </div>
      <div style={{ width: 110, flex: "0 0 110px", display: "flex", alignItems: "center" }}><TradeChip label={a.trade} cat={a.cat} style={{ height: 19, fontSize: 10.5 }} /></div>
      <div style={{ width: 52, flex: "0 0 52px", display: "flex", alignItems: "center", justifyContent: "flex-end", fontFamily: "var(--font-mono)", fontSize: 11.5, color: "var(--fg-2)" }}>{a.dur_d} d</div>
      <div style={{ width: 56, flex: "0 0 56px", display: "flex", alignItems: "center", justifyContent: "flex-end", paddingRight: 14, fontFamily: "var(--font-mono)", fontSize: 11.5, fontVariantNumeric: "tabular-nums slashed-zero", color: a.tf < 0 ? "var(--negfloat-500)" : a.tf === 0 ? "var(--crit-600)" : "var(--fg-3)", fontWeight: a.tf <= 0 ? 500 : 400 }}>{a.tf > 0 ? "+" : ""}{a.tf} wd</div>
      {/* gantt panel */}
      <div style={{ flex: "0 0 480px", position: "relative", borderLeft: "1px solid var(--border-1)", background: "repeating-linear-gradient(90deg,transparent,transparent calc(16.666% - 1px),var(--border-2) calc(16.666% - 1px),var(--border-2) 16.666%)" }}>
        <div style={{ position: "absolute", left: "46%", top: 0, bottom: 0, width: 1.5, background: "var(--primary-400)", opacity: 0.5 }} />
        <GanttBar a={a} />
      </div>
    </div>
  );
}

/* ---- Network (logic / PERT) view ---------------------------------------- */
function NetworkView() {
  const acts = window.TL.activities;
  const L = window.TL.networkLayout;
  const rels = window.TL.relationships;
  const NW = 148, NH = 62, GX = 48, GY = 26, PAD = 24;
  const cols = Math.max(...Object.values(L).map((p) => p.col));
  const rows = Math.max(...Object.values(L).map((p) => p.row));
  const W = PAD * 2 + (cols + 1) * NW + cols * GX;
  const H = PAD * 2 + (rows + 1) * NH + rows * GY;
  const pos = (id) => { const p = L[id]; return { x: PAD + p.col * (NW + GX), y: PAD + p.row * (NH + GY) }; };
  const edge = (r) => {
    const a = pos(r.from), b = pos(r.to);
    const x1 = a.x + NW, y1 = a.y + NH / 2, x2 = b.x - 7, y2 = b.y + NH / 2;
    const dx = Math.max(30, (x2 - x1) / 2);
    return { d: `M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}`, mx: (x1 + x2) / 2, my: (y1 + y2) / 2, type: r.type, lag: r.lag, crit: r.crit };
  };
  return (
    <div style={{ flex: 1, overflow: "auto", backgroundColor: "var(--bg-canvas)", backgroundImage: "radial-gradient(circle, var(--border-2) 1px, transparent 1px)", backgroundSize: "22px 22px" }}>
      <div style={{ position: "relative", width: W, height: H, margin: 10 }}>
        <svg width={W} height={H} style={{ position: "absolute", inset: 0 }}>
          <defs>
            <marker id="ah" markerWidth="7" markerHeight="7" refX="6" refY="3.5" orient="auto"><path d="M0 0 L7 3.5 L0 7 z" fill="var(--n-400)" /></marker>
            <marker id="ahc" markerWidth="7" markerHeight="7" refX="6" refY="3.5" orient="auto"><path d="M0 0 L7 3.5 L0 7 z" fill="var(--crit-500)" /></marker>
          </defs>
          {rels.map((r, i) => { const e = edge(r); return (
            <g key={i}>
              <path d={e.d} fill="none" stroke={e.crit ? "var(--crit-500)" : "var(--border-3)"} strokeWidth={e.crit ? 2 : 1.25} markerEnd={`url(#${e.crit ? "ahc" : "ah"})`} />
              {e.type !== "FS" && <g><rect x={e.mx - 15} y={e.my - 8} width="30" height="16" rx="3" fill="var(--bg-surface)" stroke="var(--border-1)" /><text x={e.mx} y={e.my + 3.5} textAnchor="middle" fontFamily="var(--font-mono)" fontSize="9" fill="var(--fg-2)">{e.type}{e.lag ? `+${e.lag}` : ""}</text></g>}
            </g>); })}
        </svg>
        {acts.filter((a) => L[a.id]).map((a) => { const p = pos(a.id); return (
          <div key={a.id} style={{ position: "absolute", left: p.x, top: p.y, width: NW, height: NH, boxSizing: "border-box", background: "var(--bg-surface)", border: `1px solid ${a.crit ? "var(--crit-500)" : "var(--border-1)"}`, borderLeft: `3px solid ${a.crit ? "var(--crit-500)" : `var(${a.cat})`}`, borderRadius: 7, boxShadow: "var(--shadow-1)", padding: "7px 9px", display: "flex", flexDirection: "column", justifyContent: "space-between" }}>
            <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
              {a.milestone ? <Icon name="diamond" size={11} color="var(--crit-500)" /> : <span style={{ width: 7, height: 7, borderRadius: 2, background: `var(${a.cat})` }} />}
              <Mono style={{ fontSize: 10.5, color: "var(--fg-3)" }}>{a.id}</Mono>
              <span style={{ flex: 1 }} />
              {a.crit && <Mono style={{ fontSize: 9.5, color: "var(--crit-600)", fontWeight: 600 }}>CP</Mono>}
            </div>
            <div style={{ fontSize: 11.5, color: "var(--fg-1)", lineHeight: 1.2, overflow: "hidden", display: "-webkit-box", WebkitLineClamp: 1, WebkitBoxOrient: "vertical" }}>{a.name}</div>
            <div style={{ display: "flex", justifyContent: "space-between" }}>
              <Mono style={{ fontSize: 10, color: "var(--fg-4)" }}>{a.dur_d} d</Mono>
              <Mono style={{ fontSize: 10, color: a.tf < 0 ? "var(--negfloat-500)" : a.tf === 0 ? "var(--crit-600)" : "var(--fg-4)" }}>{a.tf > 0 ? "+" : ""}{a.tf} wd</Mono>
            </div>
          </div>); })}
      </div>
    </div>
  );
}

/* ---- Flowline / LBMS view ----------------------------------------------- */
function FlowlineView() {
  const locs = window.TL.locations;
  const F = window.TL.flowlines;
  const W = 860, H = 360, padL = 78, padR = 120, padT = 16, padB = 34;
  const nLoc = locs.length;
  const plotW = W - padL - padR, plotH = H - padT - padB;
  const X = (t) => padL + (t / 100) * plotW;
  const Y = (loc) => padT + plotH - ((loc + 0.5) / nLoc) * plotH;
  return (
    <div style={{ flex: 1, overflow: "auto", background: "var(--bg-canvas)", padding: 16 }}>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" style={{ maxWidth: 1000, display: "block" }}>
        {/* location bands */}
        {locs.map((l, i) => (
          <g key={l}>
            <line x1={padL} y1={padT + plotH - (i / nLoc) * plotH} x2={W - padR} y2={padT + plotH - (i / nLoc) * plotH} stroke="var(--border-2)" strokeWidth="1" />
            <text x={padL - 12} y={Y(i) + 4} textAnchor="end" fontFamily="var(--font-mono)" fontSize="11" fill="var(--fg-3)">{l}</text>
          </g>
        ))}
        <line x1={padL} y1={padT} x2={W - padR} y2={padT} stroke="var(--border-2)" strokeWidth="1" />
        {/* month gridlines + labels */}
        {TL_MONTHS.map((m, i) => (
          <g key={m}>
            <line x1={padL + (i / TL_MONTHS.length) * plotW} y1={padT} x2={padL + (i / TL_MONTHS.length) * plotW} y2={padT + plotH} stroke="var(--border-2)" strokeWidth="1" strokeDasharray="2 3" />
            <text x={padL + (i / TL_MONTHS.length) * plotW + 6} y={H - 12} fontFamily="var(--font-mono)" fontSize="10.5" fill="var(--fg-3)">{m}</text>
          </g>
        ))}
        {/* data date */}
        <line x1={X(46)} y1={padT} x2={X(46)} y2={padT + plotH} stroke="var(--primary-400)" strokeWidth="1.5" opacity="0.6" />
        <text x={X(46)} y={padT - 4} textAnchor="middle" fontFamily="var(--font-mono)" fontSize="9.5" fill="var(--primary-600)">data date</text>
        {/* flowlines */}
        {F.map((f) => {
          const col = f.crit ? "var(--crit-500)" : `var(${f.cat})`;
          const pts = f.pts.map((p) => `${X(p[0])},${Y(p[1])}`).join(" ");
          const last = f.pts[f.pts.length - 1];
          return (
            <g key={f.id} opacity={f.done ? 0.5 : 1}>
              <polyline points={pts} fill="none" stroke={col} strokeWidth={f.crit ? 4 : 3} strokeLinecap="round" strokeLinejoin="round" strokeDasharray={f.done ? "2 5" : "0"} />
              {f.pts.map((p, k) => <circle key={k} cx={X(p[0])} cy={Y(p[1])} r={f.crit ? 3.5 : 2.8} fill={col} />)}
              <text x={X(last[0]) + 8} y={Y(last[1]) + 3.5} fontFamily="var(--font-sans)" fontSize="10.5" fontWeight="500" fill="var(--fg-2)">{f.name}</text>
            </g>
          );
        })}
      </svg>
      <div style={{ display: "flex", gap: 18, marginTop: 12, fontSize: 11.5, color: "var(--fg-3)", flexWrap: "wrap" }}>
        <span style={{ display: "flex", alignItems: "center", gap: 6 }}><span style={{ width: 18, height: 4, background: "var(--crit-500)", borderRadius: 2 }} />Critical path · steeper slope = faster production</span>
        <span style={{ display: "flex", alignItems: "center", gap: 6 }}><span style={{ width: 18, height: 3, background: "repeating-linear-gradient(90deg,var(--cat-1),var(--cat-1) 2px,transparent 2px,transparent 6px)" }} />Complete</span>
        <span>Lines crossing in a location = a crew-space conflict to resolve</span>
      </div>
    </div>
  );
}

function ScheduleScreen() {
  const [view, setView] = useStateS("Gantt");
  const acts = window.TL.activities;
  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%" }}>
      {/* toolbar */}
      <div style={{ display: "flex", alignItems: "center", gap: 10, padding: "12px 20px", borderBottom: "1px solid var(--border-1)", background: "var(--bg-surface)" }}>
        <Segmented options={["Gantt", "Network", "Flowline"]} value={view} onChange={setView} />
        <Button variant="secondary" size="compact" icon="list-filter">Filter</Button>
        <Button variant="ghost" size="compact" icon="git-compare">Compare baseline</Button>
        <div style={{ flex: 1 }} />
        <Badge tone="crit" mono style={{ height: 24 }}><StatusDot tone="crit" size={6} style={{ marginRight: 2 }} />Critical path · 24 activities</Badge>
        <Button variant="ghost" size="compact" icon="zoom-in" />
      </div>

      {view === "Network" ? <NetworkView /> : view === "Flowline" ? <FlowlineFull /> : (
        <div style={{ flex: 1, overflow: "auto" }}>
          {/* header */}
          <div style={{ display: "flex", height: 34, position: "sticky", top: 0, zIndex: 2, background: "var(--bg-sunken)", borderBottom: "1px solid var(--border-1)", fontFamily: "var(--font-mono)", fontSize: 10.5, letterSpacing: "0.04em", textTransform: "uppercase", color: "var(--fg-3)" }}>
            <div style={{ width: 56, flex: "0 0 56px", display: "flex", alignItems: "center", paddingLeft: 14 }}>ID</div>
            <div style={{ flex: 1, display: "flex", alignItems: "center" }}>Activity</div>
            <div style={{ width: 110, flex: "0 0 110px", display: "flex", alignItems: "center" }}>Trade</div>
            <div style={{ width: 52, flex: "0 0 52px", display: "flex", alignItems: "center", justifyContent: "flex-end" }}>Dur</div>
            <div style={{ width: 56, flex: "0 0 56px", display: "flex", alignItems: "center", justifyContent: "flex-end", paddingRight: 14 }}>Float</div>
            <div style={{ flex: "0 0 480px", display: "flex", alignItems: "center", borderLeft: "1px solid var(--border-1)" }}>
              {TL_MONTHS.map((m) => <div key={m} style={{ width: "16.666%", paddingLeft: 8 }}>{m}</div>)}
            </div>
          </div>
          {acts.map((a, i) => <ScheduleRow key={a.id} a={a} even={i % 2 === 0} />)}
          <div style={{ padding: "14px 20px", fontSize: 11.5, color: "var(--fg-4)", display: "flex", gap: 18, alignItems: "center" }}>
            <span style={{ display: "flex", alignItems: "center", gap: 6 }}><span style={{ width: 18, height: 8, background: "var(--crit-500)", borderRadius: 2 }} />Critical path</span>
            <span style={{ display: "flex", alignItems: "center", gap: 6 }}><span style={{ width: 18, height: 6, background: "repeating-linear-gradient(90deg,var(--n-300),var(--n-300) 2px,transparent 2px,transparent 4px)" }} />Total float</span>
            <span style={{ display: "flex", alignItems: "center", gap: 6 }}><span style={{ width: 1.5, height: 12, background: "var(--primary-400)" }} />Data date</span>
            <span>Showing 11 of {window.TL.project.activitiesTotal.toLocaleString()} activities</span>
          </div>
        </div>
      )}
    </div>
  );
}

Object.assign(window, { ScheduleScreen });

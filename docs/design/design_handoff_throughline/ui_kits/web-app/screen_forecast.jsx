/* Throughline web kit — Forecast & Risk dashboard (the flagship "why did the date move" screen) */
const { useMemo: useMemoF } = React;

function FinishDistribution() {
  // skewed finish-date density across offset days from baseline (0) out to +26 wd
  const pts = useMemoF(() => {
    const arr = [];
    for (let d = -3; d <= 26; d += 0.5) {
      const sig = d < 6 ? 4 : 7.5;
      const y = Math.exp(-0.5 * Math.pow((d - 6) / sig, 2));
      arr.push([d, y]);
    }
    return arr;
  }, []);
  const W = 680, H = 210, padL = 14, padR = 14, padB = 30, padT = 12;
  const x = (d) => padL + ((d + 3) / 29) * (W - padL - padR);
  const maxY = Math.max(...pts.map((p) => p[1]));
  const y = (v) => padT + (1 - v / maxY) * (H - padT - padB);
  const area = `M ${x(-3)} ${y(0)} ` + pts.map((p) => `L ${x(p[0])} ${y(p[1])}`).join(" ") + ` L ${x(26)} ${y(0)} Z`;
  const line = `M ` + pts.map((p) => `${x(p[0])} ${y(p[1])}`).join(" L ");
  const marks = [
    { d: 0, label: "Baseline", date: "Aug 03", tone: "var(--n-500)", dash: true },
    { d: 1, label: "P10", date: "Aug 04", tone: "var(--prob-p10)" },
    { d: 6, label: "P50", date: "Aug 09", tone: "var(--prob-p50)" },
    { d: 11, label: "P80", date: "Aug 14", tone: "var(--prob-p80)", strong: true },
    { d: 17, label: "P90", date: "Aug 20", tone: "var(--prob-p90)" },
  ];
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" style={{ display: "block" }}>
      <defs>
        <linearGradient id="fanfill" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%" stopColor="#c5d8f3" stopOpacity="0.5" />
          <stop offset="45%" stopColor="#5a8fe0" stopOpacity="0.32" />
          <stop offset="100%" stopColor="#163d80" stopOpacity="0.22" />
        </linearGradient>
      </defs>
      {/* P10–P90 band */}
      <rect x={x(1)} y={padT} width={x(17) - x(1)} height={H - padT - padB} fill="var(--prob-band)" />
      <path d={area} fill="url(#fanfill)" />
      <path d={line} fill="none" stroke="var(--primary-500)" strokeWidth="2" strokeLinejoin="round" />
      {/* baseline axis */}
      <line x1={padL} y1={y(0)} x2={W - padR} y2={y(0)} stroke="var(--border-2)" strokeWidth="1" />
      {marks.map((m) => (
        <g key={m.label}>
          <line x1={x(m.d)} y1={padT} x2={x(m.d)} y2={y(0)} stroke={m.tone} strokeWidth={m.strong ? 2 : 1.25} strokeDasharray={m.dash ? "4 3" : "0"} opacity={m.dash ? 0.8 : 1} />
          <circle cx={x(m.d)} cy={padT} r={m.strong ? 3.5 : 2.5} fill={m.tone} />
          <text x={x(m.d)} y={H - 13} textAnchor="middle" fontFamily="var(--font-mono)" fontSize="10.5" fontWeight={m.strong ? 600 : 500} fill={m.strong ? "var(--primary-700)" : "var(--fg-3)"}>{m.label}</text>
          <text x={x(m.d)} y={H - 2} textAnchor="middle" fontFamily="var(--font-mono)" fontSize="9.5" fill="var(--fg-4)">{m.date}</text>
        </g>
      ))}
    </svg>
  );
}

function DriverRow({ d, max }) {
  const w = (d.contrib / max) * 100;
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 12, padding: "9px 0", borderBottom: "1px solid var(--border-2)" }}>
      <Mono style={{ width: 48, fontSize: 12, color: "var(--fg-3)" }}>{d.id}</Mono>
      <div style={{ width: 230, minWidth: 0 }}>
        <div style={{ fontSize: 12.5, color: "var(--fg-1)", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{d.name}</div>
        <div style={{ marginTop: 3 }}><TradeChip label={d.trade} cat={d.cat} style={{ height: 18, fontSize: 10 }} /></div>
      </div>
      <CriticalityChip ci={d.ci} />
      <div style={{ flex: 1, height: 18, background: "var(--bg-sunken)", borderRadius: 3, position: "relative", minWidth: 80 }}>
        <div style={{ position: "absolute", left: 0, top: 0, height: 18, width: `${w}%`, background: heatColor(d.ci), borderRadius: 3 }} />
      </div>
      <Mono style={{ width: 56, textAlign: "right", fontSize: 12.5, color: "var(--fg-1)", fontWeight: 500 }}>+{d.contrib.toFixed(1)} wd</Mono>
    </div>
  );
}

function ForecastScreen() {
  const f = window.TL.project.forecast;
  const drivers = window.TL.drivers;
  const maxC = Math.max(...drivers.map((d) => d.contrib));
  return (
    <div style={{ padding: 20, maxWidth: 1120, margin: "0 auto" }}>
      {/* header */}
      <div style={{ display: "flex", alignItems: "flex-end", gap: 12, marginBottom: 16 }}>
        <div>
          <Eyebrow style={{ marginBottom: 6 }}>Forecast &amp; risk</Eyebrow>
          <h1 style={{ fontSize: 24, fontWeight: 600, color: "var(--fg-1)", margin: 0, letterSpacing: "-0.01em" }}>Probabilistic finish &amp; driver attribution</h1>
        </div>
        <div style={{ flex: 1 }} />
        <Badge tone="neutral" mono icon="git-commit-horizontal" style={{ height: 26 }}>{f.iterations.toLocaleString()} iters · {f.distribution}</Badge>
        <Badge tone="primary" mono icon="scan-line" style={{ height: 26 }}>{f.updatedFrom}</Badge>
      </div>

      {/* metric tiles */}
      <div style={{ display: "flex", gap: 12, marginBottom: 12 }}>
        <MetricTile label="P50 finish" value="09 Aug 2026" sub="+6 wd vs. baseline" subTone="warn" />
        <MetricTile label="P80 commit" value="14 Aug 2026" sub={`+${f.slipWd} wd vs. baseline`} subTone="bad" accent />
        <MetricTile label="P90 finish" value="20 Aug 2026" sub="+17 wd vs. baseline" subTone="bad" />
        <MetricTile label="SPI(t) · earned schedule" value={f.spiT.toFixed(2)} sub={`ES ${f.esWd} wd · behind`} subTone="warn" />
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "1.35fr 1fr", gap: 12 }}>
        {/* distribution */}
        <Card pad={16}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 4 }}>
            <Eyebrow>Finish-date distribution</Eyebrow>
            <Segmented options={["Density", "S-curve"]} value="Density" onChange={() => {}} />
          </div>
          <FinishDistribution />
          <div style={{ display: "flex", gap: 16, marginTop: 8, paddingTop: 12, borderTop: "1px solid var(--border-2)" }}>
            <div style={{ fontSize: 12, color: "var(--fg-2)", lineHeight: 1.45 }}>
              The committed date is the <b style={{ color: "var(--primary-700)" }}>P80 · 14 Aug</b> — an 80% confidence finish, {f.slipWd} working days beyond the baseline. The right tail is driven by correlated structural and MEP durations.
            </div>
          </div>
        </Card>

        {/* driver attribution */}
        <Card pad={16}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 10 }}>
            <Eyebrow>Driver attribution · P80 shift</Eyebrow>
            <span style={{ fontFamily: "var(--font-mono)", fontSize: 10.5, color: "var(--fg-4)" }}>contribution → wd</span>
          </div>
          {drivers.map((d) => <DriverRow key={d.id} d={d} max={maxC} />)}
          <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 12 }}>
            <Icon name="info" size={14} color="var(--fg-4)" />
            <span style={{ fontSize: 11.5, color: "var(--fg-3)" }}>Criticality index from {f.iterations.toLocaleString()} Monte Carlo iterations.</span>
          </div>
        </Card>
      </div>

      {/* throughline strip */}
      <Card pad={16} style={{ marginTop: 12, borderLeft: "none", background: "var(--bg-surface)" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
          <div style={{ flex: "0 0 auto", display: "flex", alignItems: "center", gap: 9 }}>
            <Icon name="git-commit-horizontal" size={18} color="var(--crit-500)" />
            <Eyebrow style={{ color: "var(--crit-600)" }}>The throughline</Eyebrow>
          </div>
          <div style={{ fontSize: 13, color: "var(--fg-2)", lineHeight: 1.5 }}>
            The controlling path runs <b style={{ color: "var(--fg-1)" }}>frame L3–L5 → penthouse equipment set → commissioning → substantial completion</b>. It now carries <Mono tone="negfloat">−4 wd</Mono> of float. <a href="#" style={{ color: "var(--fg-link)" }}>Draft variance narrative →</a>
          </div>
        </div>
      </Card>
    </div>
  );
}

Object.assign(window, { ForecastScreen });

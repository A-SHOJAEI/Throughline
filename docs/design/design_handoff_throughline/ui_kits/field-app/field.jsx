/* Throughline field app — superintendent review queue (mobile) */
const { useState: useStateFA, useEffect: useEffectFA, useRef: useRefFA } = React;

function FIcon({ name, size = 20, color, strokeWidth = 1.9, style }) {
  const ref = useRefFA(null);
  useEffectFA(() => {
    const h = ref.current; if (!h || !window.lucide) return;
    h.innerHTML = ""; const i = document.createElement("i"); i.setAttribute("data-lucide", name); h.appendChild(i);
    window.lucide.createIcons({ attrs: { "stroke-width": strokeWidth, width: "100%", height: "100%" } });
  });
  return <span ref={ref} style={{ width: size, height: size, color, display: "inline-flex", flex: "0 0 auto", ...style }} />;
}

/* neutral capture frame — represents a site photo without fabricating imagery */
function CaptureFrame({ zone, time, conf, h = 200, big }) {
  const tone = conf >= 0.75 ? "ok" : "warn";
  return (
    <div style={{ position: "relative", height: h, borderRadius: big ? 0 : 12, overflow: "hidden",
      background: "repeating-linear-gradient(135deg,rgba(255,255,255,0.03) 0 14px,transparent 14px 28px), linear-gradient(135deg,#3a434d 0%,#2a323b 60%,#222932 100%)" }}>
      <div style={{ position: "absolute", inset: 0, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 8, color: "rgba(255,255,255,0.5)" }}>
        <FIcon name="scan-line" size={30} color="rgba(255,255,255,0.45)" />
        <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, letterSpacing: "0.04em" }}>Reality capture</span>
      </div>
      <div style={{ position: "absolute", left: 12, top: 12, display: "flex", gap: 6 }}>
        <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "#fff", background: "rgba(0,0,0,0.45)", padding: "3px 8px", borderRadius: 6, backdropFilter: "blur(4px)" }}>{zone}</span>
      </div>
      <div style={{ position: "absolute", right: 12, top: 12 }}>
        <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, fontWeight: 600, color: "#fff", background: tone === "ok" ? "rgba(31,138,91,0.9)" : "rgba(199,125,20,0.92)", padding: "3px 8px", borderRadius: 6 }}>conf {conf.toFixed(2)}</span>
      </div>
      <div style={{ position: "absolute", left: 12, bottom: 12, fontFamily: "var(--font-mono)", fontSize: 11, color: "rgba(255,255,255,0.85)" }}>{time}</div>
    </div>
  );
}

function OfflineBar() {
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "7px 16px", background: "var(--warn-50)", borderBottom: "1px solid var(--warn-100)" }}>
      <FIcon name="cloud-off" size={15} color="var(--warn-600)" />
      <span style={{ fontSize: 12.5, color: "var(--warn-700)", flex: 1 }}>Offline · {window.TLF.pendingSync} reviews queued to sync</span>
      <FIcon name="refresh-cw" size={14} color="var(--warn-600)" />
    </div>
  );
}

function QueueItem({ d, onOpen }) {
  return (
    <button onClick={() => onOpen(d)} style={{ display: "block", width: "100%", textAlign: "left", padding: 0, marginBottom: 12, border: "1px solid var(--border-1)", borderRadius: 14, overflow: "hidden", background: "var(--bg-surface)", boxShadow: "var(--shadow-1)", cursor: "pointer" }}>
      <CaptureFrame zone={d.zone} time={d.capture} conf={d.conf} h={120} />
      <div style={{ padding: "11px 13px 13px" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 7, marginBottom: 5 }}>
          <span style={{ width: 9, height: 9, borderRadius: 2, background: `var(${d.cat})`, flex: "0 0 auto" }} />
          <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--fg-3)" }}>{d.activity}</span>
          <span style={{ flex: 1 }} />
          <span style={{ fontFamily: "var(--font-mono)", fontSize: 12, fontWeight: 600, color: "var(--fg-1)" }}>{d.pct}%</span>
        </div>
        <div style={{ fontSize: 15, fontWeight: 500, color: "var(--fg-1)", marginBottom: 3 }}>{d.name}</div>
        <div style={{ fontSize: 12.5, color: "var(--fg-3)", display: "flex", alignItems: "center", gap: 6 }}>
          AI suggests {d.detected}/{d.elements} elements installed
        </div>
      </div>
    </button>
  );
}

function QueueScreen({ onOpen }) {
  const f = window.TLF;
  return (
    <div>
      <OfflineBar />
      <div style={{ padding: "14px 16px 0" }}>
        <div style={{ fontFamily: "var(--font-mono)", fontSize: 11, letterSpacing: "0.08em", textTransform: "uppercase", color: "var(--fg-3)", marginBottom: 4 }}>{f.project}</div>
        <h1 style={{ fontSize: 26, fontWeight: 600, color: "var(--fg-1)", margin: "0 0 14px", letterSpacing: "-0.02em" }}>Field review</h1>

        <div style={{ display: "flex", gap: 10, marginBottom: 18 }}>
          <div style={{ flex: 1, background: "var(--crit-bg)", borderRadius: 12, padding: "11px 13px" }}>
            <div style={{ fontFamily: "var(--font-mono)", fontSize: 24, fontWeight: 600, color: "var(--crit-600)", lineHeight: 1 }}>{f.queue.length}</div>
            <div style={{ fontSize: 12, color: "var(--crit-600)", marginTop: 4 }}>need review</div>
          </div>
          <div style={{ flex: 1, background: "var(--bg-sunken)", borderRadius: 12, padding: "11px 13px" }}>
            <div style={{ fontFamily: "var(--font-mono)", fontSize: 24, fontWeight: 600, color: "var(--fg-1)", lineHeight: 1 }}>{f.lookahead.length}</div>
            <div style={{ fontSize: 12, color: "var(--fg-3)", marginTop: 4 }}>critical today</div>
          </div>
        </div>

        <div style={{ fontFamily: "var(--font-mono)", fontSize: 11, letterSpacing: "0.08em", textTransform: "uppercase", color: "var(--fg-3)", marginBottom: 10 }}>Low-confidence detections</div>
      </div>
      <div style={{ padding: "0 16px 20px" }}>
        {f.queue.map((d) => <QueueItem key={d.id} d={d} onOpen={onOpen} />)}
      </div>
    </div>
  );
}

function ActionButton({ icon, label, sub, tone, onClick }) {
  const tones = {
    ok: { bg: "var(--ok-500)", fg: "#fff" },
    warn: { bg: "var(--warn-500)", fg: "#fff" },
    bad: { bg: "var(--bg-surface)", fg: "var(--bad-600)", border: "var(--bad-200,#f0c5c1)" },
  }[tone];
  return (
    <button onClick={onClick} style={{ flex: 1, minHeight: 64, borderRadius: 14, border: tones.border ? `1.5px solid var(--bad-100)` : "none", background: tones.bg, color: tones.fg, cursor: "pointer", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 4, padding: "8px 4px" }}>
      <FIcon name={icon} size={22} color={tones.fg} strokeWidth={2.1} />
      <span style={{ fontSize: 12.5, fontWeight: 600 }}>{label}</span>
    </button>
  );
}

function DetailScreen({ d, onBack, onResolve }) {
  const [pct, setPct] = useStateFA(d.pct);
  return (
    <div style={{ paddingBottom: 24 }}>
      <CaptureFrame zone={d.zone} time={d.capture} conf={d.conf} h={230} big />
      <div style={{ padding: "16px 16px 0" }}>
        <button onClick={onBack} style={{ display: "inline-flex", alignItems: "center", gap: 5, border: "none", background: "transparent", color: "var(--fg-link)", fontSize: 13.5, cursor: "pointer", padding: 0, marginBottom: 12 }}>
          <FIcon name="chevron-left" size={17} color="var(--fg-link)" /> Queue
        </button>
        <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 6 }}>
          <span style={{ width: 10, height: 10, borderRadius: 2, background: `var(${d.cat})` }} />
          <span style={{ fontFamily: "var(--font-mono)", fontSize: 12, color: "var(--fg-3)" }}>{d.activity} · {d.zone}</span>
        </div>
        <h2 style={{ fontSize: 20, fontWeight: 600, color: "var(--fg-1)", margin: "0 0 14px", letterSpacing: "-0.01em" }}>{d.name}</h2>

        {/* AI suggestion card */}
        <div style={{ background: "var(--bg-sunken)", border: "1px solid var(--border-2)", borderRadius: 14, padding: 14, marginBottom: 16 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 10 }}>
            <FIcon name="sparkles" size={15} color="var(--primary-600)" />
            <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, letterSpacing: "0.06em", textTransform: "uppercase", color: "var(--primary-700)", fontWeight: 500 }}>AI detection</span>
            <span style={{ flex: 1 }} />
            <span style={{ fontFamily: "var(--font-mono)", fontSize: 12, fontWeight: 600, color: "var(--warn-700)", background: "var(--warn-50)", padding: "2px 8px", borderRadius: 6 }}>conf {d.conf.toFixed(2)}</span>
          </div>
          <div style={{ display: "flex", alignItems: "baseline", gap: 8, marginBottom: 8 }}>
            <span style={{ fontFamily: "var(--font-mono)", fontSize: 34, fontWeight: 600, color: "var(--fg-1)", lineHeight: 1 }}>{pct}%</span>
            <span style={{ fontSize: 13, color: "var(--fg-3)" }}>installed · {d.detected}/{d.elements} elements</span>
          </div>
          <input type="range" min="0" max="100" value={pct} onChange={(e) => setPct(+e.target.value)} style={{ width: "100%", accentColor: "var(--primary-500)", height: 28 }} />
          <div style={{ fontSize: 12.5, color: "var(--fg-2)", lineHeight: 1.45, marginTop: 4 }}>{d.note}</div>
        </div>

        {/* tri-state actions */}
        <div style={{ fontFamily: "var(--font-mono)", fontSize: 11, letterSpacing: "0.08em", textTransform: "uppercase", color: "var(--fg-3)", marginBottom: 9 }}>Confirm physical state</div>
        <div style={{ display: "flex", gap: 9, marginBottom: 12 }}>
          <ActionButton icon="check" label="Verify" tone="ok" onClick={() => onResolve("verified")} />
          <ActionButton icon="triangle-alert" label="Flag rework" tone="warn" onClick={() => onResolve("flagged")} />
          <ActionButton icon="x" label="Not installed" tone="bad" onClick={() => onResolve("rejected")} />
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "10px 12px", background: "var(--bg-sunken)", borderRadius: 10 }}>
          <FIcon name="lock" size={14} color="var(--fg-4)" />
          <span style={{ fontSize: 11.5, color: "var(--fg-3)", lineHeight: 1.4 }}>Your decision updates the forecast (Bayesian re-forecast) — it never edits the baseline.</span>
        </div>
      </div>
    </div>
  );
}

function DoneScreen({ outcome, onNext, remaining }) {
  const map = {
    verified: { icon: "check-circle-2", tone: "var(--ok-500)", label: "Verified installed" },
    flagged: { icon: "triangle-alert", tone: "var(--warn-500)", label: "Flagged for rework" },
    rejected: { icon: "x-circle", tone: "var(--bad-500)", label: "Marked not installed" },
  }[outcome];
  return (
    <div style={{ height: "100%", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", padding: 24, textAlign: "center" }}>
      <FIcon name={map.icon} size={56} color={map.tone} strokeWidth={1.6} />
      <h2 style={{ fontSize: 21, fontWeight: 600, color: "var(--fg-1)", margin: "16px 0 6px" }}>{map.label}</h2>
      <p style={{ fontSize: 13.5, color: "var(--fg-3)", margin: "0 0 4px", lineHeight: 1.5, maxWidth: 260 }}>Saved offline. The reforecast will run and the P80 will update once you reconnect.</p>
      <div style={{ fontFamily: "var(--font-mono)", fontSize: 12, color: "var(--fg-4)", marginTop: 8, marginBottom: 26 }}>{remaining} review{remaining === 1 ? "" : "s"} remaining</div>
      <button onClick={onNext} style={{ minHeight: 50, padding: "0 28px", borderRadius: 12, border: "none", background: "var(--primary-500)", color: "#fff", fontSize: 15, fontWeight: 600, cursor: "pointer", display: "inline-flex", alignItems: "center", gap: 8 }}>
        {remaining > 0 ? "Next review" : "Back to queue"} <FIcon name="arrow-right" size={17} color="#fff" />
      </button>
    </div>
  );
}

function FieldApp() {
  const [screen, setScreen] = useStateFA("queue");
  const [current, setCurrent] = useStateFA(null);
  const [resolved, setResolved] = useStateFA([]);
  const [outcome, setOutcome] = useStateFA(null);
  const all = window.TLF.queue;
  const remaining = all.filter((d) => !resolved.includes(d.id) && d.id !== current?.id).length;

  return (
    <div style={{ height: "100%", background: "var(--bg-canvas)", fontFamily: "var(--font-sans)", color: "var(--fg-2)", paddingTop: 54, boxSizing: "border-box", overflow: "hidden", display: "flex", flexDirection: "column" }}>
      <div style={{ flex: 1, overflow: "auto" }}>
        {screen === "queue" && <QueueScreen onOpen={(d) => { setCurrent(d); setScreen("detail"); }} />}
        {screen === "detail" && current && <DetailScreen d={current} onBack={() => setScreen("queue")} onResolve={(o) => { setOutcome(o); setResolved([...resolved, current.id]); setScreen("done"); }} />}
        {screen === "done" && <DoneScreen outcome={outcome} remaining={remaining} onNext={() => {
          const next = all.find((d) => !resolved.includes(d.id) && d.id !== current?.id);
          if (next) { setCurrent(next); setScreen("detail"); } else { setScreen("queue"); }
        }} />}
      </div>
    </div>
  );
}

Object.assign(window, { FieldApp });

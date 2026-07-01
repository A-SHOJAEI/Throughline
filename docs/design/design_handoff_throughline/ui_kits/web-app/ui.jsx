/* Throughline web kit — shared primitives. Exports to window for cross-file use. */
const { useState, useEffect, useRef } = React;

/* ---- Icon (Lucide via CDN) ---------------------------------------------- */
function Icon({ name, size = 16, strokeWidth = 1.75, color, style }) {
  const ref = useRef(null);
  useEffect(() => {
    const host = ref.current;
    if (!host || !window.lucide) return;
    host.innerHTML = "";
    const i = document.createElement("i");
    i.setAttribute("data-lucide", name);
    host.appendChild(i);
    window.lucide.createIcons({ attrs: { "stroke-width": strokeWidth, width: "100%", height: "100%" } });
  });
  return <span ref={ref} className="tl-ic" style={{ width: size, height: size, color, display: "inline-flex", flex: "0 0 auto", ...style }} />;
}

/* ---- Eyebrow (mono uppercase micro label) -------------------------------- */
function Eyebrow({ children, style }) {
  return <div style={{ fontFamily: "var(--font-mono)", fontSize: 11, fontWeight: 500, letterSpacing: "0.08em", textTransform: "uppercase", color: "var(--fg-3)", ...style }}>{children}</div>;
}

/* ---- Button -------------------------------------------------------------- */
function Button({ variant = "secondary", size = "sm", icon, iconRight, children, onClick, disabled, style }) {
  const h = size === "compact" ? 28 : size === "lg" ? 38 : 32;
  const variants = {
    primary: { background: "var(--primary-500)", color: "#fff", border: "1px solid transparent" },
    secondary: { background: "var(--bg-surface)", color: "var(--fg-1)", border: "1px solid var(--border-1)", boxShadow: "var(--shadow-1)" },
    ghost: { background: "transparent", color: "var(--fg-2)", border: "1px solid transparent" },
    danger: { background: "var(--bad-500)", color: "#fff", border: "1px solid transparent" },
    subtle: { background: "var(--bg-sunken)", color: "var(--fg-1)", border: "1px solid transparent" },
  };
  return (
    <button onClick={onClick} disabled={disabled} className="tl-btn" style={{
      height: h, padding: children ? "0 13px" : 0, width: children ? "auto" : h, justifyContent: "center",
      fontFamily: "var(--font-sans)", fontSize: size === "lg" ? 14 : 13, fontWeight: 500, borderRadius: 6,
      display: "inline-flex", alignItems: "center", gap: 7, cursor: disabled ? "default" : "pointer",
      opacity: disabled ? 0.5 : 1, lineHeight: 1, whiteSpace: "nowrap", ...variants[variant], ...style }}>
      {icon && <Icon name={icon} size={size === "lg" ? 17 : 15} />}
      {children}
      {iconRight && <Icon name={iconRight} size={15} />}
    </button>
  );
}

/* ---- StatusDot ----------------------------------------------------------- */
function StatusDot({ tone = "ok", size = 8, style }) {
  const c = { ok: "var(--ok-500)", warn: "var(--warn-500)", bad: "var(--bad-500)", crit: "var(--crit-500)", idle: "var(--n-400)", primary: "var(--primary-500)" }[tone];
  return <span style={{ width: size, height: size, borderRadius: "50%", background: c, flex: "0 0 auto", display: "inline-block", ...style }} />;
}

/* ---- Badge --------------------------------------------------------------- */
function Badge({ tone = "neutral", mono, icon, children, style }) {
  const tones = {
    ok: { background: "var(--ok-50)", color: "var(--ok-700)" },
    warn: { background: "var(--warn-50)", color: "var(--warn-700)" },
    bad: { background: "var(--bad-50)", color: "var(--bad-700)" },
    crit: { background: "var(--crit-bg)", color: "var(--crit-600)" },
    negfloat: { background: "var(--negfloat-bg)", color: "var(--negfloat-500)" },
    primary: { background: "var(--primary-50)", color: "var(--primary-700)" },
    neutral: { background: "var(--n-100)", color: "var(--fg-2)" },
  };
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: 6, height: 22, padding: "0 9px", borderRadius: 999,
      fontSize: 11, fontWeight: 500, fontFamily: mono ? "var(--font-mono)" : "var(--font-sans)",
      fontVariantNumeric: mono ? "tabular-nums slashed-zero" : "normal", ...tones[tone], ...style }}>
      {icon && <Icon name={icon} size={12} strokeWidth={2.25} />}
      {children}
    </span>
  );
}

/* ---- Card ---------------------------------------------------------------- */
function Card({ children, pad = 16, style, flat }) {
  return <div style={{ background: "var(--bg-surface)", border: "1px solid var(--border-1)", borderRadius: 8, padding: pad, boxShadow: flat ? "none" : "var(--shadow-1)", ...style }}>{children}</div>;
}

/* ---- MetricTile ---------------------------------------------------------- */
function MetricTile({ label, value, sub, subTone = "muted", accent, style }) {
  const subC = { muted: "var(--fg-3)", ok: "var(--ok-600)", warn: "var(--warn-600)", bad: "var(--bad-500)", primary: "var(--primary-600)" }[subTone];
  return (
    <div style={{ flex: 1, background: "var(--bg-surface)", border: `1px solid ${accent ? "var(--primary-200)" : "var(--border-1)"}`, borderRadius: 8, padding: "13px 15px", boxShadow: "var(--shadow-1)", ...style }}>
      <Eyebrow style={{ marginBottom: 8, color: accent ? "var(--primary-600)" : "var(--fg-3)" }}>{label}</Eyebrow>
      <div style={{ fontFamily: "var(--font-mono)", fontVariantNumeric: "tabular-nums slashed-zero", fontSize: 21, fontWeight: 500, color: "var(--fg-1)", lineHeight: 1, whiteSpace: "nowrap", letterSpacing: "-0.02em" }}>{value}</div>
      {sub && <div style={{ fontFamily: "var(--font-mono)", fontVariantNumeric: "tabular-nums slashed-zero", fontSize: 12, color: subC, marginTop: 6 }}>{sub}</div>}
    </div>
  );
}

/* ---- TradeChip ----------------------------------------------------------- */
function TradeChip({ label, cat, style }) {
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: 6, height: 22, padding: "0 9px", borderRadius: 999, background: "var(--bg-sunken)", border: "1px solid var(--border-1)", fontSize: 11, color: "var(--fg-1)", ...style }}>
      <span style={{ width: 8, height: 8, borderRadius: 2, background: `var(${cat})` }} />{label}
    </span>
  );
}

/* ---- CriticalityChip (heat) --------------------------------------------- */
function heatColor(ci) {
  const stops = ["#eef2f6", "#cfe0d9", "#e8dcb0", "#e6b15e", "#d9722f", "#b3271f"];
  return stops[Math.min(stops.length - 1, Math.round(ci * (stops.length - 1)))];
}
function CriticalityChip({ ci, style }) {
  const bg = heatColor(ci);
  const dark = ci >= 0.55;
  return <span style={{ fontFamily: "var(--font-mono)", fontVariantNumeric: "tabular-nums", display: "inline-flex", alignItems: "center", height: 22, padding: "0 8px", borderRadius: 6, background: bg, color: dark ? "#fff" : "var(--n-700)", fontSize: 11, fontWeight: 500, ...style }}>CI {ci.toFixed(2)}</span>;
}

/* ---- Mono (data value) --------------------------------------------------- */
function Mono({ children, tone, style }) {
  const c = tone ? { bad: "var(--bad-500)", ok: "var(--ok-600)", crit: "var(--crit-600)", muted: "var(--fg-3)", negfloat: "var(--negfloat-500)" }[tone] : "inherit";
  return <span style={{ fontFamily: "var(--font-mono)", fontVariantNumeric: "tabular-nums slashed-zero", color: c, ...style }}>{children}</span>;
}

/* ---- SegmentedControl ---------------------------------------------------- */
function Segmented({ options, value, onChange, style }) {
  return (
    <div style={{ display: "inline-flex", background: "var(--bg-sunken)", border: "1px solid var(--border-1)", borderRadius: 7, padding: 2, gap: 2, ...style }}>
      {options.map((o) => {
        const v = o.value || o; const lbl = o.label || o;
        const on = v === value;
        return <button key={v} onClick={() => onChange(v)} style={{ height: 26, padding: "0 11px", borderRadius: 5, border: "none", cursor: "pointer",
          background: on ? "var(--bg-surface)" : "transparent", color: on ? "var(--fg-1)" : "var(--fg-3)", fontWeight: on ? 500 : 400,
          fontSize: 12.5, fontFamily: "var(--font-sans)", boxShadow: on ? "var(--shadow-1)" : "none" }}>{lbl}</button>;
      })}
    </div>
  );
}

Object.assign(window, { Icon, Eyebrow, Button, StatusDot, Badge, Card, MetricTile, TradeChip, CriticalityChip, heatColor, Mono, Segmented });

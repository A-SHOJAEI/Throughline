/**
 * Throughline shared primitives — ported from the design kit's `ui.jsx` (the kit IS the component
 * library). Token-driven inline styles; numbers always mono + tabular. Borders over float.
 */
import type { CSSProperties, ReactNode } from "react";
import { icons as lucideIcons } from "lucide-react";

const tabular: CSSProperties = { fontFamily: "var(--font-mono)", fontVariantNumeric: "tabular-nums slashed-zero" };

// Criticality index (0..1) → cool→warm heat color (matches the kit's heatColor()).
const HEAT = ["#eef2f6", "#cfe0d9", "#e8dcb0", "#e6b15e", "#d9722f", "#b3271f"];
export function heatColor(ci: number): string {
  const i = Math.min(HEAT.length - 1, Math.max(0, Math.round(ci * (HEAT.length - 1))));
  return HEAT[i];
}

export function Icon({ name, size = 16, strokeWidth = 1.75, color, style }: {
  name: string; size?: number; strokeWidth?: number; color?: string; style?: CSSProperties;
}) {
  const key = name.split("-").map((p) => p[0].toUpperCase() + p.slice(1)).join("");
  const L = (lucideIcons as Record<string, React.ComponentType<{ size?: number; strokeWidth?: number; color?: string; style?: CSSProperties }>>)[key];
  if (!L) return null;
  return <L size={size} strokeWidth={strokeWidth} color={color ?? "currentColor"} style={style} aria-hidden />;
}

export function Eyebrow({ children, style }: { children: ReactNode; style?: CSSProperties }) {
  return (
    <div style={{ fontFamily: "var(--font-mono)", fontSize: 11, fontWeight: 500, letterSpacing: "0.08em",
      textTransform: "uppercase", color: "var(--fg-3)", ...style }}>{children}</div>
  );
}

export function Mono({ children, tone, style }: {
  children: ReactNode; tone?: "bad" | "ok" | "crit" | "muted" | "negfloat"; style?: CSSProperties;
}) {
  const colors: Record<string, string> = {
    bad: "var(--bad-600)", ok: "var(--ok-600)", crit: "var(--crit-600)",
    muted: "var(--fg-3)", negfloat: "var(--negfloat-500)",
  };
  return <span style={{ ...tabular, color: tone ? colors[tone] : "inherit", ...style }}>{children}</span>;
}

const BTN_H: Record<string, number> = { compact: 28, sm: 32, lg: 38 };
export function Button({ variant = "secondary", size = "sm", icon, children, onClick, disabled, style }: {
  variant?: "primary" | "secondary" | "ghost" | "danger" | "subtle"; size?: "compact" | "sm" | "lg";
  icon?: string; children?: ReactNode; onClick?: () => void; disabled?: boolean; style?: CSSProperties;
}) {
  const variants: Record<string, CSSProperties> = {
    primary: { background: "var(--primary-500)", color: "#fff", border: "1px solid var(--primary-500)" },
    secondary: { background: "var(--bg-surface)", color: "var(--fg-1)", border: "1px solid var(--border-1)", boxShadow: "var(--shadow-1)" },
    ghost: { background: "transparent", color: "var(--fg-2)", border: "1px solid transparent" },
    danger: { background: "var(--bad-500)", color: "#fff", border: "1px solid var(--bad-500)" },
    subtle: { background: "var(--bg-sunken)", color: "var(--fg-1)", border: "1px solid var(--border-1)" },
  };
  return (
    <button type="button" onClick={onClick} disabled={disabled}
      style={{ height: BTN_H[size], display: "inline-flex", alignItems: "center", gap: 6, padding: children ? "0 13px" : 0,
        width: children ? undefined : BTN_H[size], borderRadius: 6, fontFamily: "var(--font-sans)", fontSize: 13,
        fontWeight: 500, cursor: disabled ? "default" : "pointer", opacity: disabled ? 0.55 : 1, ...variants[variant], ...style }}>
      {icon ? <Icon name={icon} size={16} /> : null}
      {children}
    </button>
  );
}

const TONE: Record<string, [string, string]> = {
  ok: ["--ok-50", "--ok-700"], warn: ["--warn-50", "--warn-700"], bad: ["--bad-50", "--bad-700"],
  crit: ["--crit-bg", "--crit-600"], negfloat: ["--negfloat-bg", "--negfloat-500"],
  primary: ["--primary-50", "--primary-700"], neutral: ["--n-100", "--fg-2"],
};
export function Badge({ tone = "neutral", mono, icon, children, style }: {
  tone?: keyof typeof TONE; mono?: boolean; icon?: string; children: ReactNode; style?: CSSProperties;
}) {
  const [bg, fg] = TONE[tone];
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: 5, height: 22, padding: "0 9px",
      borderRadius: 999, fontSize: 11, fontWeight: 500, background: `var(${bg})`, color: `var(${fg})`,
      ...(mono ? tabular : {}), ...style }}>
      {icon ? <Icon name={icon} size={13} /> : null}{children}
    </span>
  );
}

export function StatusDot({ tone = "idle", size = 8, style }: {
  tone?: "ok" | "warn" | "bad" | "crit" | "idle" | "primary"; size?: number; style?: CSSProperties;
}) {
  const color = tone === "idle" ? "var(--n-300)" : `var(--${tone}-500)`;
  return <span style={{ display: "inline-block", width: size, height: size, borderRadius: 999, background: color, ...style }} />;
}

export function Card({ children, pad = 16, flat, style }: {
  children: ReactNode; pad?: number; flat?: boolean; style?: CSSProperties;
}) {
  return (
    <div style={{ background: "var(--bg-surface)", border: "1px solid var(--border-1)", borderRadius: 8,
      boxShadow: flat ? "none" : "var(--shadow-1)", padding: pad, ...style }}>{children}</div>
  );
}

export function MetricTile({ label, value, sub, subTone = "muted", accent, style }: {
  label: string; value: ReactNode; sub?: ReactNode; subTone?: "muted" | "ok" | "warn" | "bad" | "primary";
  accent?: boolean; style?: CSSProperties;
}) {
  const subColors: Record<string, string> = {
    muted: "var(--fg-3)", ok: "var(--ok-600)", warn: "var(--warn-600)", bad: "var(--bad-600)", primary: "var(--primary-600)",
  };
  return (
    <div style={{ flex: 1, background: "var(--bg-surface)", border: `1px solid var(${accent ? "--primary-200" : "--border-1"})`,
      borderRadius: 8, padding: "13px 15px", ...style }}>
      <Eyebrow style={{ marginBottom: 8, color: accent ? "var(--primary-600)" : "var(--fg-3)" }}>{label}</Eyebrow>
      <div style={{ ...tabular, fontSize: 21, fontWeight: 500, color: "var(--fg-1)", whiteSpace: "nowrap" }}>{value}</div>
      {sub != null ? <div style={{ ...tabular, fontSize: 12, marginTop: 4, color: subColors[subTone] }}>{sub}</div> : null}
    </div>
  );
}

export function TradeChip({ label, cat = "--cat-1", style }: { label: string; cat?: string; style?: CSSProperties }) {
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: 6, height: 22, padding: "0 9px", borderRadius: 999,
      border: "1px solid var(--border-1)", background: "var(--bg-sunken)", fontSize: 11, color: "var(--fg-2)", ...style }}>
      <span style={{ width: 8, height: 8, borderRadius: 2, background: `var(${cat})` }} />{label}
    </span>
  );
}

export function CriticalityChip({ ci, style }: { ci: number; style?: CSSProperties }) {
  return (
    <span style={{ ...tabular, height: 22, padding: "0 8px", borderRadius: 6, display: "inline-flex", alignItems: "center",
      background: heatColor(ci), color: ci >= 0.55 ? "#fff" : "var(--n-700)", fontSize: 11, ...style }}>
      CI {ci.toFixed(2)}
    </span>
  );
}

export function Segmented<T extends string>({ options, value, onChange, style }: {
  options: { value: T; label: string }[]; value: T; onChange: (v: T) => void; style?: CSSProperties;
}) {
  return (
    <div role="tablist" style={{ display: "inline-flex", gap: 2, padding: 2, background: "var(--bg-sunken)",
      border: "1px solid var(--border-1)", borderRadius: 7, ...style }}>
      {options.map((o) => {
        const on = o.value === value;
        return (
          <button key={o.value} role="tab" aria-selected={on} onClick={() => onChange(o.value)}
            style={{ height: 26, padding: "0 11px", borderRadius: 5, border: "none", cursor: "pointer", fontSize: 13,
              fontWeight: on ? 500 : 400, background: on ? "var(--bg-surface)" : "transparent",
              color: on ? "var(--fg-1)" : "var(--fg-3)", boxShadow: on ? "var(--shadow-1)" : "none" }}>
            {o.label}
          </button>
        );
      })}
    </div>
  );
}

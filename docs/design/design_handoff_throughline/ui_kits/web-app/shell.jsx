/* Throughline web kit — application shell (sidebar + top bar) */
const { useState: useStateShell } = React;

const TL_NAV = [
  { key: "schedule", label: "Schedule", icon: "chart-gantt" },
  { key: "health", label: "Schedule health", icon: "shield-check" },
  { key: "forecast", label: "Forecast & risk", icon: "activity" },
  { key: "optioneering", label: "Optioneering", icon: "git-branch" },
  { key: "baseline", label: "Baseline compare", icon: "git-compare" },
  { key: "narrative", label: "Narrative", icon: "file-text" },
];

function Logo({ dark }) {
  const line = dark ? "#5a8fe0" : "#2A6FDB";
  const node = dark ? "#121821" : "#fff";
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 9 }}>
      <svg width="26" height="26" viewBox="0 0 48 48" fill="none" style={{ flex: "0 0 auto" }}>
        <line x1="7" y1="24" x2="40" y2="24" stroke={line} strokeWidth="2.5" strokeLinecap="round" />
        <circle cx="7" cy="24" r="3.5" fill={node} stroke={line} strokeWidth="2.5" />
        <circle cx="22.5" cy="24" r="4.5" fill={line} />
        <rect x="36.5" y="20.5" width="7" height="7" rx="1" transform="rotate(45 40 24)" fill={line} />
      </svg>
      <span style={{ fontFamily: "var(--font-sans)", fontSize: 16.5, fontWeight: 600, letterSpacing: "-0.015em", color: dark ? "#eef2f6" : "var(--fg-1)" }}>Throughline</span>
    </div>
  );
}

function NavItem({ item, active, onClick }) {
  return (
    <button onClick={onClick} style={{
      display: "flex", alignItems: "center", gap: 10, width: "100%", height: 34, padding: "0 10px", borderRadius: 6,
      border: "none", cursor: "pointer", textAlign: "left", fontFamily: "var(--font-sans)", fontSize: 13.5,
      fontWeight: active ? 500 : 400, color: active ? "var(--primary-700)" : "var(--fg-2)",
      background: active ? "var(--primary-50)" : "transparent" }}
      onMouseEnter={(e) => { if (!active) e.currentTarget.style.background = "var(--bg-hover)"; }}
      onMouseLeave={(e) => { if (!active) e.currentTarget.style.background = "transparent"; }}>
      <Icon name={item.icon} size={17} color={active ? "var(--primary-600)" : "var(--fg-3)"} />
      {item.label}
    </button>
  );
}

function AppShell({ active, onNav, children, persona, onPersona, theme, onToggleTheme }) {
  const p = window.TL.project;
  return (
    <div style={{ display: "flex", height: "100%", background: "var(--bg-canvas)", color: "var(--fg-2)", fontFamily: "var(--font-sans)" }}>
      {/* Sidebar */}
      <aside style={{ width: 222, flex: "0 0 222px", borderRight: "1px solid var(--border-1)", background: "var(--bg-surface)", display: "flex", flexDirection: "column", padding: "16px 12px" }}>
        <div style={{ padding: "2px 6px 16px" }}><Logo /></div>

        {/* Project switcher */}
        <button style={{ display: "flex", alignItems: "center", gap: 9, padding: "8px 10px", borderRadius: 7, border: "1px solid var(--border-1)", background: "var(--bg-sunken)", cursor: "pointer", marginBottom: 16, textAlign: "left" }}>
          <div style={{ width: 26, height: 26, borderRadius: 6, background: "var(--primary-500)", display: "flex", alignItems: "center", justifyContent: "center", color: "#fff", fontFamily: "var(--font-mono)", fontSize: 11, fontWeight: 600, flex: "0 0 auto" }}>RM</div>
          <div style={{ minWidth: 0, flex: 1 }}>
            <div style={{ fontSize: 12.5, fontWeight: 500, color: "var(--fg-1)", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>Tower B</div>
            <div style={{ fontFamily: "var(--font-mono)", fontSize: 10.5, color: "var(--fg-3)" }}>{p.code}</div>
          </div>
          <Icon name="chevrons-up-down" size={14} color="var(--fg-4)" />
        </button>

        <nav style={{ display: "flex", flexDirection: "column", gap: 2 }}>
          {TL_NAV.map((it) => <NavItem key={it.key} item={it} active={active === it.key} onClick={() => onNav(it.key)} />)}
        </nav>

        <div style={{ marginTop: 18, padding: "0 10px" }}>
          <Eyebrow style={{ marginBottom: 8 }}>Workspace</Eyebrow>
          {[["box", "Reality captures", null], ["folder", "Documents & RFIs", null], ["layout-grid", "Portfolio", "portfolio"]].map(([ic, l, key]) => (
            <button key={l} onClick={() => key && onNav(key)} style={{ display: "flex", alignItems: "center", gap: 10, width: "100%", height: 30, padding: "0 0", border: "none", background: "transparent", cursor: "pointer", color: key && active === key ? "var(--primary-700)" : "var(--fg-3)", fontSize: 12.5, fontWeight: key && active === key ? 500 : 400, fontFamily: "var(--font-sans)" }}>
              <Icon name={ic} size={15} color={key && active === key ? "var(--primary-600)" : "var(--fg-4)"} />{l}
            </button>
          ))}
        </div>

        <div style={{ marginTop: "auto", paddingTop: 12, borderTop: "1px solid var(--border-2)" }}>
          <Eyebrow style={{ marginBottom: 7, padding: "0 6px" }}>Viewing as</Eyebrow>
          <select value={persona} onChange={(e) => onPersona(e.target.value)} style={{ width: "100%", height: 32, borderRadius: 6, border: "1px solid var(--border-1)", background: "var(--bg-surface)", padding: "0 9px", fontSize: 12.5, color: "var(--fg-1)", fontFamily: "var(--font-sans)" }}>
            <option>Controls engineer</option>
            <option>Scheduler</option>
            <option>Project manager</option>
            <option>Executive / Owner</option>
          </select>
        </div>
      </aside>

      {/* Main column */}
      <div style={{ flex: 1, display: "flex", flexDirection: "column", minWidth: 0 }}>
        <TopBar theme={theme} onToggleTheme={onToggleTheme} />
        <main style={{ flex: 1, overflow: "auto", position: "relative" }}>{children}</main>
      </div>
    </div>
  );
}

function TopBar({ theme, onToggleTheme }) {
  const p = window.TL.project;
  return (
    <header style={{ height: 56, flex: "0 0 56px", borderBottom: "1px solid var(--border-1)", background: "var(--bg-surface)", display: "flex", alignItems: "center", gap: 14, padding: "0 20px", overflow: "hidden" }}>
      <div style={{ minWidth: 0, flexShrink: 1 }}>
        <div style={{ fontSize: 14.5, fontWeight: 600, color: "var(--fg-1)", lineHeight: 1.2, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{p.name}</div>
        <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 2, flexWrap: "nowrap" }}>
          <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--fg-3)", whiteSpace: "nowrap" }}>Data date {p.dataDate}</span>
          <span style={{ color: "var(--border-3)" }}>·</span>
          <Badge tone="primary" mono icon="lock" style={{ height: 19, fontSize: 10.5 }}>{p.baseline.label}</Badge>
        </div>
      </div>
      <div style={{ flex: 1 }} />
      <div style={{ display: "flex", alignItems: "center", gap: 8, height: 32, padding: "0 11px", borderRadius: 7, border: "1px solid var(--border-1)", background: "var(--bg-sunken)", color: "var(--fg-3)", fontSize: 12.5, width: 220, flexShrink: 1, minWidth: 44, whiteSpace: "nowrap", overflow: "hidden" }}>
        <Icon name="search" size={15} color="var(--fg-4)" /> Search activities, codes…
      </div>
      <Button variant="secondary" icon="upload">Import</Button>
      <Button variant="primary" icon="play">Run forecast</Button>
      <button onClick={onToggleTheme} title="Toggle theme" style={{ width: 32, height: 32, flex: "0 0 auto", borderRadius: 7, border: "1px solid var(--border-1)", background: "var(--bg-sunken)", cursor: "pointer", display: "inline-flex", alignItems: "center", justifyContent: "center", color: "var(--fg-2)" }}>
        <Icon name={theme === "dark" ? "sun" : "moon"} size={16} />
      </button>
      <button style={{ width: 32, height: 32, flex: "0 0 auto", borderRadius: "50%", border: "1px solid var(--border-1)", background: "var(--bg-sunken)", cursor: "pointer", fontFamily: "var(--font-mono)", fontSize: 11, fontWeight: 600, color: "var(--fg-2)" }}>DC</button>
    </header>
  );
}

Object.assign(window, { AppShell, Logo, TL_NAV });

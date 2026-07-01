/* Throughline web kit — Evidence-cited narrative review (M3) */
const { useState: useStateN } = React;

function CiteChip({ id, active, onClick }) {
  return (
    <button onClick={onClick} style={{ fontFamily: "var(--font-mono)", fontSize: 10.5, fontWeight: 500, verticalAlign: "super", lineHeight: 0,
      padding: "2px 5px", margin: "0 1px", borderRadius: 4, cursor: "pointer", border: "1px solid",
      borderColor: active ? "var(--primary-500)" : "var(--primary-200)", background: active ? "var(--primary-500)" : "var(--primary-50)", color: active ? "#fff" : "var(--primary-700)" }}>{id}</button>
  );
}

function Prose({ text, active, onCite }) {
  const parts = text.split(/(\[c-[\w-]+\])/g);
  return (
    <p style={{ fontFamily: "var(--font-serif)", fontSize: 16, lineHeight: 1.7, color: "var(--fg-1)", margin: "0 0 14px" }}>
      {parts.map((p, i) => {
        const m = p.match(/^\[(c-[\w-]+)\]$/);
        if (m) return <CiteChip key={i} id={m[1]} active={active === m[1]} onClick={() => onCite(m[1])} />;
        return <span key={i}>{p}</span>;
      })}
    </p>
  );
}

function AuditStep({ s, last }) {
  const icons = { planner: "pen-line", retrieval: "search", draft: "sparkles", validator: "shield-check", human_approval: "user-check" };
  return (
    <div style={{ display: "flex", gap: 10 }}>
      <div style={{ display: "flex", flexDirection: "column", alignItems: "center", flex: "0 0 auto" }}>
        <div style={{ width: 24, height: 24, borderRadius: "50%", display: "flex", alignItems: "center", justifyContent: "center", background: s.pending ? "var(--warn-50)" : "var(--ok-50)", border: `1px solid ${s.pending ? "var(--warn-100)" : "var(--ok-100)"}` }}>
          <Icon name={icons[s.node] || "circle"} size={12} color={s.pending ? "var(--warn-600)" : "var(--ok-600)"} />
        </div>
        {!last && <div style={{ width: 1.5, flex: 1, minHeight: 16, background: "var(--border-2)" }} />}
      </div>
      <div style={{ paddingBottom: last ? 0 : 12 }}>
        <div style={{ fontFamily: "var(--font-mono)", fontSize: 11, fontWeight: 500, color: "var(--fg-1)", textTransform: "capitalize" }}>{s.node.replace("_", " ")}</div>
        <div style={{ fontSize: 11.5, color: "var(--fg-3)", lineHeight: 1.4, marginTop: 1 }}>{s.detail}</div>
      </div>
    </div>
  );
}

function NarrativeScreen() {
  const n = window.TL.narrative;
  const [active, setActive] = useStateN(null);
  const [status, setStatus] = useStateN(n.status);

  return (
    <div style={{ padding: 20, maxWidth: 1060, margin: "0 auto" }}>
      <div style={{ display: "flex", alignItems: "flex-end", gap: 12, marginBottom: 16 }}>
        <div>
          <Eyebrow style={{ marginBottom: 6 }}>Variance narrative · for approval</Eyebrow>
          <h1 style={{ fontSize: 24, fontWeight: 600, color: "var(--fg-1)", margin: 0, letterSpacing: "-0.01em" }}>Monthly schedule variance</h1>
        </div>
        <div style={{ flex: 1 }} />
        <Badge tone={status === "finalized" ? "ok" : "warn"} icon={status === "finalized" ? "check" : "clock"} style={{ height: 26 }}>
          {status === "finalized" ? "Finalized" : "Awaiting approval"}
        </Badge>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "1.55fr 1fr", gap: 12, alignItems: "start" }}>
        {/* narrative document */}
        <Card pad={0}>
          <div style={{ padding: "14px 22px", borderBottom: "1px solid var(--border-2)", background: "var(--bg-sunken)" }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 4 }}>
              <Icon name="scale" size={14} color="var(--primary-600)" />
              <span style={{ fontFamily: "var(--font-mono)", fontSize: 11.5, color: "var(--primary-700)", fontWeight: 500 }}>{n.method}</span>
            </div>
            <span style={{ fontSize: 11.5, color: "var(--fg-3)" }}>{n.period}</span>
          </div>
          <div style={{ padding: "20px 22px" }}>
            {n.sections.map((s) => (
              <div key={s.name} style={{ marginBottom: 18 }}>
                <Eyebrow style={{ marginBottom: 7 }}>{s.name}</Eyebrow>
                <Prose text={s.prose} active={active} onCite={setActive} />
              </div>
            ))}
          </div>
        </Card>

        {/* validation + evidence + audit */}
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <Card pad={14}>
            <Eyebrow style={{ marginBottom: 10 }}>Faithfulness gate</Eyebrow>
            <div style={{ display: "flex", alignItems: "center", gap: 10, padding: "8px 10px", background: "var(--ok-50)", borderRadius: 6, marginBottom: 8 }}>
              <Icon name="shield-check" size={16} color="var(--ok-600)" />
              <div>
                <div style={{ fontSize: 12.5, fontWeight: 500, color: "var(--ok-700)" }}>Hallucination rate {n.hallucinationRate.toFixed(1)}</div>
                <div style={{ fontSize: 11, color: "var(--fg-3)" }}>All {n.claims.length} claims reconcile to engine facts · 0 schedule writes</div>
              </div>
            </div>
            {n.claims.map((c) => (
              <div key={c.fact} style={{ display: "flex", alignItems: "center", gap: 8, padding: "5px 0", borderBottom: "1px solid var(--border-2)" }}>
                <Icon name="check" size={12} color="var(--ok-500)" />
                <Mono style={{ fontSize: 11, color: "var(--fg-2)", flex: 1 }}>{c.fact}</Mono>
                <Mono style={{ fontSize: 11.5, color: "var(--fg-1)", fontWeight: 500 }}>{c.value}</Mono>
                <CiteChip id={c.cite.startsWith("c-engine") ? "engine" : c.cite} active={active === c.cite} onClick={() => setActive(c.cite)} />
              </div>
            ))}
          </Card>

          <Card pad={14}>
            <Eyebrow style={{ marginBottom: 10 }}>Evidence</Eyebrow>
            {n.evidence.map((e) => (
              <div key={e.id} style={{ display: "flex", gap: 9, padding: "7px 8px", margin: "0 -8px", borderRadius: 6, background: active === e.id ? "var(--primary-50)" : "transparent" }}>
                <Icon name={e.kind === "RFI" ? "file-text" : e.kind === "Reality capture" ? "scan-line" : "function-square"} size={14} color="var(--fg-4)" style={{ marginTop: 2 }} />
                <div style={{ minWidth: 0 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                    <Mono style={{ fontSize: 10.5, color: "var(--primary-700)" }}>{e.id}</Mono>
                    <span style={{ fontSize: 10, color: "var(--fg-4)", textTransform: "uppercase", letterSpacing: "0.04em" }}>{e.kind}</span>
                  </div>
                  <div style={{ fontSize: 11.5, color: "var(--fg-2)", lineHeight: 1.35 }}>{e.label}</div>
                </div>
              </div>
            ))}
          </Card>

          <Card pad={14}>
            <Eyebrow style={{ marginBottom: 12 }}>Agent audit trail</Eyebrow>
            {n.audit.map((s, i) => <AuditStep key={s.node} s={status === "finalized" && s.node === "human_approval" ? { ...s, pending: false, detail: "Approved by DC · " + window.TL.project.dataDate } : s} last={i === n.audit.length - 1} />)}
          </Card>
        </div>
      </div>

      {/* approval bar */}
      <div style={{ position: "sticky", bottom: 0, marginTop: 12, display: "flex", alignItems: "center", gap: 12, padding: "12px 16px", background: "var(--bg-surface)", border: "1px solid var(--border-1)", borderRadius: 8, boxShadow: "var(--shadow-3)" }}>
        <Icon name="lock" size={15} color="var(--fg-4)" />
        <span style={{ fontSize: 12.5, color: "var(--fg-2)", flex: 1 }}>This narrative reads schedule versions only — it never mutates a baseline. Finalizing requires your approval and is logged to the audit trail.</span>
        <Button variant="ghost" size="sm">Request changes</Button>
        <Button variant="primary" size="sm" icon="check" onClick={() => setStatus("finalized")} disabled={status === "finalized"}>
          {status === "finalized" ? "Approved" : "Approve & finalize"}
        </Button>
      </div>
    </div>
  );
}

Object.assign(window, { NarrativeScreen });

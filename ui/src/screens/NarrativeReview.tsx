import { useEffect, useState } from "react";

import { Badge, Button, Card, Eyebrow, Mono, StatusDot } from "../components/ui";
import type { Client } from "../lib/api";
import type { NarrativeOut } from "../lib/types";

/**
 * Narrative review (M3 headline brought to the UI). The serif document on the left; the right rail is
 * the faithfulness gate (every claim is click-to-evidence), the evidence list, and the agent audit
 * stepper. The sticky bar finalizes via the HITL endpoint — the only path to "finalized" (ADR 0005).
 */
export function NarrativeReview({ client, narrativeId }: { client: Client; narrativeId: string }) {
  const [narr, setNarr] = useState<NarrativeOut | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const [active, setActive] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [approver, setApprover] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    setError(false);
    client
      .getNarrative(narrativeId)
      .then((n) => {
        if (!alive) return;
        setNarr(n);
        setStatus(n.status);
        setApprover(n.approver);
        setLoading(false);
      })
      .catch(() => {
        if (!alive) return;
        setError(true);
        setLoading(false);
      });
    return () => { alive = false; };
  }, [client, narrativeId]);

  if (loading) return <div style={{ padding: 20, color: "var(--fg-3)" }}>Loading narrative…</div>;
  if (error || !narr) return <div style={{ padding: 20, color: "var(--bad-600)" }}>Couldn't load the narrative.</div>;

  const finalized = status === "finalized";

  async function onApprove() {
    const res = await client.approveNarrative(narrativeId);
    setStatus(res.status);
    setApprover(res.approver);
  }

  return (
    <div style={{ maxWidth: 1060, margin: "0 auto", padding: 20 }}>
      <header style={{ display: "flex", alignItems: "flex-end", gap: 12, marginBottom: 16 }}>
        <div>
          <Eyebrow>Variance narrative · for approval</Eyebrow>
          <h1 style={{ fontSize: 24, fontWeight: 600, color: "var(--fg-1)", margin: "4px 0 0" }}>
            Monthly schedule variance
          </h1>
        </div>
        <div style={{ flex: 1 }} />
        <Badge tone={finalized ? "ok" : "warn"} icon={finalized ? "check" : "clock"}>
          {finalized ? "Finalized" : "Awaiting approval"}
        </Badge>
      </header>

      <div style={{ display: "grid", gridTemplateColumns: "1.55fr 1fr", gap: 12 }}>
        {/* The document */}
        <Card pad={0}>
          <div style={{ borderBottom: "1px solid var(--border-2)", background: "var(--bg-sunken)", padding: "12px 16px" }}>
            <Mono style={{ fontSize: 11.5, color: "var(--primary-700)" }}>{narr.method}</Mono>
          </div>
          <div style={{ padding: 16 }}>
            {narr.sections.map((s) => (
              <section key={s.name} style={{ marginBottom: 14 }}>
                <Eyebrow style={{ marginBottom: 6 }}>{s.name}</Eyebrow>
                <p className="tl-prose" style={{ margin: 0 }}>{s.prose}</p>
              </section>
            ))}
          </div>
        </Card>

        {/* Right rail */}
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <Card pad={14}>
            <Eyebrow style={{ marginBottom: 8 }}>Faithfulness gate</Eyebrow>
            <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 10 }}>
              <StatusDot tone={narr.validation.ok ? "ok" : "bad"} />
              <Mono style={{ fontSize: 13 }}>
                Hallucination rate {narr.validation.hallucination_rate.toFixed(1)}
              </Mono>
            </div>
            {narr.claims.map((c) => (
              <button key={c.citation_id} type="button" onClick={() => setActive(c.citation_id)}
                style={{ display: "flex", alignItems: "center", gap: 8, width: "100%", textAlign: "left",
                  padding: "6px 8px", border: "1px solid var(--border-1)", borderRadius: 6, marginBottom: 6,
                  background: active === c.citation_id ? "var(--primary-50)" : "var(--bg-surface)", cursor: "pointer" }}>
                <StatusDot tone="ok" size={6} />
                <Mono style={{ fontSize: 12 }}>{c.fact_key} = {String(c.value)}</Mono>
                <span style={{ flex: 1 }} />
                <Badge tone="primary" mono>{c.citation_id}</Badge>
              </button>
            ))}
            {active && narr.evidence[active] ? (
              <div style={{ marginTop: 8, padding: 10, background: "var(--bg-sunken)", borderRadius: 6,
                fontSize: 12.5, color: "var(--fg-2)" }}>
                {narr.evidence[active].text}
              </div>
            ) : null}
          </Card>

          <Card pad={14}>
            <Eyebrow style={{ marginBottom: 8 }}>Evidence</Eyebrow>
            {Object.entries(narr.evidence).map(([cid, e]) => (
              <div key={cid} style={{ fontSize: 12, color: "var(--fg-3)", marginBottom: 4 }}>
                <Mono>{cid}</Mono> · {e.source_id} · {e.timestamp}
              </div>
            ))}
          </Card>

          <Card pad={14}>
            <Eyebrow style={{ marginBottom: 8 }}>Agent audit trail</Eyebrow>
            {narr.audit_trail.map((a) => (
              <div key={a.seq} style={{ display: "flex", alignItems: "center", gap: 8, padding: "3px 0" }}>
                <StatusDot tone={a.node === "human_approval" && !finalized ? "warn" : "ok"} size={7} />
                <Mono style={{ fontSize: 12 }}>{a.node}</Mono>
              </div>
            ))}
            {finalized && approver ? (
              <div style={{ marginTop: 8, fontSize: 12, color: "var(--ok-700)" }}>Approved by {approver}</div>
            ) : null}
          </Card>
        </div>
      </div>

      <div style={{ position: "sticky", bottom: 0, marginTop: 12, display: "flex", alignItems: "center", gap: 12,
        padding: "12px 16px", borderTop: "1px solid var(--border-1)", background: "var(--bg-surface)", boxShadow: "var(--shadow-2)" }}>
        <Mono tone="muted" style={{ fontSize: 12 }}>Baseline immutable · approval is logged to the audit trail</Mono>
        <span style={{ flex: 1 }} />
        <Button variant="ghost" disabled={finalized}>Request changes</Button>
        <Button variant="primary" disabled={finalized} onClick={onApprove}>Approve &amp; finalize</Button>
      </div>
    </div>
  );
}

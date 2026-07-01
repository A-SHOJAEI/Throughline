import { useEffect, useState } from "react";

import { Badge, Button, Card, Eyebrow, Icon, Mono, StatusDot } from "../components/ui";
import type { Client } from "../lib/api";
import type { ActualsResult, ReviewItem, StatusPeriod } from "../lib/types";

/**
 * B1 status-update cycle — the weekly/monthly update. The OPEN period at its status date; bulk actuals
 * entry (high-confidence applies and feeds the re-forecast, low-confidence queues for review, ADR 0005);
 * and the immutable, audited close. Bound to the status-period + review-queue endpoints. A closed period
 * takes no further actuals (ADR 0001).
 */
export function StatusUpdate({ client, projectId }: { client: Client; projectId: string }) {
  const [periods, setPeriods] = useState<StatusPeriod[] | null>(null);
  const [review, setReview] = useState<ReviewItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const [result, setResult] = useState<ActualsResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  // the actuals entry form (one row is enough for the MVP cycle; bulk entry posts an array)
  const [code, setCode] = useState("A");
  const [pct, setPct] = useState("1.0");
  const [conf, setConf] = useState("0.95");

  function load(isAlive: () => boolean = () => true) {
    setLoading(true);
    setError(false);
    Promise.all([client.listStatusPeriods(projectId), client.getReviewQueue(projectId).catch(() => [])])
      .then(([ps, rq]) => { if (isAlive()) { setPeriods(ps); setReview(rq); setLoading(false); } })
      .catch(() => { if (isAlive()) { setError(true); setLoading(false); } });
  }
  useEffect(() => {
    let alive = true;
    load(() => alive);
    return () => { alive = false; };          // guard against setState after unmount / projectId change
  }, [client, projectId]);

  if (loading) return <div style={{ padding: 20, color: "var(--fg-3)" }}>Loading the status period…</div>;
  if (error || !periods) return <div style={{ padding: 20, color: "var(--bad-600)" }}>Couldn't load the status period.</div>;

  const open = periods.find((p) => p.state === "open") ?? null;

  async function enter() {
    if (!open) return;
    setBusy(true); setActionError(null);
    try {
      const r = await client.enterActuals(projectId, open.id, [{
        activity_code: code, pct: pct === "" ? null : Number(pct), confidence: Number(conf),
        provenance_uri: `manual://pm/${code}`, source_system: "manual",
      }]);
      setResult(r);
      const rq = await client.getReviewQueue(projectId).catch(() => review);
      setReview(rq);
    } catch { setActionError("Couldn't enter actuals — the period may be closed (immutable, ADR 0001)."); }
    finally { setBusy(false); }
  }

  async function openPeriod() {
    setBusy(true); setActionError(null);
    try {
      const today = open?.status_date ?? new Date().toISOString().slice(0, 10);
      await client.openStatusPeriod(projectId, today);
      load();
    } catch { setActionError("Couldn't open a status period."); }
    finally { setBusy(false); }
  }

  async function close() {
    if (!open) return;
    setBusy(true); setActionError(null);
    try {
      const closed = await client.closeStatusPeriod(open.id);
      setPeriods((periods ?? []).map((p) => (p.id === closed.id ? closed : p)));  // reflect the close
    } catch { setActionError("Couldn't close the period."); }
    finally { setBusy(false); }
  }

  const fieldStyle: React.CSSProperties = {
    height: 28, padding: "0 8px", borderRadius: 6, border: "1px solid var(--border-1)",
    background: "var(--bg-surface)", fontFamily: "var(--font-mono)", fontSize: 12, color: "var(--fg-1)", width: 84,
  };

  return (
    <div style={{ maxWidth: 1000, margin: "0 auto", padding: 20 }}>
      <header style={{ marginBottom: 16 }}>
        <Eyebrow>Status update</Eyebrow>
        <h1 style={{ fontSize: 24, fontWeight: 600, color: "var(--fg-1)", margin: "4px 0 0" }}>Weekly / monthly update</h1>
      </header>

      {actionError ? (
        <div style={{ marginBottom: 12, padding: "8px 12px", borderRadius: 6, background: "var(--bad-50, #fee)",
          color: "var(--bad-600)", fontSize: 12.5 }}>{actionError}</div>
      ) : null}

      {open ? (
        <Card style={{ marginBottom: 14 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 12 }}>
            <StatusDot tone="ok" />
            <div style={{ fontWeight: 600, color: "var(--fg-1)" }}>Status date</div>
            <Mono style={{ fontSize: 14, color: "var(--fg-1)" }}>{open.status_date}</Mono>
            <Badge tone="ok">open</Badge>
            <div style={{ flex: 1 }} />
            <Button variant="secondary" icon="lock" onClick={close} disabled={busy}>Close period</Button>
          </div>

          <div style={{ display: "flex", alignItems: "flex-end", gap: 10, flexWrap: "wrap" }}>
            <Labeled label="Activity"><input style={fieldStyle} value={code} onChange={(e) => setCode(e.target.value)} /></Labeled>
            <Labeled label="% complete"><input style={fieldStyle} value={pct} onChange={(e) => setPct(e.target.value)} /></Labeled>
            <Labeled label="Confidence"><input style={fieldStyle} value={conf} onChange={(e) => setConf(e.target.value)} /></Labeled>
            <Button variant="primary" icon="plus" onClick={enter} disabled={busy}>Enter actuals</Button>
          </div>

          {result ? (
            <div style={{ marginTop: 12, display: "flex", gap: 10, alignItems: "center", fontSize: 13 }}>
              <Badge tone="ok" icon="check">{result.accepted} accepted</Badge>
              <Badge tone="warn" icon="eye">{result.queued_for_review} queued for review</Badge>
              <span style={{ color: "var(--fg-3)", fontSize: 12 }}>
                high-confidence updates feed the re-forecast; low-confidence queue for human review (ADR 0005)
              </span>
            </div>
          ) : null}
        </Card>
      ) : (
        <Card style={{ marginBottom: 14, padding: 24, textAlign: "center" }}>
          <div style={{ color: "var(--fg-3)", marginBottom: 10 }}>
            No open status period. The last period is closed (immutable) — open the next one to enter actuals.
          </div>
          <Button variant="primary" icon="plus" onClick={openPeriod} disabled={busy}>Open status period</Button>
        </Card>
      )}

      <Card pad={0}>
        <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "10px 16px",
          borderBottom: "1px solid var(--border-2)" }}>
          <Icon name="eye" size={15} color="var(--warn-600)" />
          <div style={{ fontWeight: 600, color: "var(--fg-1)" }}>Low-confidence review queue</div>
          <Mono style={{ color: "var(--fg-3)" }}>{review.length}</Mono>
        </div>
        {review.length === 0 ? (
          <div style={{ padding: 16, color: "var(--fg-3)" }}>Nothing awaiting review.</div>
        ) : review.map((o) => (
          <div key={o.id} data-testid="review-item" style={{ display: "flex", alignItems: "center", gap: 12,
            padding: "10px 16px", borderBottom: "1px solid var(--border-2)" }}>
            <Mono style={{ width: 90, color: "var(--fg-2)" }}>{(o.candidate_activity || []).join(", ")}</Mono>
            <span style={{ flex: 1, fontSize: 12.5, color: "var(--fg-3)" }}>{o.provenance_uri}</span>
            <Mono style={{ color: "var(--fg-2)" }}>conf {o.confidence}</Mono>
            <Badge tone="warn">pending review</Badge>
          </div>
        ))}
      </Card>
    </div>
  );
}

function Labeled({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label style={{ display: "flex", flexDirection: "column", gap: 3 }}>
      <span style={{ fontSize: 10.5, textTransform: "uppercase", letterSpacing: 0.5, color: "var(--fg-4)" }}>{label}</span>
      {children}
    </label>
  );
}

import { useEffect, useState } from "react";

import { Badge, Button, Card, Eyebrow, Icon, Mono } from "../components/ui";
import type { Client } from "../lib/api";
import type { Baseline } from "../lib/types";

/**
 * B4 governed baseline lifecycle — multiple baselines over a project's life; the re-baseline action is
 * an explicit, logged, N-DISTINCT-APPROVAL event (ADR 0001), never automatic; an approved baseline is
 * immutable. Bound to the baseline create/list/approve endpoints. A draft shows its approval progress
 * and an approve action; an approved baseline shows as locked.
 */
const REQUIRED = 2; // the governed minimum (server-enforced); shown so the progress reads N/REQUIRED

export function BaselineLifecycle({ client, projectId }: { client: Client; projectId: string }) {
  const [baselines, setBaselines] = useState<Baseline[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  function load(isAlive: () => boolean = () => true) {
    setLoading(true); setError(false);
    client.listBaselines(projectId)
      .then((b) => { if (isAlive()) { setBaselines(b); setLoading(false); } })
      .catch(() => { if (isAlive()) { setError(true); setLoading(false); } });
  }
  useEffect(() => {
    let alive = true;
    load(() => alive);
    return () => { alive = false; };          // guard against setState after unmount / projectId change
  }, [client, projectId]);

  if (loading) return <div style={{ padding: 20, color: "var(--fg-3)" }}>Loading baselines…</div>;
  if (error || !baselines) return <div style={{ padding: 20, color: "var(--bad-600)" }}>Couldn't load baselines.</div>;

  async function approve(id: string) {
    setBusy(true); setActionError(null);
    try { await client.approveBaseline(id, REQUIRED); load(); }
    catch { setActionError("Couldn't approve — it may already be approved (immutable, ADR 0001)."); }
    finally { setBusy(false); }
  }
  async function create() {
    setBusy(true); setActionError(null);
    try { await client.createBaseline(projectId, { snapshot: {} }); load(); }
    catch { setActionError("Couldn't create the baseline."); }
    finally { setBusy(false); }
  }

  return (
    <div style={{ maxWidth: 1000, margin: "0 auto", padding: 20 }}>
      <header style={{ display: "flex", alignItems: "flex-end", marginBottom: 16 }}>
        <div>
          <Eyebrow>Change control</Eyebrow>
          <h1 style={{ fontSize: 24, fontWeight: 600, color: "var(--fg-1)", margin: "4px 0 0" }}>Baselines &amp; revisions</h1>
        </div>
        <div style={{ flex: 1 }} />
        <Button variant="primary" icon="plus" onClick={create} disabled={busy}>New baseline</Button>
      </header>

      <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 12, fontSize: 12.5, color: "var(--fg-3)" }}>
        <Icon name="lock" size={14} color="var(--fg-4)" />
        Re-baselining is a governed, logged, multi-approval action — it needs {REQUIRED} distinct approvers and
        is never automatic (ADR 0001).
      </div>

      {actionError ? (
        <div style={{ marginBottom: 10, padding: "8px 12px", borderRadius: 6, background: "var(--bad-50, #fee)",
          color: "var(--bad-600)", fontSize: 12.5 }}>{actionError}</div>
      ) : null}

      <Card pad={0}>
        {baselines.map((b) => {
          const approved = b.status === "approved";
          return (
            <div key={b.id} data-testid="baseline-row" style={{ display: "flex", alignItems: "center", gap: 12,
              padding: "12px 16px", borderBottom: "1px solid var(--border-2)" }}>
              <Mono style={{ width: 80, color: "var(--fg-2)" }}>{b.id}</Mono>
              <Badge tone={approved ? "ok" : "warn"} icon={approved ? "lock" : "pencil"}>{b.status}</Badge>
              <span style={{ fontSize: 12.5, color: "var(--fg-3)" }}>
                effective {b.effective_date ?? "—"}
              </span>
              <div style={{ flex: 1 }} />
              <Mono style={{ fontSize: 12.5, color: "var(--fg-3)" }}>
                {b.approvals.length}/{REQUIRED} approvals
              </Mono>
              {approved ? (
                <Badge tone="neutral" icon="lock">immutable</Badge>
              ) : (
                <Button variant="secondary" icon="check" size="compact" onClick={() => approve(b.id)} disabled={busy}>
                  Approve
                </Button>
              )}
            </div>
          );
        })}
      </Card>
    </div>
  );
}

import { useState } from "react";

import { Badge, Button, Card, Eyebrow, Icon, Mono } from "../components/ui";
import type { Client } from "../lib/api";

/**
 * Report package — download the monthly deliverables produced by the B2 report engine (`reports.py`) as
 * PDF / DOCX / XLSX, via the typed client (GET /projects/{id}/reports/{kind}). DCMA + look-ahead are
 * project-only; narrative needs a stored narrative id. (EVM/SRA reports need forecast inputs — follow-up.)
 */
const REPORTS: { kind: string; label: string; desc: string; formats: string[] }[] = [
  { kind: "dcma", label: "DCMA-14 health", desc: "14 schedule-quality checks + GAO rollup",
    formats: ["pdf", "docx"] },
  { kind: "lookahead", label: "Look-ahead", desc: "activities in the N-week window",
    formats: ["pdf", "docx", "xlsx"] },
  { kind: "narrative", label: "Delay narrative", desc: "the cited delay/variance narrative (needs an id)",
    formats: ["pdf", "docx"] },
];


export function ReportPackage({ client, projectId }: { client: Client; projectId: string }) {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [weeks, setWeeks] = useState(3);
  const [narrativeId, setNarrativeId] = useState("");

  async function download(kind: string, format: string) {
    setBusy(`${kind}-${format}`);
    setError(null);
    try {
      const extra: { weeks?: number; narrativeId?: string } =
        kind === "lookahead" ? { weeks } : kind === "narrative" ? { narrativeId } : {};
      const blob = await client.downloadReport(projectId, kind, format, extra);
      // trigger a browser download (guarded for jsdom / non-DOM environments)
      if (typeof URL !== "undefined" && URL.createObjectURL) {
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `${kind}.${format}`;
        a.click();
        URL.revokeObjectURL(url);
      }
    } catch {
      setError(`Couldn't download the ${kind} report (${format}). Check access and try again.`);
    } finally {
      setBusy(null);
    }
  }

  const field: React.CSSProperties = {
    height: 28, padding: "0 8px", borderRadius: 6, border: "1px solid var(--border-1)",
    background: "var(--bg-surface)", fontFamily: "var(--font-mono)", fontSize: 12, color: "var(--fg-1)",
  };

  return (
    <div style={{ maxWidth: 900, margin: "0 auto", padding: 20 }}>
      <header style={{ marginBottom: 16 }}>
        <Eyebrow>Reports</Eyebrow>
        <h1 style={{ fontSize: 24, fontWeight: 600, color: "var(--fg-1)", margin: "4px 0 0" }}>Report package</h1>
      </header>

      {error ? (
        <div style={{ marginBottom: 12, padding: "8px 12px", borderRadius: 6, background: "var(--bad-50, #fee)",
          color: "var(--bad-600)", fontSize: 12.5 }}>{error}</div>
      ) : null}

      <Card pad={0}>
        {REPORTS.map((r) => (
          <div key={r.kind} data-testid={`report-${r.kind}`} style={{ display: "flex", alignItems: "center",
            gap: 12, padding: "12px 16px", borderBottom: "1px solid var(--border-2)" }}>
            <div style={{ flex: 1 }}>
              <div style={{ fontWeight: 600, color: "var(--fg-1)" }}>{r.label}</div>
              <div style={{ fontSize: 12, color: "var(--fg-3)" }}>{r.desc}</div>
            </div>
            {r.kind === "lookahead" ? (
              <label style={{ display: "flex", alignItems: "center", gap: 4, fontSize: 11.5, color: "var(--fg-3)" }}>
                weeks
                <input style={{ ...field, width: 48 }} value={weeks}
                  onChange={(e) => setWeeks(Number(e.target.value) || 1)} />
              </label>
            ) : null}
            {r.kind === "narrative" ? (
              <input style={{ ...field, width: 120 }} placeholder="narrative id" value={narrativeId}
                onChange={(e) => setNarrativeId(e.target.value)} />
            ) : null}
            {r.formats.map((f) => (
              <Button key={f} variant="secondary" size="compact" icon="download"
                onClick={() => download(r.kind, f)} disabled={busy === `${r.kind}-${f}`}>
                {f.toUpperCase()}
              </Button>
            ))}
          </div>
        ))}
        <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "11px 16px", fontSize: 11.5, color: "var(--fg-3)" }}>
          <Icon name="info" size={13} color="var(--fg-4)" />
          <Mono>Every figure reconciles to the engine that produced it.</Mono>
          <Badge tone="neutral">read-only</Badge>
        </div>
      </Card>
    </div>
  );
}

# Track B.3 Exit Report — SQL tenant export/erasure (Track B complete)

Track B, sub-component 3 — the D3 SQL deferrals. `SqlAlchemyStore.export_tenant`/`purge_tenant` so the
`/tenant/*` endpoints work on the **production** store (they `AttributeError`'d before), making D3's
portability + right-to-erasure durable. With B.1 (progress) + B.2 (forecasts), **Track B is complete.**

## What changed (`SqlAlchemyStore`)
- `export_tenant(tenant)` — same bundle shape as `InMemoryStore` (projects/baselines/forecasts/narratives/
  portfolio/locations/audit), tenant-scoped from Postgres + the in-memory shims.
- `purge_tenant(tenant)` — deletes the tenant's projects (ORM cascade → activities/calendars/wbs/
  relationships) + explicit deletes of baselines/forecasts/progress_state + audit rows + in-memory shims;
  returns per-kind counts. Reuses `purge_project` for the progress aggregate + snapshot row.
- `_tenant_project_ids` — projects by `tenant_id`.

## Self-gating result
- **verifier (falsification, real Postgres):** **GATE HOLDS** — exhaustive orphan hunt after
  `purge_tenant('acme')`: **0 surviving acme rows across all 9 tables** (project/activity/calendar/wbs_node/
  relationship/baseline_version/forecast_version/progress_state/audit_event), no dangling FKs, no FK-order
  IntegrityError (forecasts/baselines deleted before the project; cascade handled the rest); globex fully
  intact across every table; erasure survives a restart (new store sees acme gone, globex present incl.
  hydrated progress); `export_tenant` is tenant-scoped with zero cross-tenant ids; the `/tenant/export` +
  `/tenant/erasure` endpoints work on a `SqlAlchemyStore` app (owner 200, viewer 403, wrong confirm 409); a
  no-project tenant purges to zeroed counts without crashing. (The verifier's single "false alarm" was its
  own duplicate-seeding bug, self-corrected — no implementation defect.)
- **Postgres RLS** — deferred as **defense-in-depth**, not a functional gap (BLOCKERS logged). Tenant
  isolation is already enforced at the app layer (A4b strict on every project-scoped read/write + the job
  IDOR fix) and proven by the D3 cross-tenant sweep; a real RLS layer needs a per-session GUC + policies on
  every tenant table + the store setting it from the principal — a deep query-path integration that adds
  belt-and-suspenders beneath an already-enforced+tested gate. Sequenced as future hardening.
- **Self-gating rule:** complete erasure proven on real Postgres, no cross-tenant damage, restart-safe,
  endpoints functional, no weakened test — **met.**

## Tests
3 tests (export tenant-scoped; purge erases acme fully + survives restart + globex intact; the /tenant/*
endpoints work on the SQL store). Full suite green.

## Track B — COMPLETE
- **B.1** durable progress ✅ · **B.2** durable forecasts ✅ · **B.3** SQL tenant export/erasure ✅
- The released product now persists the full practitioner state (authoring + baselines + progress +
  forecasts) across a restart on Postgres, with complete per-tenant erasure. (Multi-replica concurrency +
  Postgres RLS are documented defense-in-depth follow-ups.)

**Next: Phase E** (OSS release prep) → `RELEASE-READINESS.md` → **STOP for go-ahead**. (Trained-model EVIDENCE
rows + G5/G6/F3 fold in when the 4090-box results arrive.)

**Gate: Track B.3 (SQL tenant export/erasure) — PASS.**

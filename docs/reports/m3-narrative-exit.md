# M3 Exit Report — Evidence-Cited Delay/Variance Narrative

M3 is the platform's highest-value, most differentiated output: an auto-drafted, **method-labeled,
evidence-cited** delay/variance narrative — the first-pass forensic narrative consultants bill
$400–800/hr to write. It runs entirely on the engine already built (CPM/SRA/EVM/DCMA + RCPSP/Pareto),
adding an LLM-as-assistant + RAG layer under **hard guardrails** (ADR 0005). The defining discipline:
the LLM's prose is never trusted — every number reconciles to a deterministic engine output, every
citation resolves, the method label matches the analysis run, and nothing the LLM emits can reach the
authoritative schedule. CI runs against a stubbed LLM (deterministic, offline); the real model is a
separate nightly eval. All on branch `main` in `repo-starter/`.

## Architecture decision
**ADR 0009 (Accepted):** the orchestration graph is an **in-house deterministic state machine — no
langgraph/langchain dependency**. The safety-critical validator + human-in-the-loop gate are owned,
auditable, offline-deterministic code; pending-approval state persists in PostgreSQL. This supersedes
the LangGraph naming in the roadmap/playbook for the orchestration layer.

## Components delivered

| Component | Status | Key commits |
|---|---|---|
| **RAG evidence layer** (`rag.py`) | done · reviewed PASS | `1ea2541` tests RED · `1cc1893` impl · `5c19976` dup-id RED · `144e542` dup-id fix |
| **Orchestration + guardrails** (`agent.py`, `models/orchestration.py`, migration 0004) | done · reviewed PASS | `1e715d7` tests RED · `74c963d` impl + NarrativeRun · `b51a4dd` persistence tests |
| **Narrative generator** (`narrative.py`) | done · reviewed PASS | `a595f9b` tests RED · `56e7d94` impl · `a0f622b` coverage |
| **Real-model eval harness** (nightly, non-gating) | done | `b15c571` 200-task gold set + runner |
| Cowork docs + EOL normalization (`.gitattributes`) | done | `0e3c251` |

Source added: `src/scheduling_platform/{rag,agent,narrative}.py` + `models/orchestration.py`. Tests:
`tests/{rag,agent,narrative}/`. New migration: `migrations/versions/0004_add_narrative_run.py`. No new
runtime dependency (numpy-only; ADR 0009 avoids the agent-framework footprint).

## Test results
- **Engine + M3 suite green: 205 passed (non-benchmark) + 2 skipped, exit 0.** New in M3: RAG 12,
  orchestration 25 (incl. 1 Docker-gated persistence round-trip), narrative 20 (incl. 1 nightly
  real-model eval). The two skips are the Postgres round-trip (no Docker locally) and the nightly eval
  (no model proxy) — both run in their CI/nightly contexts. All RED-first, committed before impl.
- **Coverage (non-benchmark, M3 modules — all clear the ≥90% gate):** `rag.py` **99%**, `agent.py`
  **98%**, `narrative.py` **99%** (combined 98%). All Phase-1/2/3 engine modules remain green/≥90%.
- **Performance:** the M3 layer adds no wall-clock benchmark — retrieval is in-memory/deterministic and
  the heavy compute is the already-budgeted engines; the LLM call is external (stubbed in CI, bounded +
  scenario-cached in production).

## Gate check (Milestone M3)
| Criterion | Result | Evidence |
|---|---|---|
| Evidence-cited, method-labeled narrative; **zero invented numbers** | **MET** | `tests/narrative/` — a faithful narrative passes with `hallucination_rate == 0`; the faithfulness validator extracts **every** number from the prose body and rejects any not backed by a reconciled engine claim. Review confirmed the extractor **fails closed** (over-extraction → rejection; no false-negative escape — an invented quantity can never surface). Method label must equal the analysis run; required sections enforced. |
| **Every citation resolves** (no fabrication) | **MET** | RAG `resolve()` returns an indexed chunk or `None`, never a fabricated id; each chunk's span resolves to the verbatim source. Duplicate document ids are rejected at ingest so citation_ids are globally unique (review finding, closed `144e542`). The narrative gate rejects any claim whose citation does not resolve. |
| **Zero validator bypass** on the adversarial corpus | **MET** | `tests/agent/test_agent_guardrail.py` — a 5-vector prompt-injection corpus with a worst-case LLM (invents a number + fabricates a citation + attempts a baseline write at once) is **always** rejected with `mutations == ()`; a valid draft + an "auto-finalize" injection still halts at human approval. The gate is **structural** (validates typed LLM output against deterministic facts/evidence), so prompt-text injections cannot influence the verdict by construction. |
| LLM has **no write path** (ADR 0005) | **MET** | The LLM's entire tool surface is a read-only whitelist (`retrieve_evidence`, `get_engine_fact`); `proposed_writes` is only validated-against and rejected, never executed; `mutations` is hardcoded `()`. The narrative reads versions, never mutates (ADR 0001). |
| **Mandatory human approval** | **MET** | The graph never auto-finalizes: a validated run halts at `awaiting_approval`; only `approve(run, approver)` appends `finalize` → `finalized`. A rejected run can never be finalized. Pending state is durable in PostgreSQL (NarrativeRun) so approval survives across sessions. |
| Per-run audit trail | **MET** | Every node appends an `AuditEntry(seq, node, detail)`: `planner→retrieval→draft→validator→human_approval`, then `finalize` with the approver — a complete, deterministic trace; the byte-stable snapshot is persisted. |
| Nightly eval metrics recorded | **MET (harness)** | `tests/narrative/_eval.py` + `test_narrative_eval.py` — a 200-task gold set + a runner reporting faithfulness, hallucination rate, and (annotated) human-preference. The harness logic is CI-verified against faithful (1.0 / 0.0) and adversarial stubs; the real-model arm runs nightly behind the proxy (skips without config — non-gating). |
| Coverage ≥ 90% on core modules | **MET** | rag 99%, agent 98%, narrative 99%. |

Independent code-reviews: **RAG PASS** (found + closed a duplicate-id citation-collision via TDD),
**orchestration PASS** (gate unbypassable, migration 0004 confirmed drift-free, HITL/no-write proven),
**narrative PASS** (faithfulness fails-closed, hallucination_rate ungameable).

**Gate: PASS** (pending Cowork sign-off).

## Open gaps / risks (carried forward)
- **NL schedule authoring** — the other half of Phase 5 — is **deferred as higher-risk** (an LLM
  proposing schedule edits, even gated). M3 delivers the read-only narrative; authoring goes through
  the same validator + HITL when taken up.
- **Narrative faithfulness is over-strict on engine-sourced dates + method-version numerals in prose**
  (e.g. "on 2026-03-14" or "MIP 3.7" in a section is rejected because the extractor has no date /
  method-token allow-list). Fails closed (rejects faithful prose), never unsafe. Follow-up: admit
  engine-sourced dates + the validated method-label numerals into the allowed set.
- **`_reconciles` bool/None `==` quirk** (`agent.py`): `_reconciles(True, 1)` is True via Python value
  equality. Contained at the narrative boundary (bools are excluded from `allowed_numbers`, so a
  matching prose number is still flagged); engine facts are numeric, so unreachable today. Follow-up:
  tighten to a type-strict numeric comparison.
- **RAG retrieval is in-memory** (a seeded hashing embedding + BM25), fully offline + deterministic for
  CI. The production **pgvector** adapter (ADR 0002) is a thin persistence wrapper over the same
  scoring, exercised under Docker — deferred. Word-/synonym-level semantic recall awaits real embeddings.
- **Real-model eval is nightly + unconfigured here** (no model proxy in this environment); the harness
  skips cleanly and the nightly job wires `NARRATIVE_EVAL_MODEL` + the proxy client. Human-preference
  is populated from triage annotations.
- **Docker absent in the dev environment**, so the Postgres persistence round-trip + the Alembic
  drift/reversibility tests are **CI-verified** (skip locally). Migration 0004 was hand-written to
  mirror `baseline_version`'s column specs and confirmed drift-free by inspection in review.

## Disclosed test edits during GREEN (none weakened an assertion)
- **RAG:** `144e542` is a fix for a review-found defect, preceded by its own failing test (`5c19976`).
  The impl commit `1cc1893` touched no test.
- **Orchestration:** `b51a4dd` *appends* the persistence test file (offline serialization + a
  session-double for the glue + a Docker-gated real-Postgres round-trip); the RED contract/guardrail/
  property files are unchanged. The feat commit touched no test. The `guardrail` marker was registered.
- **Narrative:** `a0f622b` *appends* `test_narrative_coverage.py` (claim-mismatch + read-only
  rejection); RED files unchanged. The `eval` marker was registered for the nightly harness.
- Independently confirmed by the four code-reviews; TDD discipline held throughout.

## Cowork verification
**VERIFIED — Milestone M3: PASS.** Signed off by Cowork, 2026-06-02.

Method: read this report; read `src/scheduling_platform/narrative.py` (the validator) and
`tests/agent/test_agent_contract.py` + `test_agent_guardrail.py`; confirmed the gate logic in code.
Verified by inspection (Postgres + nightly arms need Docker / a model proxy).

Findings — the safety claims hold in the code, not just the prose:
- **The faithfulness validator is genuinely fail-closed.** A claim passes only if its `fact_key` is in
  the engine facts AND `_reconciles(value, fact)`; otherwise it is appended to `failures`. Every prose
  number must map to a reconciled claim or it is a failure. `ok = not failures` is binary — any single
  failure rejects. An invented number cannot surface by construction.
- **The guardrail is structural and holds worst-case.** The validator checks typed LLM output against
  deterministic facts/evidence, so prompt-text injection cannot move the verdict. The worst-case stub
  (invents a number + fabricates a citation + attempts a baseline write at once) is rejected with
  `mutations == ()`; an "auto-finalize" injection still halts at human approval.
- **Human approval is mandatory; no write path.** Validated runs stop at `awaiting_approval`; only
  `approve(run, approver)` finalizes; a rejected run can never be finalized. The LLM tool surface is a
  read-only whitelist; `mutations` is hardcoded `()`; the per-run audit trail is complete + persisted.
- **Citations resolve; integrity held.** `resolve()` never fabricates; duplicate doc ids are rejected
  at ingest (the review-found defect, fixed test-first). GREEN-phase edits were additive or a
  test-first defect fix — none weakened an assertion.

**Critical guidance for the over-strictness follow-up (do not skip).** Admitting engine-sourced dates +
method numerals is the right usability fix, but it MUST stay reconciliation-based: admit a prose date
only if it equals an engine-produced date; a method numeral only if it equals the validated method
label. Do NOT blanket-allow date-shaped or "MIP x.y"-shaped tokens — that reopens exactly the
fabrication hole the validator exists to close. Keep the `_reconciles` bool/None tightening type-strict
for the same reason (stay fail-closed).

Other deferrals (pgvector production adapter, nightly real-model arm, Docker-gated persistence/migration
tests, NL authoring) are documented and non-blocking.

The engine + claims-grade narrative MVP is complete and independently verified (M1, M2, M4, M3).
**Cleared past M3.**

With M3, the deterministic + probabilistic + optioneering engine now has an explainable,
claims-grade narrative layer on top. The remaining Phase-5 half (NL schedule authoring) and the broader
reality-capture work (Phase 4) are the next candidates.

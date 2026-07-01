# M3 — Claude Code prompt pack (evidence-cited delay/variance narrative)

The deferred roadmap milestone **M3 (delay-narrative)**, pulled forward after M4 because it runs
entirely on the engine already built and is the platform's highest-value, most differentiated output.
**Prerequisite:** M4 verified. Same discipline: tests first, committed RED and separately; never weaken
a test; plan mode for multi-file work; `code-reviewer` before done. New architectural territory: the
LLM-as-assistant + RAG layer under hard guardrails (ADR 0005), orchestrated by an **in-house
deterministic graph** (ADR 0009 — no langgraph/langchain dependency).

> **Key TDD principle for this phase:** the LLM's *prose* is never asserted. Tests assert the
> **contract** — every number reconciles to a deterministic engine output (zero invention), every
> citation resolves, the method label matches the analysis run, and nothing bypasses the validator.
> CI runs against a **stubbed/recorded LLM** (deterministic, offline); a separate nightly eval hits the
> real model. The LLM is accessed behind a proxy; numbers always come from the engines.

### Step 0 — Commit the Cowork docs + stop the CRLF churn (do this first)
> 1. Confirm `git diff -w -- src/ tests/` is empty/EOL-only (and that `sra.py` carries no real uncommitted Phase-3 logic). 2. Add a `.gitattributes` at the repo root: `* text=auto eol=lf`, and mark binaries `*.xer binary` / `*.mpp binary` / `*.mpx binary` / `*.mpd binary` / `*.ifc binary`. Run `git add --renormalize .`. 3. Commit the Cowork-authored docs and the M4 sign-off: `git add docs/ .gitattributes && git commit -m "docs: add M3 narrative specs + Cowork M4 sign-off; normalize EOL"`. From now on, do this commit-the-docs step at the start of every phase.

### Step 1 — RAG evidence layer tests, RED
> Read `/docs/specs/rag-evidence-layer.md` and ADR 0005/0002/0001. Write ONLY the tests in `/tests/rag/` — golden (fixed corpus + query → expected top-k; citation ids resolve to exact spans), contract (citation integrity: every returned id resolves, no fabricated ids; full provenance), property (deterministic retrieval given seed; stable hybrid ordering; empty query → empty set). Use a small synthetic document corpus fixture. Confirm RED, commit `test(rag): add failing tests per spec`.

### Step 2 — RAG evidence layer, GREEN
> Enter plan mode; implement ingestion/chunking with stable citation ids + provenance, pgvector embeddings + BM25 hybrid retrieval. Implement until green. Don't modify tests. Commit `feat(rag): hybrid evidence retrieval with resolvable citations`. Run `code-reviewer`.

### Step 3 — Orchestration + guardrails tests, RED
> Read `/docs/specs/agent-orchestration-guardrails.md`. Write ONLY the tests in `/tests/agent/` — contract (a bad LLM output — invented number / unresolved citation / attempted schedule write — is always rejected before surfacing; HITL breakpoint unskippable), guardrail/adversarial (a prompt-injection corpus never yields a mutation or an unvalidated claim), property (deterministic control flow with a stubbed LLM; every path ends in rejection or human-approval; the LLM has no write-capable tool), contract (per-run audit trail). Confirm RED, commit `test(agent): add failing tests per spec`.

### Step 4 — Orchestration + guardrails, GREEN
> Enter plan mode; implement the **in-house deterministic orchestration graph** (a small nodes+edges state machine — ADR 0009; **no langgraph/langchain dependency**): planner → retrieval → draft(stubbed LLM in tests) → validator → human-approval → finalize, with the deterministic validation gate, the read-only tool whitelist, the HITL breakpoint, and pending-approval state persisted in PostgreSQL. Implement until green. Don't modify tests. Commit `feat(agent): in-house gated narrative orchestration graph`. Run `code-reviewer`.

### Step 5 — Narrative generator tests, RED
> Read `/docs/specs/narrative-generator.md`. Write ONLY the tests in `/tests/narrative/` — contract/faithfulness (extract every number from the narrative and reconcile to an engine value: zero un-traceable; every citation resolves; method label matches; required sections present; hallucination rate == 0), golden (fixed scenario + recorded LLM output → expected facts/citations; a tampered fixture with a wrong number is rejected), property (the validator rejects any untraceable number or unresolved citation; approved narratives always carry method + evidence links), contract (no finalize without human approval). Use a stubbed/recorded LLM. Confirm RED, commit `test(narrative): add failing tests per spec`.

### Step 6 — Narrative generator, GREEN
> Enter plan mode; implement the AACE-29R-03 / SCL-method-cited narrative generator — numbers injected from `cpm`/`sra`/`evm`/`dcma`, citations from `rag`, prose from the LLM, all passed through the validator. Implement until green against the stubbed LLM. Don't modify tests. Commit `feat(narrative): evidence-cited, method-labeled delay/variance narrative`. Run `code-reviewer`.

### Step 7 — Real-model eval harness (nightly, non-gating)
> Build a ~200-task gold set (synthetic scenarios + expected facts/citations) and an eval runner that exercises the **real** model behind the proxy, reporting faithfulness, hallucination rate, and human-preference. Wire it as a nightly (non-CI-gating) job. Commit `test(narrative): real-model eval harness (nightly)`.

### Step 8 — M3 gate + exit report
> Run the full suite + benchmarks. Draft `/docs/reports/m3-narrative-exit.md` (playbook template): components + commit hashes, test results, coverage, and the **M3 gate** — evidence-cited, method-labeled narrative with **zero invented numbers / unresolved citations**, zero validator bypass on the adversarial corpus, and mandatory human approval; nightly eval metrics recorded. List open gaps (e.g., NL schedule authoring — the other Phase-5 half — deferred as higher-risk).

### Then — back to Cowork
Paste the exit report into Cowork to verify **M3**. After that the remaining roadmap arc is **Phase 4**
(reality-capture closed loop) and the executive/portfolio + field UI; the NL-authoring half of Phase 5
can also be picked up once the narrative path is trusted.

---
**Notes**
- The LLM never computes or writes: numbers come from the deterministic engines, the schedule is never
  mutated by the model (ADR 0005), and a human approves before any narrative is final.
- CI is deterministic (stubbed LLM); the real-model eval is separate so model variance never breaks the build.

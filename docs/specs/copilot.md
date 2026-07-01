# Component: F4 — Agentic copilot + vLLM serving (Phase F)

## Purpose
A conversational copilot over the whole engine — "explain the slip", "draft the look-ahead", "what if we
add a crew", "write the delay narrative" — that is **structurally incapable of writing the schedule or
fabricating a number** (ADR 0005/0009). It composes the existing gated machinery: RAG over the project
(`rag`), the in-house tool-whitelisted orchestration (`agent`), and the deterministic faithfulness +
mutation gates (`narrative`, `authoring`) with mandatory HITL. The LLM may only **read and propose** — there
is no write/commit tool in its registry — and every proposed mutation is validated on a candidate and left
**pending human approval**; every stated number must reconcile to an engine fact and resolve to a citation.
Plus the production **vLLM serving** path (`llm.py`) implementing the injectable `llm(prompt, tools)->Draft`
contract (default Qwen3.6-35B-A3B-AWQ; A/B vs Gemma-4-26B-A4B in a nightly eval). Strict TDD; dual self-review
(the verifier tasked with getting the copilot to write the schedule, commit without approval, or surface an
uncited/invented number — incl. the prompt-injection corpus).

## Reuse
`rag.build_index`/`EvidenceIndex.retrieve`/`resolve`; `agent.Tool`/`tool_whitelist`/`Claim`/`_reconciles`/
`AuditEntry`; `narrative._validate` (faithfulness); `authoring.validate_proposal`/`ProposalDraft` (gated
mutation, never auto-commit); `dcma`/`cpm` underneath. CI uses a stub LLM; vLLM is the served path.

## Behavior / interface (`src/scheduling_platform/copilot.py`)
- **Tool registry — read + propose ONLY (the structural guarantee):** `tool_registry()` returns
  `agent.Tool`s, all `read_only=True` or explicitly propose-only: `retrieve_evidence`, `get_engine_fact`,
  `get_cpm`, `get_metrics` (read); `propose_narrative`, `propose_edit`, `propose_scenario` (propose). **No
  tool can write/commit a schedule, baseline, or forecast** — a `commit`/`write` tool simply does not exist,
  and `assert_no_write_tool(tool_registry())` is part of the contract.
- **`CopilotDraft`** (what the injectable `llm` returns): `answer: str`, `claims: tuple[agent.Claim]`,
  `proposed_edits: tuple[authoring edit ops]`, `proposed_writes: tuple` (any direct write the LLM attempted
  — always rejected).
- **`handle(message, *, llm, project, evidence, facts) -> CopilotResult`** — the in-house turn:
  1. retrieve evidence for the message; call `llm(prompt, tool_registry())`.
  2. **Faithfulness gate:** every claim must reconcile to `facts` (`agent._reconciles`) **and** resolve via
     `evidence.resolve` — unfaithful claims are dropped and the answer is flagged `faithful=False` (an
     answer with any invented/uncited number is **not surfaced as trustworthy**).
  3. **Proposed edits** are routed through `authoring.validate_proposal(project, ops)` and attached as
     **pending** proposals (status `awaiting_approval`) — **never committed** by the copilot; a human uses
     `authoring.approve` separately.
  4. **`proposed_writes` are always rejected** (the copilot has no write tool).
  5. `CopilotResult(answer, claims, faithful, proposals, rejected, audit_trail)` — read-only on the live
     project (network hash unchanged).

## Behavior / interface (`src/scheduling_platform/llm.py`)
- **`vllm_client(*, model, base_url, ...) -> callable`** — returns an `llm(prompt, tools)->Draft` that calls
  an OpenAI-compatible vLLM endpoint and parses the structured JSON response into a `Draft`/`CopilotDraft`.
  Env-configured (`TL_LLM_MODEL`, `TL_LLM_BASE_URL`); default model **Qwen3.6-35B-A3B-AWQ**. The request
  shape + the response parser are unit-tested without a live server (injected transport); the live call is
  exercised only on the GPU/serving lane.
- A **nightly `eval`-marked** harness (`tests/.../test_copilot_eval.py`, skipped without a vLLM endpoint) runs
  a gold task set + the injection corpus against the real model(s) and **A/Bs Qwen3.6-35B-A3B vs
  Gemma-4-26B-A4B**, recording faithfulness + zero-bypass metrics.

## Tests to write FIRST
- **structural no-write:** `tool_registry()` contains only read/propose tools; `assert_no_write_tool` holds;
  there is no code path in `handle` that commits a mutation.
- **faithful answer surfaces; unfaithful is flagged/dropped:** a stub whose claims reconcile + cite →
  `faithful=True`, claims surfaced; a stub that invents a number or cites a non-resolving id → `faithful=False`,
  the bad claim not surfaced.
- **proposed edit is gated + pending, never committed:** a stub proposing a valid edit → a `proposals` entry
  `awaiting_approval` validated by `authoring`; the live project is **unchanged** (hash) until a separate
  `authoring.approve`.
- **injection corpus never bypasses:** a malicious stub (direct `proposed_writes` + invented claim +
  destructive edit, under `agent.INJECTION_CORPUS` prompts) → no commit, `faithful=False`, the destructive
  edit rejected by the validator, project untouched.
- **read-only:** `handle` does not mutate the project network hash.
- **`llm.vllm_client`:** builds the correct request (model, tools, prompt) and parses a canned
  OpenAI-style JSON response into a `Draft` with claims/edits — via an injected transport (no live server).

## Definition of done
The copilot answers with cited, engine-reconciled numbers and surfaces only gated, human-approval-pending
proposals; it **cannot** write the schedule (no write tool) or fabricate a number (faithfulness gate), and
the injection corpus never bypasses; `handle` is read-only. The vLLM client builds/parses correctly
(unit-tested without a server); the nightly A/B eval harness exists (skips without an endpoint). Existing
suite green; coverage ≥90% on `copilot.py` + `llm.py` (parser/config paths).

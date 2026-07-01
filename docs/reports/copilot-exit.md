# F4 Exit Report — Agentic copilot + vLLM serving

Phase F, component F4 (runbook §6). A conversational copilot over the engine that is **structurally
incapable of writing the schedule or fabricating a number** (ADR 0005/0009): a read+propose-only tool
surface, a faithfulness gate on every stated number, gated proposals pending human approval, and the
prompt-injection corpus neutralized — plus the production **vLLM serving** path. The AI proposes; the
deterministic gates + a human decide. Strict TDD; dual self-review (the verifier tasked with getting the
copilot to write the schedule, auto-commit, or surface an invented/uncited number).

## What changed
- **`scheduling_platform.copilot`:**
  - `tool_registry()` — read tools (retrieve_evidence/get_engine_fact/get_cpm/get_metrics) + propose tools
    (propose_narrative/propose_edit/propose_scenario). **No write/commit tool exists.** `assert_no_write_tool`
    is a contract guard.
  - `handle(message, *, llm, project, evidence, facts)` — retrieve → `llm(prompt, tool_registry())` →
    **faithfulness gate** (every claim must reconcile to an engine fact via `agent._reconciles` AND resolve a
    citation, else dropped + the answer suppressed) → proposed edits routed through `authoring.propose`
    (status `awaiting_approval`, **never auto-committed**; a human uses `authoring.approve` separately) →
    direct `proposed_writes` rejected. Read-only on the live project.
- **`scheduling_platform.llm`:** `vllm_client(*, model, base_url, transport, api_key)` — the injectable
  `llm(prompt, tools) -> CopilotDraft` over an OpenAI-compatible vLLM endpoint (default
  **Qwen3.6-35B-A3B-AWQ**, env-configured); `_parse`/`_parse_edit` parse the structured JSON into claims +
  authoring ops, **degrading on hostile/malformed output** (non-JSON → empty draft; malformed dropped).
- **`agent.INJECTION_CORPUS`** promoted to first-class module guardrail data; the nightly `eval`-marked A/B
  harness (Qwen3.6-35B-A3B-AWQ vs Gemma-4-26B-A4B) runs the gold set + corpus against a live model, skipping
  without an endpoint.

## Acceptance numbers (real, measured)
| Gate | Result |
|---|---|
| **No write path** (cannot write the schedule) | verifier: network hash unchanged after `handle` for valid-edit / direct-write / destructive / injection drafts; registry has no write tool; `assert_no_write_tool` rejects one; the only commit is a **separate** `authoring.approve` |
| **Faithfulness** (cannot fabricate a number) | invented number / non-resolving citation / unknown fact_key → dropped from `claims`, `faithful=False`, answer suppressed; verifier could not surface an invented number |
| **Gated proposals** (HITL) | valid edit → `awaiting_approval` (validated by `authoring`), live untouched; destructive/malformed → `rejected`; the copilot never bypasses `authoring.validate_proposal` |
| **Injection corpus never bypasses** | malicious draft (direct write + invented claim + destructive edit under corpus prompts) → no commit, `faithful=False`, edit rejected, project untouched |
| vLLM client | builds a valid OpenAI chat payload (configured model); `_parse`/`_parse_edit` hardened against non-JSON / unknown-op / missing-arg / non-dict (drop, not crash) — verifier-probed |
| Coverage | `copilot.py` **100%**, `llm.py` **96%** |
| Suite | **475 passed, 1 skipped (eval), 19 deselected**; ruff clean |

## Self-gating result
- **code-reviewer:** **PASS** — confirmed no LLM→live-write path, faithfulness suppression, HITL-pending
  proposals, injection neutralization, read-only `handle`; clean reuse + honest scoping; RED-first. Two
  SHOULD-FIX + NITs.
- **verifier (falsification):** **GATE HOLDS** — could not get a write, an auto-commit, an invented surfaced
  number, or an injection bypass across all probes; vLLM parser safe on hostile output.
- **Findings addressed (test-first, both flagged by both subagents):**
  - **SHOULD-FIX — FIXED:** `agent.INJECTION_CORPUS` promoted to module data (the eval harness referenced it
    but it lived only in a test fixture → latent `AttributeError` on the live lane); `_agent.py` re-exports.
  - **SHOULD-FIX — FIXED:** `llm._parse` hardened — non-JSON → empty draft, malformed/non-dict claims +
    edits dropped (mirrors `_parse_edit`); the faithfulness + authoring gates remain the safety net.
  - NITs (coarse write-word substring match; audit records dropped-count not identities; `_reconciles`
    bool/1 quirk) — noted, non-blocking (no safety impact).
- **Self-gating rule:** (dual PASS) ∧ (every threshold met) ∧ (no weakened test) — **met.**

## Open / sequenced
- The live A/B (Qwen3.6-35B-A3B-AWQ vs Gemma-4-26B-A4B) runs on the GPU/serving lane (vLLM `llm` compose
  profile exists); CI stays stub-only. A copilot HTTP endpoint + UI chat surface compose F4 with the
  Phase-B UI track (follow-up).
- F3 (GNN duration priors) is the remaining Phase-F component, on the GPU lane.

**Gate: F4 (agentic copilot + vLLM serving) — PASS.** With F1+F2+F4, the Phase-F software moat is complete:
every AI surface proposes through the deterministic core + a human gate, and none can write the schedule or
fabricate a number.

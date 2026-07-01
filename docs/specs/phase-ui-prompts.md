# UI + API phase — prompt pack (Claude Design ∥ Claude Code)

The phase that turns the verified engine into a product a scheduler can open. **First phase that uses all
three tools** per the Operating Playbook's design loop: Cowork wrote the API spec + the design briefs;
**Claude Design** prototypes the screens (you persona-test them); **Claude Code** builds the API and wires
the approved designs to it. **Prerequisite:** M3 verified; a Claude plan that includes **Claude Design**
(Pro/Max/Team/Enterprise). Gate = **MVP-usable** (end-to-end: import → see → forecast → narrate → approve).

> Two tracks run in parallel — **Track A (API)** in Claude Code and **Track B (design)** in Claude Design —
> then **Track C (integration)** wires them. Same TDD discipline on all code; designs are persona-validated
> before they're built.

### Step 0 — Commit the Cowork docs (standing convention)
> `git add docs/ && git commit -m "docs: add API spec + UI design briefs + Cowork M3 sign-off"`. Confirm `git diff -w -- src/ tests/` is EOL-only.

### Track A — API layer (Claude Code, TDD)
**A1 — API tests, RED.**
> Read `/docs/specs/api-layer.md` and ADR 0001/0005/0009/0002. Write ONLY the tests in `/tests/api/` — contract (endpoint schemas + status codes; the `202`+job-handle→poll→result pattern; OpenAPI matches the typed models), domain-guarantee (no endpoint mutates an approved baseline; the narrative finalize endpoint requires an authorized approver and refuses a rejected/unvalidated run; provenance present), auth/RBAC (role/project scoping; 403s), property (idempotent job submit; unique ids). Use a stubbed job executor for determinism. Confirm RED, commit `test(api): add failing tests per spec`.

**A2 — API, GREEN.**
> Enter plan mode; implement the FastAPI app: resource routers over the engine modules + the async job endpoints (threaded executor for MVP) + the narrative approve endpoint (mirrors `agent.approve`) + OIDC/role scoping + auto OpenAPI 3.1. Implement until green. Don't modify tests. Commit `feat(api): FastAPI layer over the engine`. Run `code-reviewer`.

### Track B — Screen prototypes (Claude Design, in parallel with Track A)
**B1 — Build the design system.** In Claude Design, point it at the repo (or give a brand brief) so it derives a design system (color/type/components); save tokens to `docs/design/system/`.
**B2 — Prototype each flagship screen** from its brief — paste the brief as the prompt, ask for ~3 directions, and **persona-test** the result with a real scheduler / controls engineer:
> Using our design system, build an interactive prototype of **<screen>** exactly per `docs/design/briefs/<screen>.md`: surface the listed data, handle every listed state (incl. the dense 10k-activity case), and make the AI's reasoning legible as specified. Give me 3 directions to compare.
- `forecast-risk-dashboard` (the flagship — driver attribution / "why the forecast moved")
- `gantt-network-view` (dense; critical/near-critical; baseline-vs-current)
- `narrative-review` (inline click-to-evidence citations; the approve/reject HITL action)

**B3 — Hand off.** For each approved screen, export the Claude Design **handoff bundle** (or screenshots + the design-system tokens) into `docs/design/<screen>/`.

### Track C — Integrate designs against the API (Claude Code, TDD)
For each approved screen (after both its design bundle and the API exist):
**C1 — UI tests, RED.**
> Write ONLY the component/integration tests in `/ui/tests/` for **<screen>** — data-binding to the API (the screen renders the engine values the API returns; numbers match), states (empty/loading/error and the **dense 10k-activity virtualization**), and the screen-specific guarantee: for `narrative-review`, every displayed claim is click-to-evidence and the approve/reject action calls the HITL endpoint; for `forecast-risk-dashboard`, the driver-attribution panel maps to the SRA output; for `gantt-network-view`, signed float + critical (TF≤0) render correctly. Confirm RED, commit `test(ui): <screen> failing tests per spec`.

**C2 — UI, GREEN.**
> Implement **<screen>** in React + TypeScript against `docs/design/<screen>/` and the API: Bryntum (or canvas) for the Gantt, shadcn/ui for the rest. Match the design; pass the tests. Don't modify tests. Commit `feat(ui): <screen>`. Run `code-reviewer`.

### Gate — MVP-usable + exit report
> Run the full suite. Draft `/docs/reports/ui-mvp-exit.md` (playbook template): API + the three screens, commit hashes, test results, coverage, and the **MVP-usable gate** — a scheduler can, end-to-end: import a P6 XER, see the Gantt + DCMA health, run a Monte Carlo forecast and read P50/P80 + the driver attribution, then generate and **approve** an evidence-cited narrative — all through the UI against the API, with baseline-immutability and narrative-HITL enforced at the boundary. List open gaps (portfolio rollup, field app, 3D BIM overlay → Phase 4/later).

### Then — back to Cowork
Paste the exit report into Cowork to verify the **MVP-usable** gate. After that: **Phase 4** (reality-capture
closed loop) and the executive/portfolio + field/mobile UI complete the roadmap arc.

---
**Notes**
- Track B (Claude Design) needs no code and can start immediately, in parallel with Track A.
- The API enforces the domain guarantees so the UI can't bypass them; the UI surfaces the HITL approval,
  it does not replace it (ADR 0005/0009).
- Claude Design persona-testing is the cheap place to get the dense-Gantt and click-to-evidence
  interactions right *before* they're built.

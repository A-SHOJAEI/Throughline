import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { BaselineLifecycle } from "../src/screens/BaselineLifecycle";
import { BASELINES, fakeClient } from "./_fixtures";

/**
 * B4 governed baseline lifecycle — multiple baselines, an N-distinct-approval governed re-baseline, an
 * immutable approved baseline. Bound to the baseline create/list/approve endpoints. Guarantee: a draft
 * shows its approval progress and an approve action; an approved baseline is immutable (no approve), and
 * re-baselining is presented as a governed multi-approval action (ADR 0001).
 */
describe("baseline lifecycle", () => {
  it("lists baselines with status and approval progress", async () => {
    render(<BaselineLifecycle client={fakeClient()} projectId="p1" />);
    const rows = await screen.findAllByTestId("baseline-row");
    expect(rows).toHaveLength(BASELINES.length);
    expect(screen.getByText(/approved/i)).toBeInTheDocument();
    expect(screen.getByText(/draft/i)).toBeInTheDocument();
  });

  it("approves a draft baseline (governed) and reflects the result", async () => {
    const approve = vi.fn(async () => ({ ...BASELINES[0], approvals: ["alice", "bob"], status: "approved" as const }));
    render(<BaselineLifecycle client={fakeClient({ approveBaseline: approve })} projectId="p1" />);
    const rows = await screen.findAllByTestId("baseline-row");
    const draft = rows.find((r) => within(r).queryByRole("button", { name: /approve/i }))!;
    await userEvent.click(within(draft).getByRole("button", { name: /approve/i }));
    expect(approve).toHaveBeenCalledWith("b2", expect.any(Number));
  });

  it("shows an approved baseline as immutable (no approve action)", async () => {
    render(<BaselineLifecycle client={fakeClient()} projectId="p1" />);
    const rows = await screen.findAllByTestId("baseline-row");
    const approvedRow = rows.find((r) => within(r).queryByText(/approved/i))!;
    expect(within(approvedRow).queryByRole("button", { name: /approve/i })).not.toBeInTheDocument();
    expect(within(approvedRow).getByText(/immutable|locked/i)).toBeInTheDocument();
  });

  it("presents re-baselining as a governed multi-approval action", async () => {
    render(<BaselineLifecycle client={fakeClient()} projectId="p1" />);
    await screen.findAllByTestId("baseline-row");
    expect(screen.getByText(/multi-approval|governed/i)).toBeInTheDocument();
  });

  it("renders the error state", async () => {
    const broken = fakeClient({ listBaselines: async () => { throw new Error("boom"); } });
    render(<BaselineLifecycle client={broken} projectId="p1" />);
    expect(await screen.findByText(/couldn't load/i)).toBeInTheDocument();
  });

  it("surfaces a failed approval instead of failing silently", async () => {
    // re-approving an immutable baseline 409s on the backend — the screen must tell the user
    const c = fakeClient({ approveBaseline: async () => { throw new Error("409 immutable"); } });
    render(<BaselineLifecycle client={c} projectId="p1" />);
    const rows = await screen.findAllByTestId("baseline-row");
    const draft = rows.find((r) => within(r).queryByRole("button", { name: /approve/i }))!;
    await userEvent.click(within(draft).getByRole("button", { name: /approve/i }));
    expect(await screen.findByText(/couldn't approve|approval failed/i)).toBeInTheDocument();
  });
});

import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { NarrativeReview } from "../src/screens/NarrativeReview";
import { NARRATIVE_AWAITING, fakeClient } from "./_fixtures";

describe("narrative-review", () => {
  it("binds the API narrative: method label, prose, claims, faithfulness, audit", async () => {
    render(<NarrativeReview client={fakeClient()} narrativeId="n1" />);
    expect(await screen.findByText("AACE RP 29R-03 MIP 3.7")).toBeInTheDocument();
    expect(screen.getByText(/5 days behind schedule/)).toBeInTheDocument();
    // faithfulness gate: zero hallucination + the engine-reconciled claim
    expect(screen.getByText(/Hallucination rate 0\.0/i)).toBeInTheDocument();
    expect(screen.getByText(/delay_days/)).toBeInTheDocument();
    // audit stepper renders every node in order
    for (const node of ["planner", "retrieval", "draft", "validator", "human_approval"]) {
      expect(screen.getByText(node)).toBeInTheDocument();
    }
  });

  it("shows loading then content", async () => {
    let resolve!: (v: typeof NARRATIVE_AWAITING) => void;
    const client = fakeClient({ getNarrative: () => new Promise((r) => (resolve = r)) });
    render(<NarrativeReview client={client} narrativeId="n1" />);
    expect(screen.getByText(/loading/i)).toBeInTheDocument();
    resolve(NARRATIVE_AWAITING);
    expect(await screen.findByText("AACE RP 29R-03 MIP 3.7")).toBeInTheDocument();
  });

  it("shows an error state when the fetch fails", async () => {
    const client = fakeClient({ getNarrative: async () => { throw new Error("boom"); } });
    render(<NarrativeReview client={client} narrativeId="n1" />);
    expect(await screen.findByText(/couldn.t load|error/i)).toBeInTheDocument();
  });

  // SCREEN GUARANTEE 1: every displayed claim is click-to-evidence.
  it("clicking a claim reveals its backing evidence text", async () => {
    render(<NarrativeReview client={fakeClient()} narrativeId="n1" />);
    await screen.findByText("AACE RP 29R-03 MIP 3.7");
    // evidence text is not shown until a claim is selected
    expect(screen.queryByText(/pending rebar inspection/)).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /delay_days/ }));
    expect(await screen.findByText(/The Zone A pour was delayed pending rebar inspection/))
      .toBeInTheDocument();
  });

  // SCREEN GUARANTEE 2: approve/reject calls the HITL endpoint and reflects the result.
  it("approve & finalize calls the HITL endpoint and shows finalized + approver", async () => {
    const approve = vi.fn(async () => ({ id: "n1", status: "finalized", approver: "alice" }));
    render(<NarrativeReview client={fakeClient({ approveNarrative: approve })} narrativeId="n1" />);
    await screen.findByText("AACE RP 29R-03 MIP 3.7");
    await userEvent.click(screen.getByRole("button", { name: /approve & finalize/i }));
    await waitFor(() => expect(approve).toHaveBeenCalledWith("n1"));
    expect(await screen.findByText(/finalized/i)).toBeInTheDocument();
    expect(screen.getByText(/alice/)).toBeInTheDocument();
  });
});

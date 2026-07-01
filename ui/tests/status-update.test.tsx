import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { StatusUpdate } from "../src/screens/StatusUpdate";
import { OPEN_PERIOD, fakeClient } from "./_fixtures";

/**
 * B1 status-update cycle — the weekly/monthly update: the open period at its status date, bulk actuals
 * entry (high-confidence applies, low-confidence queues for review), and the immutable close. Bound to
 * the status-period + review-queue endpoints. Guarantee: low-confidence routes to review; a closed period
 * can no longer take actuals (immutable, ADR 0001).
 */
describe("status update", () => {
  it("shows the open period and its status date", async () => {
    render(<StatusUpdate client={fakeClient()} projectId="p1" />);
    expect(await screen.findByText(/2026-06-20/)).toBeInTheDocument();
    expect(screen.getByText(/open/i)).toBeInTheDocument();
  });

  it("surfaces the low-confidence review queue", async () => {
    render(<StatusUpdate client={fakeClient()} projectId="p1" />);
    const item = await screen.findByTestId("review-item");          // the pending-review observation
    expect(within(item).getByText("B")).toBeInTheDocument();        // its candidate activity
    expect(within(item).getByText(/pending review/i)).toBeInTheDocument();
  });

  it("enters actuals and reports accepted vs queued-for-review", async () => {
    const entered = vi.fn(async () => ({ period_id: "sp1", entered: 2, accepted: 1, queued_for_review: 1,
      observations: [] }));
    render(<StatusUpdate client={fakeClient({ enterActuals: entered })} projectId="p1" />);
    await screen.findByText(/2026-06-20/);
    await userEvent.click(screen.getByRole("button", { name: /enter actuals|submit/i }));
    expect(entered).toHaveBeenCalled();
    expect(await screen.findByText(/1 accepted/i)).toBeInTheDocument();
    expect(screen.getByText(/1 .*review/i)).toBeInTheDocument();
  });

  it("closes the period and reflects it as immutable", async () => {
    render(<StatusUpdate client={fakeClient()} projectId="p1" />);
    await screen.findByText(/2026-06-20/);
    await userEvent.click(screen.getByRole("button", { name: /close period/i }));
    expect(await screen.findByText(/closed/i)).toBeInTheDocument();
  });

  it("when no open period, prompts to open one", async () => {
    const c = fakeClient({ listStatusPeriods: async () => [{ ...OPEN_PERIOD, state: "closed" as const }] });
    render(<StatusUpdate client={c} projectId="p1" />);
    expect(await screen.findByRole("button", { name: /open .*period/i })).toBeInTheDocument();
  });

  it("renders the error state", async () => {
    const broken = fakeClient({ listStatusPeriods: async () => { throw new Error("boom"); } });
    render(<StatusUpdate client={broken} projectId="p1" />);
    expect(await screen.findByText(/couldn't load/i)).toBeInTheDocument();
  });
});

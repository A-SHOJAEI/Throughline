import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { BaselineCompare } from "../src/screens/BaselineCompare";
import { COMPARE, COMPARE_IDENTICAL, fakeClient } from "./_fixtures";

/**
 * Baseline-vs-current compare — binds GET /projects/{id}/compare (the serialized cpm.diff). Brief
 * guarantees: every change attributed (what, by how many WORKING days); a summary of N added / removed /
 * shifted / logic; the baseline shown as an immutable read-only reference (ADR 0001); the identical case
 * stated clearly.
 */
describe("baseline compare", () => {
  it("binds the duration / date-shift / logic changes from the diff", async () => {
    render(<BaselineCompare client={fakeClient()} projectId="p1" baselineId="b1" />);
    expect(await screen.findByText(/4 d → 5 d/)).toBeInTheDocument();         // duration A
    expect(screen.getByText(/Finish \+2 wd/)).toBeInTheDocument();            // date shift C, in working days
    expect(screen.getByText(/B → E/)).toBeInTheDocument();                    // logic added
  });

  it("summarises the counts per change type", async () => {
    render(<BaselineCompare client={fakeClient()} projectId="p1" baselineId="b1" />);
    expect(await screen.findByTestId("count-added")).toHaveTextContent("1");
    expect(screen.getByTestId("count-removed")).toHaveTextContent("0");
    expect(screen.getByTestId("count-duration")).toHaveTextContent("1");
    expect(screen.getByTestId("count-shift")).toHaveTextContent("1");
    expect(screen.getByTestId("count-logic")).toHaveTextContent("1");        // 1 relationship added
  });

  it("requests the compare for the given baseline", async () => {
    const calls: [string, string][] = [];
    const c = fakeClient({ getCompare: async (id: string, b: string) => { calls.push([id, b]); return COMPARE; } });
    render(<BaselineCompare client={c} projectId="p1" baselineId="b1" />);
    await screen.findByText(/4 d → 5 d/);
    expect(calls).toEqual([["p1", "b1"]]);
  });

  it("states the identical case clearly (no differences)", async () => {
    const same = fakeClient({ getCompare: async () => COMPARE_IDENTICAL });
    render(<BaselineCompare client={same} projectId="p1" baselineId="b1" />);
    expect(await screen.findByText(/no differences/i)).toBeInTheDocument();
  });

  it("shows the baseline as an immutable read-only reference (ADR 0001)", async () => {
    render(<BaselineCompare client={fakeClient()} projectId="p1" baselineId="b1" />);
    expect(await screen.findByText(/read-only/i)).toBeInTheDocument();
  });

  it("renders the error state", async () => {
    const broken = fakeClient({ getCompare: async () => { throw new Error("boom"); } });
    render(<BaselineCompare client={broken} projectId="p1" baselineId="b1" />);
    expect(await screen.findByText(/couldn't load the comparison/i)).toBeInTheDocument();
  });
});

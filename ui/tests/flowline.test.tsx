import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { FlowlineLBMS } from "../src/screens/FlowlineLBMS";
import { FLOWLINE, fakeClient } from "./_fixtures";

/**
 * LBMS flowline — binds GET /projects/{id}/flowline. Brief guarantees: location on Y / time on X;
 * one flowline per activity where the slope LITERALLY is the production rate; critical lines are
 * highlighted; one zone → a flat line (no fabricated travel). Zones come from the one location model.
 */
function slopeOf(points: [number, number][]): number {
  const [t0, l0] = points[0];
  const [t1, l1] = points[points.length - 1];
  return (l1 - l0) / (t1 - t0);
}

describe("flowline (LBMS)", () => {
  it("renders one flowline per activity and every location on the axis", async () => {
    render(<FlowlineLBMS client={fakeClient()} projectId="p1" />);
    for (const f of FLOWLINE.flowlines) expect(await screen.findByText(f.name)).toBeInTheDocument();
    for (const loc of FLOWLINE.locations) expect(screen.getByText(loc)).toBeInTheDocument();
  });

  it("plots each line so its slope equals the production rate the engine reported", async () => {
    render(<FlowlineLBMS client={fakeClient()} projectId="p1" />);
    for (const f of FLOWLINE.flowlines) {
      const line = await screen.findByTestId(`flowline-${f.id}`);
      const plotted = JSON.parse(line.getAttribute("data-points")!) as [number, number][];
      expect(slopeOf(plotted)).toBeCloseTo(f.production_rate, 6); // slope literally IS the rate
    }
  });

  it("highlights the critical flowline", async () => {
    render(<FlowlineLBMS client={fakeClient()} projectId="p1" />);
    expect(await screen.findByTestId("flowline-A")).toHaveAttribute("data-critical", "true"); // Structure
    expect(screen.getByTestId("flowline-B")).toHaveAttribute("data-critical", "false");
  });

  it("draws a single-zone schedule flat (no fabricated travel, zero rate)", async () => {
    const oneZone = fakeClient({
      getFlowline: async () => ({
        locations: ["L1"],
        flowlines: [{ id: "A", name: "Structure", critical: true, production_rate: 0, points: [[0, 0], [4, 0]] }],
        provenance: {},
      }),
    });
    render(<FlowlineLBMS client={oneZone} projectId="p1" />);
    const line = await screen.findByTestId("flowline-A");
    const plotted = JSON.parse(line.getAttribute("data-points")!) as [number, number][];
    expect(plotted[0][1]).toBe(0);
    expect(plotted[plotted.length - 1][1]).toBe(0); // flat — both ends in the one zone
  });

  it("renders an empty state when no locations are loaded", async () => {
    const empty = fakeClient({ getFlowline: async () => ({ locations: [], flowlines: [], provenance: {} }) });
    render(<FlowlineLBMS client={empty} projectId="p1" />);
    expect(await screen.findByText(/no location-loaded schedule/i)).toBeInTheDocument();
  });

  it("renders the error state", async () => {
    const broken = fakeClient({ getFlowline: async () => { throw new Error("boom"); } });
    render(<FlowlineLBMS client={broken} projectId="p1" />);
    expect(await screen.findByText(/couldn't load the flowline/i)).toBeInTheDocument();
  });

  it("is legible: slope = production rate is explained", async () => {
    render(<FlowlineLBMS client={fakeClient()} projectId="p1" />);
    const legend = await screen.findByTestId("flowline-legend");
    expect(within(legend).getByText(/production rate/i)).toBeInTheDocument();
  });
});

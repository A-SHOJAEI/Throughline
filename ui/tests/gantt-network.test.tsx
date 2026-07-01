import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { GanttNetwork } from "../src/screens/GanttNetwork";
import { CPM, fakeClient } from "./_fixtures";

describe("gantt-network-view", () => {
  it("binds the CPM activities", async () => {
    render(<GanttNetwork client={fakeClient()} projectId="p1" viewportHeight={640} />);
    expect(await screen.findByText("Excavate")).toBeInTheDocument();
    expect(screen.getByText("Pour")).toBeInTheDocument();
  });

  // SCREEN GUARANTEE: signed float + critical (TF<=0) render correctly.
  it("renders signed float with the correct tone, and marks every critical activity", async () => {
    render(<GanttNetwork client={fakeClient()} projectId="p1" viewportHeight={640} />);
    await screen.findByText("Excavate");
    // negative float (D, tf -2) -> negfloat tone; positive (C, +3) -> normal; zero (A/B) -> critical
    expect(screen.getByText("-2 wd").getAttribute("data-tone")).toBe("neg");
    expect(screen.getByText("+3 wd").getAttribute("data-tone")).toBe("pos");
    expect(screen.getAllByText("0 wd")[0].getAttribute("data-tone")).toBe("zero");
    // critical = TF <= 0: A (0), B (0), D (-2) are critical; C (+3) is not
    expect(screen.getAllByTestId("crit-marker")).toHaveLength(3);
  });

  it("shows loading, error, and empty states", async () => {
    const err = fakeClient({ getCpm: async () => { throw new Error("boom"); } });
    render(<GanttNetwork client={err} projectId="p1" viewportHeight={640} />);
    expect(screen.getByText(/loading/i)).toBeInTheDocument();
    expect(await screen.findByText(/couldn.t|error/i)).toBeInTheDocument();

    const empty = fakeClient({ getCpm: async () => ({ ...CPM, activities: [] }) });
    render(<GanttNetwork client={empty} projectId="p2" viewportHeight={640} />);
    expect(await screen.findByText(/no schedule|no activities/i)).toBeInTheDocument();
  });

  it("virtualizes a dense 10k-activity schedule (windowed rows)", async () => {
    const many = {
      ...CPM,
      activities: Array.from({ length: 10000 }, (_, i) => ({
        ...CPM.activities[0], id: `a${i}`, source_code: `A${i}`, name: `Act ${i}`,
      })),
    };
    render(<GanttNetwork client={fakeClient({ getCpm: async () => many })} projectId="p1" viewportHeight={640} />);
    await screen.findByText("Act 0");
    // only a window of rows is in the DOM, not all 10k
    expect(screen.getAllByTestId("gantt-row").length).toBeLessThan(60);
    // but the scroll spacer reserves the full height (rowHeight 38 * 10000)
    expect(screen.getByTestId("gantt-spacer")).toHaveStyle({ height: "380000px" });
  });

  it("switches to the network view (DAG from relationships)", async () => {
    render(<GanttNetwork client={fakeClient()} projectId="p1" viewportHeight={640} />);
    await screen.findByText("Excavate");
    await userEvent.click(screen.getByRole("tab", { name: /network/i }));
    // nodes render in the network view; the FS edges from /relationships are drawn
    expect(await screen.findAllByTestId("network-node")).toHaveLength(CPM.activities.length);
    expect(screen.getAllByTestId("network-edge").length).toBeGreaterThan(0);
  });
});

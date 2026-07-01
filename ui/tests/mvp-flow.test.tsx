import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { ForecastDashboard } from "../src/screens/ForecastDashboard";
import { GanttNetwork } from "../src/screens/GanttNetwork";
import { NarrativeReview } from "../src/screens/NarrativeReview";
import { FORECAST, fakeClient } from "./_fixtures";

/**
 * The MVP flow a scheduler walks, exercised through ONE typed client over the engine-shaped contract:
 * see the schedule (Gantt: critical + signed float) → run the forecast (SRA P80 + drivers) → review +
 * approve the narrative (HITL). The same client/contract the backend e2e proves end-to-end.
 */
describe("MVP flow through the UI", () => {
  const client = fakeClient();

  it("see → forecast: Gantt renders critical/float; the dashboard shows the SRA P80 + top driver", async () => {
    const { unmount } = render(<GanttNetwork client={client} projectId="p1" viewportHeight={640} />);
    expect(await screen.findByText("Excavate")).toBeInTheDocument();
    expect(screen.getByText("-2 wd").getAttribute("data-tone")).toBe("neg");
    expect(screen.getAllByTestId("crit-marker")).toHaveLength(3);
    unmount();

    render(<ForecastDashboard client={client} projectId="p1" />);
    expect(await screen.findByText(FORECAST.percentiles.p80)).toBeInTheDocument();
    expect(screen.getAllByTestId("driver-row")[0]).toHaveTextContent("Late inspection");
  });

  it("narrate → approve: the narrative finalizes through the HITL endpoint", async () => {
    render(<NarrativeReview client={client} narrativeId="n1" />);
    await screen.findByText("AACE RP 29R-03 MIP 3.7");
    await userEvent.click(screen.getByRole("button", { name: /approve & finalize/i }));
    expect(await screen.findByText(/finalized/i)).toBeInTheDocument();
  });
});

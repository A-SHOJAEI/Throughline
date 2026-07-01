import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ForecastDashboard } from "../src/screens/ForecastDashboard";
import { FORECAST, fakeClient } from "./_fixtures";

describe("forecast-risk-dashboard", () => {
  it("binds the SRA percentiles into the metric tiles", async () => {
    render(<ForecastDashboard client={fakeClient()} projectId="p1" />);
    // P50 / P80 / P90 percentile dates from the API forecast result
    expect(await screen.findByText(FORECAST.percentiles.p50)).toBeInTheDocument();
    expect(screen.getByText(FORECAST.percentiles.p80)).toBeInTheDocument();
    expect(screen.getByText(FORECAST.percentiles.p90)).toBeInTheDocument();
    expect(screen.getByText("P80")).toBeInTheDocument();
  });

  it("shows loading then error", async () => {
    const bad = fakeClient({ runForecast: async () => { throw new Error("boom"); } });
    render(<ForecastDashboard client={bad} projectId="p1" />);
    expect(screen.getByText(/running|loading/i)).toBeInTheDocument();
    expect(await screen.findByText(/couldn.t|error/i)).toBeInTheDocument();
  });

  // SCREEN GUARANTEE: the driver-attribution panel maps to the SRA output (sorted desc by score).
  it("renders every SRA driver, sorted by contribution descending", async () => {
    render(<ForecastDashboard client={fakeClient()} projectId="p1" />);
    await screen.findByText(FORECAST.percentiles.p50);
    const rows = screen.getAllByTestId("driver-row");
    expect(rows).toHaveLength(FORECAST.drivers.length);
    // sorted desc by score: D (0.74) > A (0.61) > B (0.30)
    expect(rows[0]).toHaveTextContent("Late inspection");
    expect(rows[2]).toHaveTextContent("Pour");
    // every driver + its criticality is shown
    for (const d of FORECAST.drivers) {
      expect(screen.getByText(d.name)).toBeInTheDocument();
    }
    expect(screen.getByText("CI 0.91")).toBeInTheDocument(); // D's criticality
  });
});

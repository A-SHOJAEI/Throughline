import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ForecastDashboard } from "../src/screens/ForecastDashboard";
import { FORECAST, METRICS, fakeClient } from "./_fixtures";

describe("forecast dashboard — real SPI(t) tile (EVM / Earned Schedule)", () => {
  it("binds the real SPI(t) from /metrics in the 4th tile (no stand-in)", async () => {
    render(<ForecastDashboard client={fakeClient()} projectId="p1" />);
    await screen.findByText(FORECAST.percentiles.p50);
    expect(await screen.findByText("SPI(t)")).toBeInTheDocument();
    expect(screen.getByText(METRICS.spi_t.toFixed(2))).toBeInTheDocument();   // 0.86
  });

  it("shows the late-finish ES advantage honestly (SV(t) < 0 while cost SV ≈ 0)", async () => {
    const late = fakeClient({
      getMetrics: async () => ({ ...METRICS, sv: 0, spi: 1.0, sv_t: -2, spi_t: 0.9 }),
    });
    render(<ForecastDashboard client={late} projectId="p1" />);
    await screen.findByText(FORECAST.percentiles.p50);
    expect(await screen.findByText("SPI(t)")).toBeInTheDocument();
    // the schedule is late (SV(t) < 0) even though cost is on track
    expect(screen.getByText(/SV\(t\) -2 wd/)).toBeInTheDocument();
  });
});

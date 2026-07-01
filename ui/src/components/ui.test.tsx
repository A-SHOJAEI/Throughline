import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { CriticalityChip, MetricTile, heatColor } from "./ui";

describe("primitives", () => {
  it("heatColor maps criticality 0..1 cool→warm", () => {
    expect(heatColor(0)).toBe("#eef2f6");
    expect(heatColor(1)).toBe("#b3271f");
    // monotonic-ish: a higher CI is never a cooler (earlier) stop
    const stops = ["#eef2f6", "#cfe0d9", "#e8dcb0", "#e6b15e", "#d9722f", "#b3271f"];
    expect(stops.indexOf(heatColor(0.9))).toBeGreaterThan(stops.indexOf(heatColor(0.1)));
  });

  it("MetricTile renders its value", () => {
    render(<MetricTile label="P80" value="14 Aug 2026" sub="+9 wd" />);
    expect(screen.getByText("14 Aug 2026")).toBeInTheDocument();
    expect(screen.getByText("P80")).toBeInTheDocument();
  });

  it("CriticalityChip shows the index to 2 dp", () => {
    render(<CriticalityChip ci={0.74} />);
    expect(screen.getByText("CI 0.74")).toBeInTheDocument();
  });
});

import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { Optioneering } from "../src/screens/Optioneering";
import { SCENARIO, fakeClient } from "./_fixtures";

/**
 * B3 optioneering / what-if — run a scenario, compare the non-dominated time/cost/peak-resource options,
 * promote one to a forecast (never a baseline, ADR 0001). Bound to the scenario job + promote endpoints.
 * Guarantee: options shown are the engine's non-dominated frontier (tagged scenario); promote calls the
 * endpoint and yields a FORECAST.
 */
describe("optioneering / what-if", () => {
  it("runs a what-if and lists the non-dominated frontier (time/cost/peak)", async () => {
    render(<Optioneering client={fakeClient()} projectId="p1" />);
    await userEvent.click(await screen.findByRole("button", { name: /run|what-if|optioneer/i }));
    const rows = await screen.findAllByTestId("option-row");
    expect(rows).toHaveLength(SCENARIO.options.length);
    // each option's time/cost/peak is bound from the engine frontier (assert within a row to avoid
    // cross-row value collisions). Row for the all-crashed option: time 16, cost 36, peak 2.
    const fastest = rows.find((r) => within(r).queryByText("16"))!;
    expect(fastest).toBeTruthy();
    expect(within(fastest).getByText("36")).toBeInTheDocument();   // its cost
    expect(within(fastest).getByText("2")).toBeInTheDocument();    // its peak resource
  });

  it("promotes a chosen option to a forecast (never a baseline)", async () => {
    const promote = vi.fn(async () => ({ id: "f1", artifact: "forecast" as const, origin: "scenario",
      status: "draft", option: SCENARIO.options[0] }));
    render(<Optioneering client={fakeClient({ promoteScenario: promote })} projectId="p1" />);
    await userEvent.click(await screen.findByRole("button", { name: /run|what-if|optioneer/i }));
    const rows = await screen.findAllByTestId("option-row");
    await userEvent.click(within(rows[0]).getByRole("button", { name: /promote/i }));
    expect(promote).toHaveBeenCalledWith("p1", "j-scn", 0);
    expect(await screen.findByTestId("promoted-forecast")).toHaveTextContent(/forecast/i);
  });

  it("labels every option as a scenario artifact (never a baseline)", async () => {
    render(<Optioneering client={fakeClient()} projectId="p1" />);
    await userEvent.click(await screen.findByRole("button", { name: /run|what-if|optioneer/i }));
    const rows = await screen.findAllByTestId("option-row");
    // each option row carries the engine's artifact tag = "scenario", never "baseline"
    for (const row of rows) {
      expect(within(row).getByText(/^scenario$/i)).toBeInTheDocument();
      expect(within(row).queryByText(/^baseline$/i)).not.toBeInTheDocument();
    }
  });

  it("renders the error state", async () => {
    const broken = fakeClient({ runScenario: async () => { throw new Error("boom"); } });
    render(<Optioneering client={broken} projectId="p1" />);
    await userEvent.click(await screen.findByRole("button", { name: /run|what-if|optioneer/i }));
    expect(await screen.findByText(/couldn't run|failed/i)).toBeInTheDocument();
  });
});

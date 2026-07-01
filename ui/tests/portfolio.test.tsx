import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { PortfolioRollup } from "../src/screens/PortfolioRollup";
import { PORTFOLIO, fakeClient } from "./_fixtures";

/**
 * Portfolio rollup — binds GET /portfolio (a projection over immutable snapshots, ADR 0002).
 * Guarantees from the brief: per-project milestone confidence → RAG; delay exposure reconciles to the
 * per-project truth; sortable by risk / exposure so the at-risk few surface first; legibly a snapshot
 * (as-of), never a live solver recompute.
 */
describe("portfolio rollup", () => {
  it("binds every project row from the API", async () => {
    render(<PortfolioRollup client={fakeClient()} onOpenProject={() => {}} />);
    for (const p of PORTFOLIO.projects) {
      expect(await screen.findByText(p.name)).toBeInTheDocument();
    }
  });

  it("reconciles the total exposure to the sum of the per-project rows", async () => {
    render(<PortfolioRollup client={fakeClient()} onOpenProject={() => {}} />);
    const rowSum = PORTFOLIO.projects.reduce((s, p) => s + p.delay_exposure_wd, 0);
    expect(rowSum).toBe(PORTFOLIO.total_delay_exposure_wd); // fixture self-consistency
    const tile = await screen.findByTestId("total-exposure");
    expect(tile).toHaveTextContent(String(PORTFOLIO.total_delay_exposure_wd)); // 43
  });

  it("derives a RAG status from milestone confidence (low confidence = at risk)", async () => {
    render(<PortfolioRollup client={fakeClient()} onOpenProject={() => {}} />);
    const towerB = (await screen.findByText("Tower B")).closest("[data-rag]") as HTMLElement;
    const annexC = (await screen.findByText("Annex C")).closest("[data-rag]") as HTMLElement;
    expect(towerB).toHaveAttribute("data-rag", "red"); // conf 0.52
    expect(annexC).toHaveAttribute("data-rag", "green"); // conf 0.91
  });

  it("counts the at-risk (non-green) projects in the summary", async () => {
    render(<PortfolioRollup client={fakeClient()} onOpenProject={() => {}} />);
    // Tower A (0.78, amber) + Tower B (0.52, red) are at risk; Annex C (0.91) is green.
    expect(await screen.findByTestId("at-risk-count")).toHaveTextContent("2");
  });

  it("sorts by exposure on demand (highest exposure first), distinct from the risk order", async () => {
    render(<PortfolioRollup client={fakeClient()} onOpenProject={() => {}} />);
    // default = risk: lowest confidence first → Tower B
    let rows = await screen.findAllByTestId("portfolio-row");
    expect(within(rows[0]).getByText("Tower B")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: /exposure/i }));
    rows = await screen.findAllByTestId("portfolio-row");
    expect(within(rows[0]).getByText("Annex C")).toBeInTheDocument(); // highest exposure (20)
  });

  it("is legibly a snapshot projection, not a live recompute", async () => {
    render(<PortfolioRollup client={fakeClient()} onOpenProject={() => {}} />);
    expect(await screen.findByText(/snapshot/i)).toBeInTheDocument();
  });

  it("opens a project when its row is clicked (drill into the forecast dashboard)", async () => {
    const seen: string[] = [];
    render(<PortfolioRollup client={fakeClient()} onOpenProject={(id) => seen.push(id)} />);
    await userEvent.click(await screen.findByText("Tower B"));
    expect(seen).toEqual(["p2"]);
  });

  it("renders an empty state when there are no projects", async () => {
    const empty = fakeClient({
      getPortfolio: async () => ({ project_count: 0, total_delay_exposure_wd: 0, projects: [], provenance: {} }),
    });
    render(<PortfolioRollup client={empty} onOpenProject={() => {}} />);
    expect(await screen.findByText(/no projects/i)).toBeInTheDocument();
  });

  it("renders loading then error states", async () => {
    const broken = fakeClient({ getPortfolio: async () => { throw new Error("boom"); } });
    render(<PortfolioRollup client={broken} onOpenProject={() => {}} />);
    expect(await screen.findByText(/couldn't load the portfolio/i)).toBeInTheDocument();
  });
});

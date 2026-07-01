import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { ReportPackage } from "../src/screens/ReportPackage";
import { fakeClient } from "./_fixtures";

/**
 * Report package — surfaces the B2 report engine: download DCMA / look-ahead / narrative reports as
 * PDF/DOCX/XLSX via the typed client (GET /projects/{id}/reports/{kind}). Guarantee: each format button
 * calls downloadReport with the right (kind, format) args; failures are surfaced, not silent.
 */
describe("report package", () => {
  it("lists reports with format download buttons", async () => {
    render(<ReportPackage client={fakeClient()} projectId="p1" />);
    expect(screen.getByTestId("report-dcma")).toBeInTheDocument();
    expect(screen.getByTestId("report-lookahead")).toBeInTheDocument();
  });

  it("downloads the DCMA report as the chosen format", async () => {
    const calls: unknown[][] = [];
    const c = fakeClient({ downloadReport: async (...a: unknown[]) => { calls.push(a); return new Blob(["x"]); } });
    render(<ReportPackage client={c} projectId="p1" />);
    await userEvent.click(within(screen.getByTestId("report-dcma")).getByRole("button", { name: /pdf/i }));
    expect(calls[0][0]).toBe("p1");
    expect(calls[0][1]).toBe("dcma");
    expect(calls[0][2]).toBe("pdf");
  });

  it("downloads the look-ahead with the selected window as xlsx", async () => {
    const calls: unknown[][] = [];
    const c = fakeClient({ downloadReport: async (...a: unknown[]) => { calls.push(a); return new Blob(["x"]); } });
    render(<ReportPackage client={c} projectId="p1" />);
    await userEvent.click(within(screen.getByTestId("report-lookahead")).getByRole("button", { name: /xlsx/i }));
    expect(calls[0][1]).toBe("lookahead");
    expect(calls[0][2]).toBe("xlsx");
    expect((calls[0][3] as { weeks?: number }).weeks).toBeGreaterThan(0);
  });

  it("surfaces a failed download instead of failing silently", async () => {
    const c = fakeClient({ downloadReport: async () => { throw new Error("403"); } });
    render(<ReportPackage client={c} projectId="p1" />);
    await userEvent.click(within(screen.getByTestId("report-dcma")).getByRole("button", { name: /pdf/i }));
    expect(await screen.findByText(/couldn't|failed/i)).toBeInTheDocument();
  });
});

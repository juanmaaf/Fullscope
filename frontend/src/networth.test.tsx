import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { NetWorth, StepChart, incompleteRuns, owed, type Point } from "./networth";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const summary = {
  date: "2026-01-31",
  currency: "EUR",
  net_worth: "1160.00",
  assets: "1460.00",
  liabilities: "300.00",
  incomplete: [] as string[],
  lines: [
    {
      account_id: 2,
      name: "Brokerage",
      kind: "asset",
      currency: "USD",
      balance_date: "2026-01-15",
      balance: "500.00",
      rate: "0.92",
      rate_date: "2026-01-01",
      value: "460.00",
    },
  ],
};

function stub(body: unknown) {
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) =>
      Promise.resolve(new Response(JSON.stringify(path.includes("history") ? [] : body))),
    ),
  );
}

test("shows the figures from the API and how each line was produced", async () => {
  stub(summary);
  render(<NetWorth />);
  expect((await screen.findByRole("heading")).textContent).toBe("Net worth: €1,160.00");
  expect(screen.getByText("$500.00 on Jan 15, 2026")).toBeTruthy();
  expect(screen.getByText("× 0.92 (rate of Jan 1, 2026)")).toBeTruthy();
  expect(screen.getByText("€460.00")).toBeTruthy();
});

test("a liability line shows as a negative amount, and the totals are formatted", async () => {
  const loan = { ...summary.lines[0], account_id: 3, name: "Loan", kind: "liability", currency: "EUR", balance: "300.00", rate: null, rate_date: null, value: "300.00" };
  stub({ ...summary, lines: [loan] });
  render(<NetWorth />);
  expect(await screen.findByText("-€300.00")).toBeTruthy();
  expect(screen.getByText("Assets €1,460.00 · Liabilities €300.00 · on Jan 31, 2026")).toBeTruthy();
});

test("warns which rates are missing", async () => {
  stub({ ...summary, incomplete: ["USD"] });
  render(<NetWorth />);
  expect((await screen.findByRole("alert")).textContent).toContain("no exchange rate for USD");
});

test("draws one step per point", () => {
  render(
    <StepChart
      points={[
        { date: "2026-01-31", net_worth: "1000.00", incomplete: false },
        { date: "2026-02-28", net_worth: "1200.00", incomplete: false },
      ]}
    />,
  );
  const path = screen.getByRole("img").querySelector("path")!;
  // Starts at 1000 (below the top), steps right to the last date, then up to 1200 (the top).
  const [start, ...steps] = path.getAttribute("d")!.split(" H ");
  expect(Number(start.split(" ")[2])).toBeCloseTo(160 - (1000 / 1200) * 160);
  expect(steps).toEqual(["600 V 0", "600"]);
});

test("says so when there is nothing to draw", () => {
  render(<StepChart points={[]} />);
  expect(screen.getByText("No balances yet.")).toBeTruthy();
});

test("a single point draws a flat line across", () => {
  render(<StepChart points={[{ date: "2026-01-31", net_worth: "1000.00", incomplete: false }]} />);
  expect(screen.getByRole("img").querySelector("path")!.getAttribute("d")).toBe("M 0 0 H 600");
});

test("names the dates where the chart is incomplete", () => {
  render(
    <StepChart
      points={[
        { date: "2025-06-01", net_worth: "0.00", incomplete: true },
        { date: "2025-09-01", net_worth: "0.00", incomplete: true },
        { date: "2026-06-01", net_worth: "92.00", incomplete: false },
      ]}
    />,
  );
  expect(screen.getByText(/Incomplete from Jun 1, 2025 until Jun 1, 2026:/)).toBeTruthy();
});

test("each incomplete stretch ends at the next complete point", () => {
  const point = (date: string, incomplete: boolean): Point => ({ date, net_worth: "0.00", incomplete });
  expect(incompleteRuns([point("2026-01-01", false)])).toEqual([]);
  expect(
    incompleteRuns([
      point("2026-01-01", true),
      point("2026-02-01", false),
      point("2026-03-01", true),
      point("2026-04-01", true),
    ]),
  ).toEqual([{ from: "2026-01-01", until: "2026-02-01" }, { from: "2026-03-01" }]);
});

test("a liability shows the opposite sign, once", () => {
  expect(owed("300.00")).toBe("-300.00");
  expect(owed("-50.00")).toBe("50.00");
  expect(owed("0.00")).toBe("0.00");
});

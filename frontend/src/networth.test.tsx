import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import { Breakdown, NetWorthHero, StepChart, owed, type Summary } from "./networth";

afterEach(cleanup);

const brokerage = {
  account_id: 2,
  name: "Brokerage",
  kind: "asset" as const,
  currency: "USD",
  balance_date: "2026-01-15",
  balance: "500.00",
  rate: "0.92",
  rate_date: "2026-01-01",
  value: "460.00",
};

const summary: Summary = {
  date: "2026-01-31",
  currency: "EUR",
  net_worth: "1160.00",
  assets: "1460.00",
  liabilities: "300.00",
  incomplete: [],
  lines: [brokerage],
};

test("the hero names the date and shows the figure with the totals behind it", () => {
  render(<NetWorthHero summary={summary} />);
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Net worth on Jan 31, 2026");
  expect(screen.getByText("€1,160.00")).toBeTruthy();
  expect(screen.getByText("Assets €1,460.00 minus liabilities €300.00")).toBeTruthy();
  expect(screen.queryByRole("alert")).toBeNull();
});

test("a missing rate is named once, with its currency and date", () => {
  render(<NetWorthHero summary={{ ...summary, incomplete: ["USD"] }} />);
  expect(screen.getAllByRole("alert")).toHaveLength(1);
  expect(screen.getByRole("alert").textContent).toContain("no exchange rate for USD on or before Jan 31, 2026");
});

test("the breakdown shows how each line was produced", () => {
  render(<Breakdown summary={summary} />);
  expect(screen.getAllByRole("columnheader").map((th) => th.textContent)).toEqual(["Account", "Balance", "Rate", "In EUR"]);
  const row = screen.getAllByRole("row")[1];
  expect(within(row).getAllByRole("cell").map((td) => td.textContent)).toEqual([
    "Brokerage",
    "$500.00 on Jan 15, 2026",
    "× 0.92 (rate of Jan 1, 2026)",
    "€460.00",
  ]);
});

test("a liability line shows a negative amount; a line without a rate says so", () => {
  const loan = { ...brokerage, account_id: 3, name: "Loan", kind: "liability" as const, currency: "EUR", balance: "300.00", rate: null, rate_date: null, value: "300.00" };
  const noRate = { ...brokerage, account_id: 4, name: "Swiss", currency: "CHF", rate: null, rate_date: null, value: null };
  render(<Breakdown summary={{ ...summary, lines: [loan, noRate] }} />);
  expect(screen.getByText("-€300.00")).toBeTruthy();
  expect(screen.getByText("no rate")).toBeTruthy();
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

test("a single point draws a flat line across", () => {
  render(<StepChart points={[{ date: "2026-01-31", net_worth: "1000.00", incomplete: false }]} />);
  expect(screen.getByRole("img").querySelector("path")!.getAttribute("d")).toBe("M 0 0 H 600");
});

test("a liability shows the opposite sign, once", () => {
  expect(owed("300.00")).toBe("-300.00");
  expect(owed("-50.00")).toBe("50.00");
  expect(owed("0.00")).toBe("0.00");
});

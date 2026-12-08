import { cleanup, render, screen, within } from "@testing-library/react";
import es from "./locales/es.json";
import { afterEach, expect, test, vi } from "vitest";
import { Breakdown, ChartTooltip, NetWorthChart, NetWorthHero, amountTick, chartDomain, chartSummary, dateTick, owed, type Point, type Summary } from "./networth";

afterEach(cleanup);

const brokerage = {
  account_id: 2,
  name: "Brokerage",
  kind: "asset" as const,
  currency: "USD",
  balance_date: "2026-01-15",
  balance: "500.00",
  postings: "0.00",
  postings_count: 0,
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

test("a line counts the entries after its balance, or says there is no balance yet", () => {
  const withEntries = { ...brokerage, postings: "-45.00", postings_count: 2 };
  const entriesOnly = { ...brokerage, account_id: 5, name: "Wallet", balance: null, balance_date: null, postings: "20.00", postings_count: 1 };
  render(<Breakdown summary={{ ...summary, lines: [withEntries, entriesOnly] }} />);
  const [, first, second] = screen.getAllByRole("row");
  expect(within(first).getAllByRole("cell")[1].textContent).toBe("$500.00 on Jan 15, 2026" + "-$45.00 from 2 entries since then");
  expect(within(second).getAllByRole("cell")[1].textContent).toBe("No balance yet: +$20.00 from 1 entry");
});

const DAY = 24 * 60 * 60 * 1000;
const points: Point[] = [
  { date: "2026-01-31", net_worth: "1000.00", incomplete: false, started: [] },
  { date: "2026-02-28", net_worth: "-250.50", incomplete: true, started: ["Savings", "Wallet"] },
  { date: "2026-12-31", net_worth: "1200.00", incomplete: false, started: [] },
];

test("the X axis ends after the last date, by 5% of the span", () => {
  const [from, to] = chartDomain(points);
  expect(from).toBe(Date.UTC(2026, 0, 31));
  expect(to).toBe(Date.UTC(2026, 11, 31) + (Date.UTC(2026, 11, 31) - Date.UTC(2026, 0, 31)) * 0.05);
});

test("a single point gets 3 days on each side, so it sits off the axes", () => {
  const [from, to] = chartDomain([points[0]]);
  expect([from, to]).toEqual([Date.UTC(2026, 0, 28), Date.UTC(2026, 1, 3)]);
});

test("date ticks show month and year, or day and month for short spans, per language", () => {
  const day = Date.UTC(2026, 2, 15);
  expect(dateTick(day, 365 * DAY, "en")).toBe("Mar 2026");
  expect(dateTick(day, 30 * DAY, "en")).toBe("Mar 15");
  expect(dateTick(day, 30 * DAY, "es")).toBe("15 mar");
});

test("amount ticks are compact, in the base currency, per language", () => {
  expect(amountTick(125000, "EUR", "en")).toBe("€125K");
  expect(amountTick(1050000, "EUR", "en")).toBe("€1.05M");
  expect(amountTick(125000, "EUR", "es")).toBe("125\u00a0mil\u00a0€");
});

test("the text alternative gives first, last, highest and lowest from the API's figures", () => {
  expect(chartSummary(points, "EUR")).toBe(
    "From Jan 31, 2026 to Dec 31, 2026, net worth went from €1,000.00 to €1,200.00. " +
      "Highest €1,200.00 on Dec 31, 2026, lowest -€250.50 on Feb 28, 2026.",
  );
});

test("the text alternative of a single point", () => {
  expect(chartSummary([points[0]], "EUR")).toBe("Net worth on Jan 31, 2026: €1,000.00.");
});

test("the tooltip shows the point's date and figure, and says when it's incomplete", () => {
  const row = (point: Point) => [{ payload: { time: 0, value: 0, point } }];
  const { rerender } = render(<ChartTooltip active payload={row(points[0])} currency="EUR" />);
  expect(screen.getByText("Jan 31, 2026")).toBeTruthy();
  expect(screen.getByText("€1,000.00")).toBeTruthy();
  expect(screen.queryByText(/Incomplete/)).toBeNull();
  rerender(<ChartTooltip active payload={row(points[1])} currency="EUR" />);
  expect(screen.getByText("-€250.50")).toBeTruthy();
  expect(screen.getByText("Incomplete: an exchange rate is missing")).toBeTruthy();
});

test("the tooltip names each new account, and has no line without any", () => {
  const row = (point: Point) => [{ payload: { time: 0, value: 0, point } }];
  const { rerender } = render(<ChartTooltip active payload={row(points[0])} currency="EUR" />);
  expect(screen.queryByText(/New account/)).toBeNull();
  rerender(<ChartTooltip active payload={row(points[1])} currency="EUR" />);
  expect(screen.getByText("New account: Savings")).toBeTruthy();
  expect(screen.getByText("New account: Wallet")).toBeTruthy();
});

test("only points with new accounts get a dot", async () => {
  const { container } = render(<NetWorthChart points={points} currency="EUR" />);
  await vi.waitFor(() => expect(container.querySelector(".recharts-line-curve")).toBeTruthy());
  expect(container.querySelectorAll(".recharts-line-dots circle")).toHaveLength(1);
});

test("the tooltip text exists in Spanish", () => {
  expect(es.netWorth.newAccount).toBe("Cuenta nueva: {{name}}");
});

test("the chart draws a step line with the text alternative beside it", async () => {
  // jsdom has no ResizeObserver: the chart keeps its initial 600 by 240 size.
  const { container } = render(<NetWorthChart points={points} currency="EUR" />);
  await vi.waitFor(() => expect(container.querySelector(".recharts-line-curve")).toBeTruthy());
  expect(container.querySelector("figcaption")!.textContent).toBe(chartSummary(points, "EUR"));
});

test("no points, no chart", () => {
  const { container } = render(<NetWorthChart points={[]} currency="EUR" />);
  expect(container.innerHTML).toBe("");
});

test("a liability shows the opposite sign, once", () => {
  expect(owed("300.00")).toBe("-300.00");
  expect(owed("-50.00")).toBe("50.00");
  expect(owed("0.00")).toBe("0.00");
});

test("money in transit is its own line, named here", () => {
  const transit = { ...brokerage, account_id: null, name: null, currency: "EUR", balance: null, balance_date: null, postings: "50.00", postings_count: 1, rate: null, rate_date: null, value: "50.00" };
  render(<Breakdown summary={{ ...summary, lines: [brokerage, transit] }} />);
  const cells = within(screen.getAllByRole("row")[2]).getAllByRole("cell").map((td) => td.textContent);
  expect(cells).toEqual(["Money in transit", "+€50.00 from 1 entry", "", "€50.00"]);
});

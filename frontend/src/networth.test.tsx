import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { NetWorth, StepChart } from "./networth";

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

function stub(body: typeof summary) {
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
  expect((await screen.findByRole("heading")).textContent).toBe("Net worth: 1160.00 EUR");
  expect(screen.getByText("500.00 USD on 2026-01-15")).toBeTruthy();
  expect(screen.getByText("× 0.92 (rate of 2026-01-01)")).toBeTruthy();
  expect(screen.getByText("460.00 EUR")).toBeTruthy();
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
  const [start, step] = path.getAttribute("d")!.split(" H ");
  expect(Number(start.split(" ")[2])).toBeCloseTo(160 - (1000 / 1200) * 160);
  expect(step).toBe("600 V 0");
});

test("says so when there is nothing to draw", () => {
  render(<StepChart points={[]} />);
  expect(screen.getByText("No balances yet.")).toBeTruthy();
});

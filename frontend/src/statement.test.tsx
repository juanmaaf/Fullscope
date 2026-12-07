import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter, Outlet, Route, Routes } from "react-router";
import { afterEach, expect, test, vi } from "vitest";
import { StatementPage } from "./statement";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

const march = {
  month: "2026-03",
  currency: "EUR",
  income: [
    {
      code: "705",
      total: "2000.00",
      rows: [{ entry_id: 7, date: "2026-03-01", note: null, account_id: 1, category_id: 10, currency: "EUR", amount: "2000.00", rate: null, base_amount: "2000.00" }],
    },
  ],
  expenses: [
    {
      code: "602",
      total: "153.05",
      rows: [
        { entry_id: 8, date: "2026-03-05", note: "Market", account_id: 1, category_id: 11, currency: "EUR", amount: "150.00", rate: null, base_amount: "150.00" },
        { entry_id: 9, date: "2026-03-06", note: null, account_id: 2, category_id: 11, currency: "USD", amount: "3.33", rate: "0.915", base_amount: "3.05" },
      ],
    },
    {
      code: "629.EF",
      total: "90.00",
      rows: [{ entry_id: null, date: "2026-03-31", note: null, account_id: 3, category_id: null, currency: "EUR", amount: "90.00", rate: null, base_amount: "90.00" }],
    },
  ],
  total_income: "2000.00",
  total_expenses: "243.05",
  result: "1756.95",
  missing: [{ currency: "JPY", date: "2026-03-10" }],
};
const empty = { ...march, month: "2026-02", income: [], expenses: [], total_income: "0.00", total_expenses: "0.00", result: "0.00", missing: [] };
const accounts = [
  { id: 1, name: "Bank" },
  { id: 2, name: "Dollars" },
  { id: 3, name: "Wallet" },
];
const categories = [
  { id: 10, default_key: null, name: "Pay", parent_code: "705", hidden: false, posting_count: 1 },
  { id: 11, default_key: null, name: "Food", parent_code: "602", hidden: false, posting_count: 2 },
];

function stub() {
  const fetchMock = vi.fn((path: string) => {
    const body = path.startsWith("/api/accounts") ? accounts : path.startsWith("/api/categories") ? categories : path.endsWith("2026-02") ? empty : march;
    return Promise.resolve(new Response(JSON.stringify(body)));
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

// The layout passes the base currency down; null: not chosen yet.
function renderAt(path: string, base: string | null = "EUR") {
  render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route element={<Outlet context={base ?? undefined} />}>
          <Route path="statement" element={<StatementPage />} />
        </Route>
      </Routes>
    </MemoryRouter>,
  );
}

test("a month leads with what was saved, then income and expenses by line", async () => {
  stub();
  renderAt("/statement?month=2026-03");
  expect(await screen.findByText("Saved €1,756.95")).toBeTruthy();
  expect(screen.getByText("Income €2,000.00, expenses €243.05.")).toBeTruthy();
  const expenses = screen.getByRole("heading", { name: "Expenses" }).closest("section")!;
  expect(within(expenses).getByText("Purchases")).toBeTruthy();
  expect(within(expenses).getByText("€153.05")).toBeTruthy();
  expect(within(expenses).getAllByText("Cash spending")).toHaveLength(2); // the line and its row
  expect(within(expenses).getByText("Total expenses").nextSibling?.textContent).toBe("€243.05");
});

test("a line's rows show the note or category, the account, and a foreign amount beside its translation", async () => {
  stub();
  renderAt("/statement?month=2026-03");
  const line = (await screen.findByText("Purchases")).closest("details")!;
  const [first, second] = within(line).getAllByRole("row");
  expect(within(first).getByRole("link", { name: "Market" }).getAttribute("href")).toBe("/journal/8");
  expect(within(first).getByText("Bank")).toBeTruthy();
  expect(within(second).getByRole("link", { name: "Food" })).toBeTruthy();
  expect(within(second).getByText("$3.33")).toBeTruthy();
  expect(within(second).getByText("€3.05")).toBeTruthy();
  const cash = screen.getAllByText("Cash spending")[0].closest("details")!;
  expect(within(cash).queryByRole("link")).toBeNull(); // worked out from the counts, no entry
  expect(within(cash).getByText("Wallet")).toBeTruthy();
});

test("amounts with no rate are named, with the way to add one", async () => {
  stub();
  renderAt("/statement?month=2026-03");
  expect(await screen.findByText(/Left out, no exchange rate yet: JPY Mar 10, 2026\./)).toBeTruthy();
  expect(screen.getByRole("link", { name: "Exchange rates" }).getAttribute("href")).toBe("/rates");
});

test("it starts on the last month that has ended, and moves a month at a time", async () => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-03-15T12:00:00"));
  const fetchMock = stub();
  renderAt("/statement");
  expect(await screen.findByRole("heading", { name: "February 2026" })).toBeTruthy();
  expect(await screen.findByText("No income or expenses in February 2026.")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Next month" }));
  expect(await screen.findByRole("heading", { name: "March 2026" })).toBeTruthy();
  expect(fetchMock).toHaveBeenCalledWith("/api/statement?month=2026-03");
});

test("spending more than came in says so in words", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) => Promise.resolve(new Response(JSON.stringify(path.startsWith("/api/statement") ? { ...march, result: "-12.50" } : [])))),
  );
  renderAt("/statement?month=2026-03");
  expect(await screen.findByText("Spent €12.50 more than came in")).toBeTruthy();
});

test("a system line's rows carry the line's own name", async () => {
  const tax = { code: "6300", total: "300.00", rows: [{ ...march.expenses[1].rows[0], entry_id: 12, account_id: 1 }] };
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) => Promise.resolve(new Response(JSON.stringify(path.startsWith("/api/statement") ? { ...march, expenses: [tax] } : accounts)))),
  );
  renderAt("/statement?month=2026-03");
  const [summary] = await screen.findAllByText("Income tax withheld");
  const line = summary.closest("details")!;
  expect(within(line).getByRole("link", { name: "Income tax withheld" })).toBeTruthy();
});

test("without a base currency it asks nothing yet", () => {
  const fetchMock = stub();
  renderAt("/statement?month=2026-03", null);
  expect(fetchMock).not.toHaveBeenCalledWith("/api/statement?month=2026-03");
});

test("a vehicle's depreciation is a line of its own", async () => {
  const depreciation = { code: "681", total: "600.00", rows: [{ ...march.expenses[1].rows[0], account_id: 3 }] };
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) => Promise.resolve(new Response(JSON.stringify(path.startsWith("/api/statement") ? { ...march, expenses: [depreciation] } : accounts)))),
  );
  renderAt("/statement?month=2026-03");
  expect((await screen.findAllByText("Vehicle depreciation")).length).toBe(2); // the line and its row
});

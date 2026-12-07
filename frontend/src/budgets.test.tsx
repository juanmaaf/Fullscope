import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter, Outlet, Route, Routes } from "react-router";
import { afterEach, expect, test, vi } from "vitest";
import { BudgetsPage } from "./budgets";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const row = { entry_id: 8, date: "2026-03-05", note: null, account_id: 1, category_id: 11, currency: "EUR", amount: "42.50", rate: null, base_amount: "42.50" };
const march = {
  month: "2026-03",
  currency: "EUR",
  bars: [
    { category_id: 11, line: null, limit: "100.00", spent: "42.50", over: "0.00", left: "57.50", pace: "32.26", rows: [row] },
    { category_id: null, line: "629.EF", limit: "50.00", spent: "70.00", over: "20.00", left: "0.00", pace: null, rows: [] },
  ],
  missing: [],
};
const empty = { ...march, month: "2026-02", bars: [] };
const accounts = [{ id: 1, name: "Bank" }];
const categories = [
  { id: 10, default_key: null, name: "Pay", parent_code: "705", hidden: false, posting_count: 1 },
  { id: 11, default_key: null, name: "Food", parent_code: "602", hidden: false, posting_count: 2 },
  { id: 12, default_key: null, name: "Old", parent_code: "602", hidden: true, posting_count: 0 },
];

type Call = { path: string; method: string; body: unknown };

function stub(put: Response = new Response(JSON.stringify({}))) {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string, init?: RequestInit) => {
      calls.push({ path, method: init?.method ?? "GET", body: init?.body });
      if (init?.method === "PUT") return Promise.resolve(put.clone());
      const body = path.startsWith("/api/accounts") ? accounts : path.startsWith("/api/categories") ? categories : path.includes("2026-02") ? empty : march;
      return Promise.resolve(new Response(JSON.stringify(body)));
    }),
  );
  return calls;
}

function renderAt(path: string) {
  render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route element={<Outlet context="EUR" />}>
          <Route path="budgets" element={<BudgetsPage />} />
        </Route>
      </Routes>
    </MemoryRouter>,
  );
}

test("a month leads with how many limits were kept, then a bar per limit", async () => {
  const calls = stub();
  renderAt("/budgets?month=2026-03");
  expect(await screen.findByText("Within budget on 1 of 2 limits")).toBeTruthy();
  expect(calls.find((c) => c.path.startsWith("/api/budgets"))!.path).toMatch(/^\/api\/budgets\?month=2026-03&today=\d{4}-\d{2}-\d{2}$/);
  const bars = screen.getByRole("list", { name: "Budgets" });
  const [food, cash] = within(bars).getAllByRole("listitem");
  expect(within(food).getByText("€42.50 of €100.00")).toBeTruthy();
  expect(within(food).getByText("€57.50 left")).toBeTruthy();
  expect(within(food).getByText("Pace for today: €32.26")).toBeTruthy();
  // Over the limit says so in words, not only in colour.
  expect(within(cash).getByText("Cash spending")).toBeTruthy();
  expect(within(cash).getByText("Over by €20.00")).toBeTruthy();
  expect(within(cash).queryByText(/Pace/)).toBeNull();
});

test("a bar opens to the rows behind what was spent", async () => {
  stub();
  renderAt("/budgets?month=2026-03");
  const food = (await screen.findByText("€42.50 of €100.00")).closest("details")!;
  // Labelled by its own category, as on the income statement.
  expect(within(food).getByRole("link", { name: "Food" }).getAttribute("href")).toBe("/journal/8");
  expect(within(food).getByText("Bank")).toBeTruthy();
  const cash = screen.getByText("€70.00 of €50.00").closest("details")!;
  expect(within(cash).getByText("Nothing spent this month.")).toBeTruthy();
});

test("a month without limits says so and moves between months", async () => {
  stub();
  renderAt("/budgets?month=2026-03");
  await screen.findByText("March 2026");
  fireEvent.click(screen.getByRole("button", { name: "Previous month" }));
  expect(await screen.findByText("No limits in February 2026.")).toBeTruthy();
});

test("the form offers expense lines, cash spending and visible expense categories", async () => {
  stub();
  renderAt("/budgets?month=2026-03");
  await screen.findByText("€42.50 of €100.00");
  const target = screen.getByLabelText<HTMLSelectElement>("On");
  const options = within(target).getAllByRole("option").map((o) => o.textContent);
  expect(options).toContain("Purchases");
  expect(options).toContain("Cash spending");
  expect(options).toContain("Food");
  expect(options).not.toContain("Salary"); // an income line
  expect(options).not.toContain("Pay"); // an income category
  expect(options).not.toContain("Old"); // hidden
});

test("saving sends the target, month and amount; removing sends null", async () => {
  const calls = stub();
  renderAt("/budgets?month=2026-03");
  await screen.findByText("€42.50 of €100.00");
  fireEvent.change(screen.getByLabelText("On"), { target: { value: "category:11" } });
  fireEvent.change(screen.getByLabelText("Monthly limit"), { target: { value: " 120.00 " } });
  fireEvent.click(screen.getByRole("button", { name: "Save limit" }));
  expect(await screen.findByText("Limit saved from March 2026.")).toBeTruthy();
  fireEvent.change(screen.getByLabelText("On"), { target: { value: "line:629.EF" } });
  fireEvent.click(screen.getByRole("button", { name: "Remove from this month" }));
  expect(await screen.findByText("Limit removed from March 2026.")).toBeTruthy();
  const puts = calls.filter((c) => c.method === "PUT");
  expect(puts.map((c) => [c.path, JSON.parse(c.body as string)])).toEqual([
    ["/api/budgets/limits", { category_id: 11, month: "2026-03", amount: "120.00" }],
    ["/api/budgets/limits", { line: "629.EF", month: "2026-03", amount: null }],
  ]);
});

test("a refused limit shows the reason", async () => {
  stub(new Response(JSON.stringify({ detail: "A limit is more than 0." }), { status: 422 }));
  renderAt("/budgets?month=2026-03");
  await screen.findByText("€42.50 of €100.00");
  fireEvent.change(screen.getByLabelText("On"), { target: { value: "line:602" } });
  fireEvent.change(screen.getByLabelText("Monthly limit"), { target: { value: "0" } });
  fireEvent.click(screen.getByRole("button", { name: "Save limit" }));
  expect((await screen.findByRole("alert")).textContent).toBe("A limit is more than 0.");
});

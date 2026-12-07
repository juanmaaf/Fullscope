import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, expect, test, vi } from "vitest";
import type { BalanceAccount } from "./balances";
import { ComputedPeriods, Flags, gapDates, type Flag } from "./flags";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const bank: BalanceAccount = { id: 1, name: "Bank", kind: "asset", currency: "EUR" };
const flag: Flag = { account_id: 1, currency: "EUR", from: "2026-03-02", to: "2026-03-31", amount: "-20.00", before: "1000.00", after: "900.00" };
const categories = [
  { id: 10, default_key: null, name: "Shopping", parent_code: "629", hidden: false, posting_count: 0 },
  { id: 11, default_key: null, name: "Old", parent_code: "629", hidden: true, posting_count: 1 },
];

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status });
}

// The flags list answers `flags` until an adjustment is saved, then nothing.
// `last`: the category of the account's latest adjustment; undefined, none yet.
function stubApi(flags: Flag[], last?: number | null) {
  let saved = false;
  const fetchMock = vi.fn((path: string, init?: RequestInit) => {
    if (init?.method === "POST") {
      saved = true;
      return Promise.resolve(json({}, 201));
    }
    if (path.startsWith("/api/flags")) return Promise.resolve(json(saved ? [] : flags));
    if (path.startsWith("/api/entries")) return Promise.resolve(json({ entries: last === undefined ? [] : [{ category_id: last }], more: false }));
    return Promise.resolve(json(categories));
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function renderFlags() {
  render(
    <MemoryRouter>
      <Flags account={bank} />
    </MemoryRouter>,
  );
}

test("a flag shows its dates, the balances around it and the amount the entries miss", async () => {
  stubApi([flag]);
  renderFlags();
  expect(await screen.findByRole("heading", { name: "Gaps to explain" })).toBeTruthy();
  const item = screen.getByRole("listitem");
  expect(within(item).getByText("Mar 2, 2026 to Mar 31, 2026")).toBeTruthy();
  expect(within(item).getByText("Balance €1,000.00, then €900.00")).toBeTruthy();
  expect(within(item).getByText("-€20.00")).toBeTruthy();
  expect(within(item).getByRole("link", { name: "Import the missing file" }).getAttribute("href")).toBe("/imports?account=1");
});

test("no flags, no section", async () => {
  const fetchMock = stubApi([]);
  renderFlags();
  await vi.waitFor(() => expect(fetchMock).toHaveBeenCalled());
  expect(screen.queryByRole("heading")).toBeNull();
});

test("a flag fills the adjustment form, and saving it removes the flag", async () => {
  const fetchMock = stubApi([flag]);
  renderFlags();
  fireEvent.click(await screen.findByRole("button", { name: "Add an adjustment" }));
  expect((screen.getByLabelText("Date") as HTMLInputElement).value).toBe("2026-03-31");
  expect((screen.getByLabelText("Adjustment (EUR)") as HTMLInputElement).value).toBe("-20.00");
  const countsAs = screen.getByLabelText("Counts as") as HTMLSelectElement;
  expect(countsAs.selectedOptions[0].textContent).toBe("Unexplained changes");
  fireEvent.click(screen.getByRole("button", { name: "Save adjustment" }));
  await vi.waitFor(() => expect(screen.queryByRole("heading")).toBeNull());
  const [, init] = fetchMock.mock.calls.find(([, i]) => i?.method === "POST")!;
  expect(JSON.parse(String(init?.body))).toEqual({
    template: "adjustment",
    account_id: 1,
    date: "2026-03-31",
    amount: "-20.00",
    category_id: null,
    note: null,
  });
});

test.each([
  ["the last adjustment's category", 10, "Shopping"],
  ["Unexplained changes when the last adjustment had none", null, "Unexplained changes"],
  ["Unexplained changes when the last category is hidden now", 11, "Unexplained changes"],
])("the adjustment starts on %s", async (_case, last, shown) => {
  const fetchMock = stubApi([flag], last);
  renderFlags();
  await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledWith("/api/entries?account_id=1&template=adjustment"));
  fireEvent.click(await screen.findByRole("button", { name: "Add an adjustment" }));
  const countsAs = () => screen.getByLabelText("Counts as") as HTMLSelectElement;
  await vi.waitFor(() => expect(countsAs().selectedOptions[0].textContent).toBe(shown));
});

test("after one adjustment is saved, the next gap starts on its category", async () => {
  const april = { ...flag, from: "2026-04-01", to: "2026-04-30" };
  let last: number | null = null;
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string, init?: RequestInit) => {
      if (init?.method === "POST") {
        last = JSON.parse(String(init.body)).category_id;
        return Promise.resolve(json({}, 201));
      }
      if (path.startsWith("/api/flags")) return Promise.resolve(json(last === null ? [flag, april] : [april]));
      if (path.startsWith("/api/entries")) return Promise.resolve(json({ entries: last === null ? [] : [{ category_id: last }], more: false }));
      return Promise.resolve(json(categories));
    }),
  );
  renderFlags();
  const [march] = await screen.findAllByRole("button", { name: "Add an adjustment" });
  fireEvent.click(march);
  const countsAs = () => screen.getByLabelText("Counts as") as HTMLSelectElement;
  await vi.waitFor(() => expect(countsAs().options.length).toBe(2)); // Unexplained changes and Shopping
  fireEvent.change(countsAs(), { target: { value: "10" } });
  fireEvent.click(screen.getByRole("button", { name: "Save adjustment" }));
  await vi.waitFor(() => expect(screen.getAllByRole("listitem")).toHaveLength(1));
  fireEvent.click(screen.getByRole("button", { name: "Add an adjustment" }));
  await vi.waitFor(() => expect(countsAs().selectedOptions[0].textContent).toBe("Shopping"));
});

test("a gap that starts and ends on the same day shows one date; no date breaks across lines", () => {
  expect(gapDates("2026-04-02", "2026-04-02")).toBe("Apr 2, 2026");
  expect(gapDates("2026-04-02", "2026-04-15")).toBe("Apr 2, 2026 to Apr 15, 2026");
});

test("a wallet lists its cash spending between counts, a surplus as negative", async () => {
  const spent = { ...flag, amount: "90.00", before: "100.00", after: "60.00" };
  const surplus = { ...flag, from: "2026-04-01", to: "2026-04-30", amount: "-10.00", before: "60.00", after: "120.00" };
  const fetchMock = vi.fn(() => Promise.resolve(json([spent, surplus])));
  vi.stubGlobal("fetch", fetchMock);
  render(<ComputedPeriods account={bank} kind="cashSpending" />);
  expect(await screen.findByRole("heading", { name: "Cash spending" })).toBeTruthy();
  expect(fetchMock).toHaveBeenCalledWith("/api/cash-spending?account_id=1");
  const [first, second] = screen.getAllByRole("listitem");
  expect(within(first).getByText("Mar 2, 2026 to Mar 31, 2026")).toBeTruthy();
  expect(within(first).getByText("Count €100.00, then €60.00")).toBeTruthy();
  expect(within(first).getByText("€90.00")).toBeTruthy();
  expect(within(second).getByText("-€10.00")).toBeTruthy();
  expect(screen.queryByRole("button")).toBeNull(); // nothing to settle
});

test("a vehicle lists its depreciation between values", async () => {
  const fall = { ...flag, amount: "600.00", before: "20000.00", after: "19400.00" };
  const fetchMock = vi.fn(() => Promise.resolve(json([fall])));
  vi.stubGlobal("fetch", fetchMock);
  render(<ComputedPeriods account={bank} kind="depreciation" />);
  expect(await screen.findByRole("heading", { name: "Depreciation" })).toBeTruthy();
  expect(fetchMock).toHaveBeenCalledWith("/api/depreciation?account_id=1");
  expect(screen.getByText("Value €20,000.00, then €19,400.00")).toBeTruthy();
  expect(screen.getByText("€600.00")).toBeTruthy();
});

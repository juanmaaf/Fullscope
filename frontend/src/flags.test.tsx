import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, expect, test, vi } from "vitest";
import type { BalanceAccount } from "./balances";
import { Flags, GapsToExplain, type Flag } from "./flags";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const bank: BalanceAccount = { id: 1, name: "Bank", kind: "asset", currency: "EUR" };
const flag: Flag = { account_id: 1, currency: "EUR", from: "2026-03-02", to: "2026-03-31", amount: "-20.00", before: "1000.00", after: "900.00" };
const categories = [{ id: 10, default_key: null, name: "Shopping", parent_code: "629", hidden: false, posting_count: 0 }];

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status });
}

// The flags list answers `flags` until an adjustment is saved, then nothing.
function stubApi(flags: Flag[]) {
  let saved = false;
  const fetchMock = vi.fn((path: string, init?: RequestInit) => {
    if (init?.method === "POST") {
      saved = true;
      return Promise.resolve(json({}, 201));
    }
    if (path.startsWith("/api/flags")) return Promise.resolve(json(saved ? [] : flags));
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

test("the overview counts the gaps and links to each account that has them", () => {
  const card = { ...flag, account_id: 2, to: "2026-02-28" };
  render(
    <MemoryRouter>
      <GapsToExplain flags={[flag, card]} accounts={[{ id: 1, name: "Bank" }, { id: 2, name: "Card" }, { id: 3, name: "Savings" }]} />
    </MemoryRouter>,
  );
  expect(screen.getByText("2 gaps to explain:")).toBeTruthy();
  expect(screen.getAllByRole("link").map((a) => [a.textContent, a.getAttribute("href")])).toEqual([
    ["Bank", "/accounts/1"],
    ["Card", "/accounts/2"],
  ]);
});

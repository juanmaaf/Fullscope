import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { MemoryRouter, Route, Routes } from "react-router";
import type { Category } from "./categories";
import i18n from "./i18n";
import { Journal, JournalEntry } from "./journal";

afterEach(async () => {
  cleanup();
  vi.unstubAllGlobals();
  await i18n.changeLanguage("en");
});

const accounts = [
  { id: 1, name: "Bank", type: "cash", kind: "asset", currency: "EUR" },
  { id: 2, name: "Card", type: "credit_card", kind: "liability", currency: "EUR" },
  { id: 3, name: "Dollars", type: "cash", kind: "asset", currency: "USD" },
];
const categories: Category[] = [{ id: 10, default_key: "groceries", name: null, parent_code: "602", hidden: false, posting_count: 1 }];
const row = { note: null, category_id: null, to_account_id: null, to_amount: null };
const expense = { ...row, id: 7, template: "expense", date: "2026-03-05", account_id: 2, amount: "45.00", category_id: 10, note: "Market" };
const transfer = { ...row, id: 8, template: "transfer", date: "2026-03-06", account_id: 1, amount: "100.00", to_account_id: 3, to_amount: "110.00" };

function json(body: unknown): Response {
  return new Response(JSON.stringify(body));
}

// GETs by path, the query string ignored except for the entry list, which returns `page`.
function stubApi(page: unknown, entry?: unknown) {
  const fetchMock = vi.fn((path: string) => {
    if (path.startsWith("/api/entries?")) return Promise.resolve(json(page));
    if (path.startsWith("/api/entries/")) return Promise.resolve(json(entry));
    return Promise.resolve(json(path === "/api/accounts" ? accounts : categories));
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function renderAt(url: string) {
  render(
    <MemoryRouter initialEntries={[url]}>
      <Routes>
        <Route path="/journal" element={<Journal />} />
        <Route path="/journal/:id" element={<JournalEntry id="8" />} />
      </Routes>
    </MemoryRouter>,
  );
}

test("each entry says what happened, with spending signed and a transfer unsigned", async () => {
  stubApi({ entries: [transfer, expense], more: false });
  renderAt("/journal");
  const first = (await screen.findByRole("link", { name: "Bank to Dollars" })).closest("tr")!;
  expect(within(first).getByText("€100.00")).toBeTruthy();
  const second = screen.getByRole("link", { name: "Groceries, from Card" }).closest("tr")!;
  expect(within(second).getByText("-€45.00")).toBeTruthy();
  expect(within(second).getByText("Market")).toBeTruthy();
});

test("a fund's entries: a redemption is unsigned, a fee is spending, a set cost shows the change", async () => {
  const redemption = { ...transfer, id: 20, template: "redemption" };
  const fee = { ...expense, id: 21, template: "redemption" };
  const cost = { ...expense, id: 22, template: "set_cost", category_id: null, amount: "-200.00" };
  stubApi({ entries: [redemption, fee, cost], more: false });
  renderAt("/journal");
  const row = async (name: string) => within((await screen.findByRole("link", { name })).closest("tr")!);
  expect((await row("Redemption from Bank to Dollars")).getByText("€100.00")).toBeTruthy();
  expect((await row("Groceries, from Card")).getByText("-€45.00")).toBeTruthy();
  expect((await row("Cost of Card set")).getByText("-€200.00")).toBeTruthy();
});

test("entries that arrive before the accounts wait for them", async () => {
  let sendAccounts: (r: Response) => void = () => {};
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) => {
      if (path === "/api/accounts") return new Promise<Response>((resolve) => (sendAccounts = resolve));
      return Promise.resolve(json(path.startsWith("/api/entries?") ? { entries: [expense], more: false } : categories));
    }),
  );
  renderAt("/journal");
  await new Promise((resolve) => setTimeout(resolve, 0));
  expect(screen.queryByRole("table")).toBeNull();
  sendAccounts(json(accounts));
  expect(await screen.findByRole("link", { name: "Groceries, from Card" })).toBeTruthy();
});

test("an older answer that arrives late is ignored", async () => {
  const answers: Record<string, (r: Response) => void> = {};
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string, init?: RequestInit) => {
      if (!path.startsWith("/api/entries?")) return Promise.resolve(json(path === "/api/accounts" ? accounts : categories));
      return new Promise<Response>((resolve, reject) => {
        answers[path] = resolve;
        init?.signal?.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
      });
    }),
  );
  renderAt("/journal");
  fireEvent.change(await screen.findByLabelText("Account"), { target: { value: "1" } });
  answers["/api/entries?offset=0&account_id=1"](json({ entries: [transfer], more: false }));
  answers["/api/entries?offset=0"](json({ entries: [expense], more: false }));
  expect(await screen.findByRole("link", { name: "Bank to Dollars" })).toBeTruthy();
  await new Promise((resolve) => setTimeout(resolve, 0));
  expect(screen.queryByRole("link", { name: "Groceries, from Card" })).toBeNull();
});

test("filters come from the URL and go to the API", async () => {
  const fetchMock = stubApi({ entries: [], more: false });
  renderAt("/journal?account=2&from=2026-01-01");
  expect(await screen.findByText("No entries match these filters.")).toBeTruthy();
  const listCall = fetchMock.mock.calls.find(([path]) => path.startsWith("/api/entries?"))!;
  expect(new URLSearchParams(listCall[0].split("?")[1]).toString()).toBe("offset=0&account_id=2&from=2026-01-01");
  expect(screen.getByLabelText<HTMLInputElement>("From").value).toBe("2026-01-01");
});

test("an unknown account in the URL shows the empty state", async () => {
  stubApi({ entries: [], more: false });
  renderAt("/journal?account=999");
  expect(await screen.findByText("No entries match these filters.")).toBeTruthy();
});

test("Show older asks for the next page after the ones shown", async () => {
  const fetchMock = stubApi({ entries: [expense], more: true });
  renderAt("/journal");
  fireEvent.click(await screen.findByRole("button", { name: "Show older entries" }));
  expect(fetchMock.mock.calls.some(([path]) => path === "/api/entries?offset=1")).toBe(true);
});

const crossCurrency = {
  ...transfer,
  postings: [
    { account_id: 1, category_id: null, code: "572", name: "Bank", currency: "EUR", amount: "-100.00" },
    { account_id: null, category_id: null, code: "135.EUR", name: null, currency: "EUR", amount: "100.00" },
    { account_id: null, category_id: null, code: "135.USD", name: null, currency: "USD", amount: "-110.00" },
    { account_id: 3, category_id: null, code: "572", name: "Dollars", currency: "USD", amount: "110.00" },
  ],
  bank_texts: [],
};

function cells(name: string): string[] {
  const tr = screen.getByRole("cell", { name }).closest("tr")!;
  return within(tr)
    .getAllByRole("cell")
    .map((cell) => cell.textContent ?? "");
}

test("each posting shows once, under Debit when positive and Credit when negative", async () => {
  stubApi({ entries: [], more: false }, crossCurrency);
  renderAt("/journal/8");
  expect(await screen.findByRole("heading", { name: "Bank to Dollars" })).toBeTruthy();
  expect(cells("Bank")).toEqual(["Bank", "572", "", "€100.00"]);
  expect(cells("Exchange differences, EUR")).toEqual(["Exchange differences, EUR", "135.EUR", "€100.00", ""]);
  expect(cells("Exchange differences, USD")).toEqual(["Exchange differences, USD", "135.USD", "", "$110.00"]);
  expect(cells("Dollars")).toEqual(["Dollars", "572", "$110.00", ""]);
  expect(screen.getByRole("link", { name: "Edit entry" }).getAttribute("href")).toBe("/entries/8");
});

test("an imported entry shows the bank's text", async () => {
  const imported = { ...expense, postings: [], bank_texts: [{ label: "SHOP FAKE", extra: "CARD ****1234" }] };
  stubApi({ entries: [], more: false }, imported);
  renderAt("/journal/8");
  expect(await screen.findByText(/From the bank: SHOP FAKE/)).toBeTruthy();
  expect(screen.getByText("CARD ****1234")).toBeTruthy();
});

test("in Spanish, the columns and system accounts are translated", async () => {
  await i18n.changeLanguage("es");
  stubApi({ entries: [], more: false }, crossCurrency);
  renderAt("/journal/8");
  expect(await screen.findByRole("columnheader", { name: "Debe" })).toBeTruthy();
  expect(screen.getByRole("columnheader", { name: "Haber" })).toBeTruthy();
  expect(screen.getByRole("cell", { name: "Diferencias de cambio, USD" })).toBeTruthy();
});

test("the halves of a transfer in transit say so, have no sign and can't be edited", async () => {
  const sent = { ...row, id: 9, template: "transit_out", date: "2026-03-31", account_id: 1, amount: "50.00" };
  const arrived = { ...row, id: 10, template: "transit_in", date: "2026-04-02", account_id: 3, amount: "50.00" };
  stubApi({ entries: [arrived, sent], more: false }, { ...sent, postings: [], bank_texts: [] });
  renderAt("/journal");
  const out = (await screen.findByRole("link", { name: "Bank to money in transit" })).closest("tr")!;
  expect(within(out).getByText("€50.00")).toBeTruthy();
  expect(screen.getByRole("link", { name: "Money in transit to Dollars" })).toBeTruthy();
  cleanup();
  renderAt("/journal/8");
  expect(await screen.findByText(/Transfer sent, in transit/)).toBeTruthy();
  expect(screen.queryByRole("link", { name: "Edit entry" })).toBeNull();
});

test("an adjustment says so and shows its sign", async () => {
  const adjustment = { ...row, id: 11, template: "adjustment", date: "2026-03-31", account_id: 1, amount: "-20.00" };
  stubApi({ entries: [adjustment], more: false });
  renderAt("/journal");
  const line = (await screen.findByRole("link", { name: "Adjustment to Bank" })).closest("tr")!;
  expect(within(line).getByText("-€20.00")).toBeTruthy();
});

test("an adjustment that raises a debt reads as money out, like the card's expenses", async () => {
  const adjustment = { ...row, id: 12, template: "adjustment", date: "2026-03-31", account_id: 2, amount: "20.00" };
  stubApi({ entries: [adjustment], more: false });
  renderAt("/journal");
  const line = (await screen.findByRole("link", { name: "Adjustment to Card" })).closest("tr")!;
  expect(within(line).getByText("-€20.00")).toBeTruthy();
});

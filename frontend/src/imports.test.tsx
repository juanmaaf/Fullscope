import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { MemoryRouter, Route, Routes } from "react-router";
import type { Category } from "./categories";
import i18n from "./i18n";
import { ImportView, Imports } from "./imports";

afterEach(async () => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  await i18n.changeLanguage("en");
});

// Fake data only.
const accounts = [
  { id: 1, name: "Bank", type: "cash", kind: "asset", currency: "EUR" },
  { id: 2, name: "Savings", type: "cash", kind: "asset", currency: "EUR" },
  { id: 3, name: "Dollars", type: "cash", kind: "asset", currency: "USD" },
];
const categories: Category[] = [
  { id: 10, default_key: "groceries", name: null, parent_code: "602", hidden: false, posting_count: 0 },
  { id: 20, default_key: "salary", name: null, parent_code: "705", hidden: false, posting_count: 0 },
];
const batch = {
  id: 5,
  account_id: 1,
  source: "caixabank",
  currency: "EUR",
  first_date: "2026-03-01",
  last_date: "2026-03-02",
  balance_misses: ["2026-03-02"],
  closing_balance: "1087.50",
  balance_recorded: false,
  balance_offers: [],
  row_count: 3,
  to_review: 2,
};
const row = { extra: "", conflict_with_id: null, entry_id: null, skipped: false, suggestion: null, bizum: false, several_pairs: false };
const detail = {
  ...batch,
  rows: [
    { ...row, id: 51, date: "2026-03-01", label: "SALARY FAKE", amount: "100.00", balance: "1100.00", entry_id: 9 },
    { ...row, id: 52, date: "2026-03-02", label: "SHOP FAKE", extra: "CARD ****1234", amount: "-12.50", balance: "1087.50" },
    { ...row, id: 53, date: "2026-03-02", label: "SHOP FAKE", amount: "-3.00", balance: "1084.50", conflict_with_id: 40 },
  ],
};

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status });
}

type Call = { path: string; method: string; body: unknown };

// Answers from `answers` by "METHOD path" (a fresh Response each call); else GETs by path, others 200 {}.
function stubApi(answers: Record<string, () => Response> = {}) {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      calls.push({ path, method, body: init?.body });
      const answer = answers[`${method} ${path}`];
      if (answer) return Promise.resolve(answer());
      if (method !== "GET") return Promise.resolve(json({}));
      if (path === "/api/accounts") return Promise.resolve(json(accounts));
      if (path === "/api/categories") return Promise.resolve(json(categories));
      if (path === "/api/imports") return Promise.resolve(json([batch]));
      return Promise.resolve(json(detail));
    }),
  );
  return calls;
}

function renderAt(url: string) {
  render(
    <MemoryRouter initialEntries={[url]}>
      <Routes>
        <Route path="/imports" element={<Imports />} />
        <Route path="/imports/:id" element={<ImportView id="5" />} />
      </Routes>
    </MemoryRouter>,
  );
}

test("the list shows each import's period and what is left to review", async () => {
  stubApi();
  renderAt("/imports");
  const link = await screen.findByRole("link", { name: "Mar 1, 2026 – Mar 2, 2026" });
  const tr = link.closest("tr")!;
  expect(within(tr).getByText("Bank")).toBeTruthy();
  expect(within(tr).getByText("2 to review")).toBeTruthy();
});

test("uploading sends the file as the body and opens the new import", async () => {
  const calls = stubApi({
    "POST /api/accounts/1/imports?source=caixabank": () => json({ batch, new: 3, already_imported: 1, conflicts: 1 }, 201),
  });
  renderAt("/imports");
  await screen.findByRole("option", { name: "Bank (EUR)" });
  const file = new File(["fake"], "export.xls");
  fireEvent.change(screen.getByLabelText("File"), { target: { files: [file] } });
  fireEvent.click(screen.getByRole("button", { name: "Import" }));
  expect(await screen.findByText("New rows: 3. Already imported: 1. To check: 1.")).toBeTruthy();
  const upload = calls.find((c) => c.method === "POST")!;
  expect(upload.body).toBe(file);
});

test("picking MyInvestor (Inversis) shows its export and sends its source", async () => {
  const calls = stubApi({
    "POST /api/accounts/1/imports?source=inversis": () => json({ batch: null, new: 0, already_imported: 2, conflicts: 0 }, 201),
  });
  renderAt("/imports");
  await screen.findByRole("option", { name: "Bank (EUR)" });
  expect(screen.getByText("CaixaBank, detailed period export (.xls).")).toBeTruthy();
  fireEvent.change(screen.getByLabelText("Source"), { target: { value: "inversis" } });
  expect(screen.getByText("inversis.com, Cuentas > Corriente > Movimientos, exported to Excel (.xls).")).toBeTruthy();
  fireEvent.change(screen.getByLabelText("File"), { target: { files: [new File(["fake"], "export.xls")] } });
  fireEvent.click(screen.getByRole("button", { name: "Import" }));
  await screen.findByText("Nothing new: every row was already imported.");
  expect(calls.find((c) => c.method === "POST")!.path).toBe("/api/accounts/1/imports?source=inversis");
});

test("picking Revolut shows its export and sends its source", async () => {
  const calls = stubApi({
    "POST /api/accounts/1/imports?source=revolut": () => json({ batch: null, new: 0, already_imported: 2, conflicts: 0 }, 201),
  });
  renderAt("/imports");
  await screen.findByRole("option", { name: "Bank (EUR)" });
  fireEvent.change(screen.getByLabelText("Source"), { target: { value: "revolut" } });
  expect(screen.getByText("Revolut, account statement in English (.csv), from the app or the web.")).toBeTruthy();
  fireEvent.change(screen.getByLabelText("File"), { target: { files: [new File(["fake"], "statement.csv")] } });
  fireEvent.click(screen.getByRole("button", { name: "Import" }));
  await screen.findByText("Nothing new: every row was already imported.");
  expect(calls.find((c) => c.method === "POST")!.path).toBe("/api/accounts/1/imports?source=revolut");
});

test("the source starts as the account's latest import's", async () => {
  stubApi({ "GET /api/imports": () => json([{ ...batch, id: 6, account_id: 2, source: "inversis" }, batch]) });
  renderAt("/imports");
  await screen.findByRole("option", { name: "Savings (EUR)" });
  const source = screen.getByLabelText<HTMLSelectElement>("Source");
  expect(source.value).toBe("caixabank");
  fireEvent.change(screen.getByLabelText("Account"), { target: { value: "2" } });
  expect(source.value).toBe("inversis");
});

test("a file with nothing new says so and stays on the list", async () => {
  stubApi({
    "POST /api/accounts/1/imports?source=caixabank": () => json({ batch: null, new: 0, already_imported: 3, conflicts: 0 }, 201),
  });
  renderAt("/imports");
  await screen.findByRole("option", { name: "Bank (EUR)" });
  fireEvent.change(screen.getByLabelText("File"), { target: { files: [new File(["fake"], "export.xls")] } });
  fireEvent.click(screen.getByRole("button", { name: "Import" }));
  expect(await screen.findByText("Nothing new: every row was already imported.")).toBeTruthy();
});

test("rows show signed amounts, the day that doesn't add up, conflicts and confirmed ones", async () => {
  stubApi();
  renderAt("/imports/5");
  expect(await screen.findByText("2 of 3 rows to review")).toBeTruthy();
  const shop = screen.getByText("CARD ****1234").closest("tr")!;
  expect(within(shop).getByText("-€12.50")).toBeTruthy();
  // The miss shows once, on the day's last row.
  expect(screen.getAllByText("doesn't add up")).toHaveLength(1);
  const last = screen.getByText("-€3.00").closest("tr")!;
  expect(within(last).getByText("doesn't add up")).toBeTruthy();
  expect(within(last).getByText("Looks like a row from an earlier import.")).toBeTruthy();
  expect(screen.getByRole("link", { name: "In the journal" }).getAttribute("href")).toBe("/journal/9");
});

test("choosing a category ticks the row, and confirm sends each choice", async () => {
  const calls = stubApi();
  renderAt("/imports/5");
  const shop = (await screen.findByText("CARD ****1234")).closest("tr")!;
  await within(shop).findByRole("option", { name: "Groceries" });
  fireEvent.change(within(shop).getByLabelText("Category"), { target: { value: "10" } });
  fireEvent.click(screen.getByRole("button", { name: "Confirm 1 row" }));
  await screen.findByRole("button", { name: "Confirm 0 rows" });
  const confirm = calls.find((c) => c.path === "/api/imports/5/confirm")!;
  expect(JSON.parse(confirm.body as string)).toEqual({ rows: [{ row_id: 52, template: "expense", category_id: 10 }] });
});

const ana = { id: 4, name: "Ana", type: "person", kind: "asset", currency: "EUR" };
const withAna = { "GET /api/accounts": () => json([...accounts, ana]) };

async function splitRow(calls = stubApi(withAna)) {
  renderAt("/imports/5");
  const shop = (await screen.findByText("CARD ****1234")).closest("tr")!;
  await within(shop).findByRole("option", { name: "Groceries" });
  fireEvent.change(within(shop).getByLabelText("Kind of entry"), { target: { value: "split" } });
  return { shop, calls };
}

test("a split row sends the people's shares and my share, what the row leaves", async () => {
  const { shop, calls } = await splitRow();
  const button = () => screen.getByRole("button", { name: "Confirm 1 row" }) as HTMLButtonElement;
  fireEvent.change(within(shop).getByLabelText("Category"), { target: { value: "10" } });
  fireEvent.change(within(shop).getByLabelText("Person"), { target: { value: "4" } });
  expect(button().disabled).toBe(true);
  fireEvent.change(within(shop).getByLabelText("Share"), { target: { value: "5.00" } });
  expect(within(shop).getByText(/My share: .*7\.50/)).toBeTruthy();
  expect(button().disabled).toBe(false);
  expect(await confirmed(calls)).toEqual({
    rows: [{ row_id: 52, template: "split", category_id: 10, split: { my_share: "7.50", people: [{ account_id: 4, amount: "5.00" }] } }],
  });
});

test("a split of the whole row leaves me out: no category, my share 0", async () => {
  const { shop, calls } = await splitRow();
  fireEvent.change(within(shop).getByLabelText("Person"), { target: { value: "4" } });
  fireEvent.change(within(shop).getByLabelText("Share"), { target: { value: "12.50" } });
  expect(within(shop).queryByLabelText("Category")).toBeNull();
  expect(await confirmed(calls)).toEqual({
    rows: [{ row_id: 52, template: "split", split: { my_share: "0.00", people: [{ account_id: 4, amount: "12.50" }] } }],
  });
});

test("a split whose shares exceed the row can't be confirmed", async () => {
  const { shop } = await splitRow();
  fireEvent.change(within(shop).getByLabelText("Person"), { target: { value: "4" } });
  fireEvent.change(within(shop).getByLabelText("Share"), { target: { value: "13" } });
  expect((screen.getByRole("button", { name: "Confirm 1 row" }) as HTMLButtonElement).disabled).toBe(true);
});

test("confirm waits until every ticked row has its category or account", async () => {
  stubApi();
  renderAt("/imports/5");
  const shop = (await screen.findByText("CARD ****1234")).closest("tr")!;
  await within(shop).findByRole("option", { name: "Groceries" });
  fireEvent.click(within(shop).getByRole("checkbox"));
  const button = () => screen.getByRole("button", { name: "Confirm 1 row" }) as HTMLButtonElement;
  expect(button().disabled).toBe(true);
  fireEvent.change(within(shop).getByLabelText("Category"), { target: { value: "10" } });
  expect(button().disabled).toBe(false);
});

test("a money-out row offers expense or transfer to an account in the same currency", async () => {
  stubApi();
  renderAt("/imports/5");
  const shop = (await screen.findByText("CARD ****1234")).closest("tr")!;
  const kinds = within(shop).getByLabelText("Kind of entry");
  expect(within(kinds).getAllByRole("option").map((o) => o.textContent)).toEqual(["Expense", "Split", "Transfer to"]);
  fireEvent.change(kinds, { target: { value: "transfer" } });
  const other = within(shop).getByLabelText("Other account");
  expect(within(other).getAllByRole("option").map((o) => o.textContent)).toEqual(["Choose an account", "Savings"]);
});

test("a different balance already there is shown, and the file's can replace it", async () => {
  const calls = stubApi({
    "PUT /api/imports/5/closing-balance": () => json({ detail: { message: "x", yours: "1080.00", file: "1087.50" } }, 409),
  });
  renderAt("/imports/5");
  fireEvent.click(await screen.findByRole("button", { name: "Record this balance" }));
  expect(await screen.findByText("You recorded €1,080.00 for Mar 2, 2026. The file says €1,087.50.")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Use the file's" }));
  await new Promise((resolve) => setTimeout(resolve, 0));
  const puts = calls.filter((c) => c.method === "PUT");
  expect(puts.map((c) => JSON.parse(c.body as string))).toEqual([{ replace: false }, { replace: true }]);
});

test("a closed month asks before recording the balance; Cancel changes nothing", async () => {
  const calls = stubApi({
    "PUT /api/imports/5/closing-balance": () => json({ detail: { code: "closed_month", closed_through: "2026-03-31" } }, 409),
  });
  const ask = vi.spyOn(window, "confirm").mockReturnValue(false);
  renderAt("/imports/5");
  fireEvent.click(await screen.findByRole("button", { name: "Record this balance" }));
  expect(await screen.findByText("Nothing changed: that month is closed.")).toBeTruthy();
  expect(ask).toHaveBeenCalledTimes(1);
  expect(calls.filter((c) => c.method === "PUT")).toHaveLength(1);
  expect(screen.getByRole("button", { name: "Record this balance" })).toBeTruthy();
});

test("an open balance offer asks; using the file's sends it and reloads", async () => {
  const offers = [
    { date: "2026-03-01", recorded: "1000.00", file: "1100.00", status: "open" },
    { date: "2026-03-02", recorded: "1.00", file: "1087.50", status: "declined" },
  ];
  const calls = stubApi({ "GET /api/imports/5": () => json({ ...detail, balance_offers: offers }) });
  renderAt("/imports/5");
  expect(await screen.findByText("Balances on earlier days")).toBeTruthy();
  expect(screen.getByText("You recorded €1,000.00 for Mar 1, 2026. The file says €1,100.00.")).toBeTruthy();
  expect(screen.queryByText(/The file says €1,087.50/)).toBeNull(); // answered
  fireEvent.click(screen.getByRole("button", { name: "Use the file's" }));
  await new Promise((resolve) => setTimeout(resolve, 0));
  const put = calls.find((c) => c.method === "PUT")!;
  expect([put.path, JSON.parse(put.body as string)]).toEqual(["/api/imports/5/balance-offers/2026-03-01", { accept: true }]);
  expect(calls.filter((c) => c.path === "/api/imports/5" && c.method === "GET")).toHaveLength(2);
});

test("keeping mine declines the offer", async () => {
  const offers = [{ date: "2026-03-01", recorded: "1000.00", file: "1100.00", status: "open" }];
  const calls = stubApi({ "GET /api/imports/5": () => json({ ...detail, balance_offers: offers }) });
  renderAt("/imports/5");
  fireEvent.click(await screen.findByRole("button", { name: "Keep mine" }));
  await new Promise((resolve) => setTimeout(resolve, 0));
  expect(JSON.parse(calls.find((c) => c.method === "PUT")!.body as string)).toEqual({ accept: false });
});

test("without a clear closing balance, it points to entering one by hand", async () => {
  stubApi({ "GET /api/imports/5": () => json({ ...detail, closing_balance: null }) });
  renderAt("/imports/5");
  expect(await screen.findByText(/single closing balance for its last day, so enter it by hand/)).toBeTruthy();
  expect(screen.getByRole("link", { name: "Go to the account" }).getAttribute("href")).toBe("/accounts/1");
});

test("undo asks first, then deletes the import", async () => {
  const calls = stubApi();
  const ask = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
  renderAt("/imports/5");
  const undo = await screen.findByRole("button", { name: "Undo import" });
  fireEvent.click(undo);
  expect(calls.some((c) => c.method === "DELETE")).toBe(false);
  fireEvent.click(undo);
  await screen.findByText("Imports");
  expect(ask).toHaveBeenCalledTimes(2);
  expect(calls.find((c) => c.method === "DELETE")!.path).toBe("/api/imports/5");
});

// Suggestions and rules (#136)
const eatingOut: Category = { id: 11, default_key: "eating_out", name: null, parent_code: "629", hidden: false, posting_count: 0 };
const suggested = { template: "expense", category_id: 10, to_account_id: null, source: "rule", rule_id: 7, rule_text: "SHOP" };

function withRows(changes: Record<number, object>) {
  return () => json({ ...detail, rows: detail.rows.map((r) => ({ ...r, ...changes[r.id] })) });
}

function stubWithCategories(answers: Record<string, () => Response>) {
  return stubApi({ "GET /api/categories": () => json([...categories, eatingOut]), ...answers });
}

async function shopRow() {
  const shop = (await screen.findByText("CARD ****1234")).closest("tr")!;
  await within(shop).findByRole("option", { name: "Groceries" });
  return shop;
}

test("a suggestion fills and ticks its row and shows where it came from", async () => {
  stubWithCategories({ "GET /api/imports/5": withRows({ 52: { suggestion: suggested } }) });
  renderAt("/imports/5");
  const shop = await shopRow();
  expect((within(shop).getByLabelText("Category") as HTMLSelectElement).value).toBe("10");
  expect((within(shop).getByRole("checkbox") as HTMLInputElement).checked).toBe(true);
  expect(within(shop).getByText("Your rule: SHOP")).toBeTruthy();
  expect((screen.getByRole("button", { name: "Confirm 1 row" }) as HTMLButtonElement).disabled).toBe(false);
});

test("changing a suggestion offers a rule, and declining creates nothing", async () => {
  const calls = stubWithCategories({ "GET /api/imports/5": withRows({ 52: { suggestion: { ...suggested, source: "last_time", rule_text: null } } }) });
  renderAt("/imports/5");
  const shop = await shopRow();
  expect(within(shop).getByText("Same as last time")).toBeTruthy();
  fireEvent.change(within(shop).getByLabelText("Category"), { target: { value: "11" } });
  expect(within(shop).queryByText("Same as last time")).toBeNull();
  const offer = within(shop).getByLabelText("Always use Eating out for rows containing") as HTMLInputElement;
  expect(offer.value).toBe("SHOP FAKE");
  fireEvent.click(within(shop).getByRole("button", { name: "No thanks" }));
  expect(within(shop).queryByLabelText(/Always use/)).toBeNull();
  expect(calls.some((c) => c.path === "/api/rules")).toBe(false);
});

test("a rule offered after a choice is added with the edited text", async () => {
  const calls = stubApi({ "POST /api/rules": () => json({ id: 8, text: "SHOP", category_id: 10 }, 201) });
  renderAt("/imports/5");
  const shop = await shopRow();
  fireEvent.change(within(shop).getByLabelText("Category"), { target: { value: "10" } });
  fireEvent.change(within(shop).getByLabelText("Always use Groceries for rows containing"), { target: { value: " SHOP " } });
  fireEvent.click(within(shop).getByRole("button", { name: "Add rule" }));
  expect(await screen.findByText("Rule added for “SHOP”.")).toBeTruthy();
  const post = calls.find((c) => c.path === "/api/rules")!;
  expect(JSON.parse(post.body as string)).toEqual({ text: " SHOP ", category_id: 10, before_id: null });
  // The import reloads, so the new rule fills the rows it matches.
  expect(calls.filter((c) => c.path === "/api/imports/5" && c.method === "GET")).toHaveLength(2);
});

test("correcting one of your rules puts the new rule just before it", async () => {
  const calls = stubWithCategories({
    "GET /api/imports/5": withRows({ 52: { suggestion: suggested } }),
    "POST /api/rules": () => json({ id: 9, text: "SHOP FAKE", category_id: 11 }, 201),
  });
  renderAt("/imports/5");
  const shop = await shopRow();
  fireEvent.change(within(shop).getByLabelText("Category"), { target: { value: "11" } });
  fireEvent.click(within(shop).getByRole("button", { name: "Add rule" }));
  await screen.findByText("Rule added for “SHOP FAKE”.");
  // One request: the server puts it before rule 7, the one that suggested Groceries.
  const post = calls.find((c) => c.path === "/api/rules")!;
  expect(JSON.parse(post.body as string)).toEqual({ text: "SHOP FAKE", category_id: 11, before_id: 7 });
});

test("a row chosen by hand and unticked stays unticked when a rule is added", async () => {
  let reloads = 0;
  stubApi({
    // After the rule is added, the reload brings a suggestion for the row.
    "GET /api/imports/5": () => (reloads++ === 0 ? withRows({})() : withRows({ 52: { suggestion: suggested } })()),
    "POST /api/rules": () => json({ id: 8, text: "SHOP", category_id: 10 }, 201),
  });
  renderAt("/imports/5");
  const shop = await shopRow();
  fireEvent.change(within(shop).getByLabelText("Category"), { target: { value: "10" } });
  fireEvent.click(within(shop).getByRole("checkbox"));
  fireEvent.click(within(shop).getByRole("button", { name: "Add rule" }));
  await screen.findByText("Rule added for “SHOP FAKE”.");
  await new Promise((resolve) => setTimeout(resolve, 0));
  expect((within(shop).getByRole("checkbox") as HTMLInputElement).checked).toBe(false);
});

test("a row still as it was filled follows a new rule; one changed by hand doesn't", async () => {
  const lastTime = { ...suggested, source: "last_time", rule_id: null, rule_text: null };
  let reloads = 0;
  stubWithCategories({
    "GET /api/imports/5": () =>
      reloads++ === 0
        ? withRows({ 52: { suggestion: lastTime }, 53: { suggestion: lastTime } })()
        : withRows({ 52: { suggestion: { ...suggested, category_id: 11 } }, 53: { suggestion: { ...suggested, category_id: 11 } } })(),
    "POST /api/rules": () => json({ id: 8, text: "SHOP", category_id: 11 }, 201),
  });
  renderAt("/imports/5");
  const shop = await shopRow();
  const other = screen.getByText("-€3.00").closest("tr")!;
  // Row 53 is changed by hand to Eating out, then that becomes a rule; row 52 was untouched.
  fireEvent.change(within(other).getByLabelText("Category"), { target: { value: "11" } });
  fireEvent.click(within(shop).getByRole("checkbox"));
  fireEvent.click(within(other).getByRole("button", { name: "Add rule" }));
  await screen.findByText("Rule added for “SHOP FAKE”.");
  await within(shop).findByText("Your rule: SHOP");
  expect((within(shop).getByLabelText("Category") as HTMLSelectElement).value).toBe("11");
  expect((within(shop).getByRole("checkbox") as HTMLInputElement).checked).toBe(false);
  expect(within(other).queryByText("Your rule: SHOP")).toBeTruthy();
});

test("a Bizum row is left to choose by hand and offers no rule", async () => {
  stubApi({ "GET /api/imports/5": withRows({ 52: { bizum: true } }) });
  renderAt("/imports/5");
  const shop = await shopRow();
  expect(within(shop).getByText("Bizum: choose by hand")).toBeTruthy();
  expect((within(shop).getByRole("checkbox") as HTMLInputElement).checked).toBe(false);
  fireEvent.change(within(shop).getByLabelText("Category"), { target: { value: "10" } });
  expect(within(shop).queryByLabelText(/Always use/)).toBeNull();
});

test("an unticked suggested row stays unticked after confirming others", async () => {
  stubWithCategories({ "GET /api/imports/5": withRows({ 52: { suggestion: suggested }, 53: { suggestion: suggested } }) });
  renderAt("/imports/5");
  const shop = await shopRow();
  fireEvent.click(within(shop).getByRole("checkbox"));
  fireEvent.click(screen.getByRole("button", { name: "Confirm 1 row" }));
  await screen.findByRole("button", { name: "Confirm 0 rows" });
  await new Promise((resolve) => setTimeout(resolve, 0));
  expect((within(shop).getByRole("checkbox") as HTMLInputElement).checked).toBe(false);
});

test("Spanish reads naturally", async () => {
  await i18n.changeLanguage("es");
  stubApi();
  renderAt("/imports/5");
  expect(await screen.findByText("Quedan 2 de 3 filas por revisar")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Deshacer la importación" })).toBeTruthy();
});

// Own transfers (#137)
const pairRow = { row_id: 77, entry_id: null, account_id: 2, date: "2026-03-03", label: "TRANSFER FROM BANK" };
const matched = { template: "transfer", category_id: null, to_account_id: 2, source: "transfer_match", rule_id: null, rule_text: null, pair: pairRow };

async function transferRow() {
  const shop = (await screen.findByText("CARD ****1234")).closest("tr")!;
  await within(shop).findByRole("option", { name: "Savings" });
  return shop;
}

async function confirmed(calls: Call[]) {
  fireEvent.click(screen.getByRole("button", { name: "Confirm 1 row" }));
  await screen.findByRole("button", { name: "Confirm 0 rows" });
  return JSON.parse(calls.find((c) => c.path === "/api/imports/5/confirm")!.body as string);
}

test("a matched transfer fills its row, says what it matches, and confirm sends the pair", async () => {
  const calls = stubApi({ "GET /api/imports/5": withRows({ 52: { suggestion: matched } }) });
  renderAt("/imports/5");
  const shop = await transferRow();
  expect((within(shop).getByLabelText("Other account") as HTMLSelectElement).value).toBe("2");
  expect(within(shop).getByText("Matches the Mar 3, 2026 row: TRANSFER FROM BANK")).toBeTruthy();
  expect(await confirmed(calls)).toEqual({ rows: [{ row_id: 52, template: "transfer", to_account_id: 2, pair_row_id: 77 }] });
});

test("choosing the account by hand drops the pair", async () => {
  const calls = stubApi({ "GET /api/imports/5": withRows({ 52: { suggestion: matched } }) });
  renderAt("/imports/5");
  const shop = await transferRow();
  fireEvent.change(within(shop).getByLabelText("Other account"), { target: { value: "2" } });
  expect(within(shop).queryByText(/Matches the/)).toBeNull();
  expect(await confirmed(calls)).toEqual({ rows: [{ row_id: 52, template: "transfer", to_account_id: 2 }] });
});

test("a tie asks to choose, and the pair chosen by hand is sent", async () => {
  const entryPair = { row_id: null, entry_id: 30, account_id: 2, date: "2026-03-01", label: null };
  const calls = stubApi({
    "GET /api/imports/5": withRows({ 52: { several_pairs: true } }),
    "GET /api/imports/5/rows/52/pairs": () => json([pairRow, entryPair]),
  });
  renderAt("/imports/5");
  const shop = await shopRow();
  expect(within(shop).getByText("Matches more than one row: choose")).toBeTruthy();
  fireEvent.click(within(shop).getByRole("button", { name: "Pair with" }));
  const picker = await within(shop).findByRole("combobox", { name: "Pair with" });
  expect(within(picker).getAllByRole("option").map((o) => o.textContent)).toEqual([
    "Choose the other side",
    "Savings · Matches the Mar 3, 2026 row: TRANSFER FROM BANK",
    "Savings · Matches the Mar 1, 2026 transfer in the journal",
  ]);
  fireEvent.change(picker, { target: { value: "entry-30" } });
  expect((within(shop).getByLabelText("Kind of entry") as HTMLSelectElement).value).toBe("transfer");
  expect(await confirmed(calls)).toEqual({ rows: [{ row_id: 52, template: "transfer", to_account_id: 2, pair_entry_id: 30 }] });
});

test("with nothing to pair with, the row says it waits", async () => {
  stubApi({ "GET /api/imports/5/rows/52/pairs": () => json([]) });
  renderAt("/imports/5");
  const shop = await shopRow();
  fireEvent.change(within(shop).getByLabelText("Kind of entry"), { target: { value: "transfer" } });
  fireEvent.click(within(shop).getByRole("button", { name: "Pair with" }));
  expect((await within(shop).findByRole("status")).textContent).toBe("Nothing to pair with yet: it waits for the other import");
});

test("the list takes the focus, and a leg picked on one row isn't offered on another", async () => {
  stubApi({
    "GET /api/imports/5": withRows({ 52: { several_pairs: true }, 53: { several_pairs: true, conflict_with_id: null } }),
    "GET /api/imports/5/rows/52/pairs": () => json([pairRow]),
    "GET /api/imports/5/rows/53/pairs": () => json([pairRow]),
  });
  renderAt("/imports/5");
  const [first, second] = (await screen.findAllByText("Matches more than one row: choose")).map((text) => text.closest("tr")!);
  fireEvent.click(within(first).getByRole("button", { name: "Pair with" }));
  const picker = await within(first).findByRole("combobox", { name: "Pair with" });
  expect(document.activeElement).toBe(picker);
  fireEvent.change(picker, { target: { value: "row-77" } });
  fireEvent.click(within(second).getByRole("button", { name: "Pair with" }));
  expect((await within(second).findByRole("status")).textContent).toBe("Already paired on another row");
});

test("a list that reappears on another row doesn't take the focus", async () => {
  const otherRow = { ...pairRow, row_id: 78, date: "2026-03-04" };
  stubApi({
    "GET /api/imports/5": withRows({ 52: { several_pairs: true }, 53: { several_pairs: true, conflict_with_id: null } }),
    "GET /api/imports/5/rows/52/pairs": () => json([pairRow, otherRow]),
    "GET /api/imports/5/rows/53/pairs": () => json([pairRow]),
  });
  renderAt("/imports/5");
  const [first, second] = (await screen.findAllByText("Matches more than one row: choose")).map((text) => text.closest("tr")!);
  fireEvent.click(within(first).getByRole("button", { name: "Pair with" }));
  const picker = await within(first).findByRole("combobox", { name: "Pair with" });
  fireEvent.change(picker, { target: { value: "row-77" } });
  fireEvent.click(within(second).getByRole("button", { name: "Pair with" }));
  await within(second).findByRole("status");
  picker.focus();
  fireEvent.change(picker, { target: { value: "row-78" } });
  await within(second).findByRole("combobox", { name: "Pair with" });
  expect(document.activeElement).toBe(picker);
});

const tiedTransfer = { 52: { several_pairs: true } };

async function tieAsTransferToSavings(pairs: unknown[]) {
  const calls = stubApi({
    "GET /api/imports/5": withRows(tiedTransfer),
    "GET /api/imports/5/rows/52/pairs": () => json(pairs),
  });
  renderAt("/imports/5");
  const shop = await shopRow();
  fireEvent.change(within(shop).getByLabelText("Kind of entry"), { target: { value: "transfer" } });
  fireEvent.change(within(shop).getByLabelText("Other account"), { target: { value: "2" } });
  fireEvent.click(screen.getByRole("button", { name: "Confirm 1 row" }));
  return { calls, shop };
}

test("a tied row confirmed as a transfer to a candidate's account asks, and Pair opens Pair with", async () => {
  const { calls, shop } = await tieAsTransferToSavings([pairRow]);
  expect((await within(shop).findByRole("alert")).textContent).toContain("pair it with the transfer instead?");
  expect(calls.some((c) => c.path === "/api/imports/5/confirm")).toBe(false);
  fireEvent.click(within(shop).getByRole("button", { name: "Pair" }));
  const picker = await within(shop).findByRole("combobox", { name: "Pair with" });
  fireEvent.change(picker, { target: { value: "row-77" } });
  expect(within(shop).queryByRole("alert")).toBeNull();
});

test("the warning shows when the Pair with list is already open", async () => {
  const calls = stubApi({
    "GET /api/imports/5": withRows(tiedTransfer),
    "GET /api/imports/5/rows/52/pairs": () => json([pairRow]),
  });
  renderAt("/imports/5");
  const shop = await shopRow();
  fireEvent.change(within(shop).getByLabelText("Kind of entry"), { target: { value: "transfer" } });
  fireEvent.click(within(shop).getByRole("button", { name: "Pair with" }));
  await within(shop).findByRole("combobox", { name: "Pair with" });
  fireEvent.change(within(shop).getByLabelText("Other account"), { target: { value: "2" } });
  fireEvent.click(screen.getByRole("button", { name: "Confirm 1 row" }));
  expect((await within(shop).findByRole("alert")).textContent).toContain("pair it with the transfer instead?");
  expect(calls.some((c) => c.path === "/api/imports/5/confirm")).toBe(false);
});

test("changing the row clears the warning and the Add as new answer", async () => {
  const calls = stubApi({
    "GET /api/imports/5": withRows(tiedTransfer),
    "GET /api/imports/5/rows/52/pairs": () => json([pairRow, { ...pairRow, row_id: 78, account_id: 3 }]),
  });
  renderAt("/imports/5");
  const shop = await shopRow();
  fireEvent.change(within(shop).getByLabelText("Kind of entry"), { target: { value: "transfer" } });
  fireEvent.change(within(shop).getByLabelText("Other account"), { target: { value: "2" } });
  fireEvent.click(screen.getByRole("button", { name: "Confirm 1 row" }));
  await within(shop).findByRole("alert");
  fireEvent.change(within(shop).getByLabelText("Other account"), { target: { value: "3" } });
  expect(within(shop).queryByRole("alert")).toBeNull();
  // Add as new for account 2, then back to 2 after a change: asked again.
  fireEvent.change(within(shop).getByLabelText("Other account"), { target: { value: "2" } });
  fireEvent.click(screen.getByRole("button", { name: "Confirm 1 row" }));
  fireEvent.click(await within(shop).findByRole("button", { name: "Add as new" }));
  await screen.findByRole("button", { name: "Confirm 0 rows" });
  expect(calls.filter((c) => c.path === "/api/imports/5/confirm")).toHaveLength(1);
});

test("Add as new confirms the transfer without a pair", async () => {
  const { calls, shop } = await tieAsTransferToSavings([pairRow, { ...pairRow, row_id: 78 }]);
  expect((await within(shop).findByRole("alert")).textContent).toContain("one of 2 transfers");
  fireEvent.click(within(shop).getByRole("button", { name: "Add as new" }));
  await screen.findByRole("button", { name: "Confirm 0 rows" });
  expect(JSON.parse(calls.find((c) => c.path === "/api/imports/5/confirm")!.body as string)).toEqual({
    rows: [{ row_id: 52, template: "transfer", to_account_id: 2 }],
  });
});

test("a tied row confirmed with a category, or to an account with no candidates, asks nothing", async () => {
  const { calls } = await tieAsTransferToSavings([{ ...pairRow, account_id: 3 }]);
  await screen.findByRole("button", { name: "Confirm 0 rows" });
  expect(calls.some((c) => c.path === "/api/imports/5/confirm")).toBe(true);
  expect(screen.queryByRole("alert")).toBeNull();
});

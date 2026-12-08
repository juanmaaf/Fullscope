import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { MemoryRouter, Route, Routes } from "react-router";
import type { Category } from "./categories";
import { EditEntry, EntryForm, type Entry } from "./entries";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const accounts = [
  { id: 1, name: "Bank", type: "cash", kind: "asset", currency: "EUR" },
  { id: 2, name: "Savings", type: "cash", kind: "asset", currency: "EUR" },
  { id: 3, name: "Dollars", type: "cash", kind: "asset", currency: "USD" },
];
const categories: Category[] = [
  { id: 10, default_key: "groceries", name: null, parent_code: "602", hidden: false, posting_count: 0 },
  { id: 11, default_key: null, name: "Old", parent_code: "629", hidden: true, posting_count: 0 },
  { id: 20, default_key: "salary", name: null, parent_code: "705", hidden: false, posting_count: 0 },
];

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status });
}

// GETs by path; any change gets `changeResponse`.
function stubApi(gets: Record<string, unknown> = {}, changeResponse: Response = json({ id: 99 }, 201)) {
  const all: Record<string, unknown> = { "/api/accounts": accounts, "/api/categories": categories, ...gets };
  const fetchMock = vi.fn((path: string, init?: RequestInit) =>
    Promise.resolve(init?.method ? changeResponse : path in all ? json(all[path]) : json([])),
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function renderForm(ui: React.ReactNode) {
  render(
    <MemoryRouter initialEntries={["/form"]}>
      <Routes>
        <Route path="/form" element={ui} />
        <Route path="/accounts/:id" element={<p>Account page</p>} />
      </Routes>
    </MemoryRouter>,
  );
}

function sent(fetchMock: ReturnType<typeof stubApi>, method: string): unknown {
  const call = fetchMock.mock.calls.find(([, init]) => init?.method === method);
  return call && JSON.parse(String(call[1]?.body));
}

const type = (label: string | RegExp, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });

test("an expense posts the form for the account it was opened from, then returns to it", async () => {
  const fetchMock = stubApi();
  renderForm(<EntryForm accountId={2} />);
  await screen.findByRole("option", { name: "Groceries" });
  type("Date", "2026-03-05");
  type("Amount in EUR", "12.34");
  type("Note (optional)", "Market");
  fireEvent.click(screen.getByRole("button", { name: "Save entry" }));
  expect(await screen.findByText("Account page")).toBeTruthy();
  expect(sent(fetchMock, "POST")).toEqual({
    template: "expense",
    date: "2026-03-05",
    note: "Market",
    account_id: 2,
    amount: "12.34",
    category_id: 10,
  });
});

const ana = { id: 4, name: "Ana", type: "person", kind: "asset", currency: "EUR" };
const usd = { id: 5, name: "Bob", type: "person", kind: "asset", currency: "USD" };
const withPeople = { "/api/accounts": [...accounts, ana, usd] };

test("a split posts the total, my share and category, and each person's share", async () => {
  const fetchMock = stubApi(withPeople);
  renderForm(<EntryForm accountId={1} />);
  await screen.findByRole("option", { name: "Groceries" });
  fireEvent.click(screen.getByLabelText("Split"));
  expect(screen.queryByRole("option", { name: "Bob" })).toBeNull(); // another currency
  type("Date", "2026-03-05");
  type("Total paid, in EUR", "60.00");
  type("Category of my share", "10");
  type("My share, in EUR", "30.00");
  type("Person", "4");
  type("Share", "30.00");
  fireEvent.click(screen.getByRole("button", { name: "Save entry" }));
  expect(await screen.findByText("Account page")).toBeTruthy();
  expect(sent(fetchMock, "POST")).toEqual({
    template: "split",
    date: "2026-03-05",
    note: "",
    account_id: 1,
    amount: "60.00",
    category_id: 10,
    split: { even: false, my_share: "30.00", people: [{ account_id: 4, amount: "30.00" }] },
  });
});

test("an even split asks for no amounts; with no category I'm not in it", async () => {
  const fetchMock = stubApi(withPeople);
  renderForm(<EntryForm accountId={1} />);
  await screen.findByRole("option", { name: "Groceries" });
  fireEvent.click(screen.getByLabelText("Split"));
  type("Total paid, in EUR", "10.00");
  fireEvent.click(screen.getByLabelText("Split evenly"));
  expect(screen.queryByLabelText("Share")).toBeNull();
  expect(screen.queryByLabelText("My share, in EUR")).toBeNull();
  type("Person", "4");
  fireEvent.click(screen.getByRole("button", { name: "Save entry" }));
  await screen.findByText("Account page");
  expect(sent(fetchMock, "POST")).toMatchObject({ template: "split", amount: "10.00", split: { even: true, people: [{ account_id: 4 }] } });
  expect(sent(fetchMock, "POST")).not.toHaveProperty("category_id");
});

test("a split reopens with its shares, and without people it points to the accounts page", async () => {
  stubApi(withPeople);
  const entry: Entry = {
    id: 7, template: "split", date: "2026-03-05", note: null, account_id: 1, amount: "60.00", category_id: 10, to_account_id: null, to_amount: null,
    split: { my_share: "30.00", people: [{ account_id: 4, amount: "30.00" }] },
  };
  renderForm(<EntryForm entry={entry} />);
  expect((await screen.findByLabelText<HTMLInputElement>("My share, in EUR")).value).toBe("30.00");
  expect(screen.getByLabelText<HTMLSelectElement>("Person").value).toBe("4");
  expect(screen.getByLabelText<HTMLInputElement>("Share").value).toBe("30.00");
  cleanup();
  stubApi();
  renderForm(<EntryForm accountId={1} />);
  await screen.findByRole("option", { name: "Groceries" });
  fireEvent.click(screen.getByLabelText("Split"));
  expect(screen.getByText(/Add a person with an account in EUR first/)).toBeTruthy();
});

test("each template offers only its own kind of category, never a hidden one", async () => {
  stubApi();
  renderForm(<EntryForm />);
  const options = async () => [...(await screen.findByLabelText<HTMLSelectElement>("Category")).options].map((o) => o.text);
  expect(await options()).toEqual(["Groceries"]);
  fireEvent.click(screen.getByLabelText("Income"));
  expect(await options()).toEqual(["Salary"]);
  fireEvent.click(screen.getByLabelText("Refund"));
  expect(await options()).toEqual(["Groceries"]);
});

test("a transfer in one currency asks for one amount", async () => {
  const fetchMock = stubApi();
  renderForm(<EntryForm accountId={1} />);
  await screen.findByRole("option", { name: "Groceries" });
  fireEvent.click(screen.getByLabelText("Transfer"));
  type("To", "2");
  type("Amount in EUR", "500");
  expect(screen.queryByLabelText(/Amount received/)).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Save entry" }));
  await screen.findByText("Account page");
  expect(sent(fetchMock, "POST")).toMatchObject({ template: "transfer", account_id: 1, to_account_id: 2, amount: "500" });
  expect(sent(fetchMock, "POST")).not.toHaveProperty("to_amount");
});

test("a transfer across currencies asks for the amount received too", async () => {
  const fetchMock = stubApi();
  renderForm(<EntryForm accountId={1} />);
  await screen.findByRole("option", { name: "Groceries" });
  fireEvent.click(screen.getByLabelText("Transfer"));
  type("To", "3");
  type("Amount sent, in EUR", "900");
  type("Amount received, in USD", "1000");
  fireEvent.click(screen.getByRole("button", { name: "Save entry" }));
  await screen.findByText("Account page");
  expect(sent(fetchMock, "POST")).toMatchObject({ account_id: 1, to_account_id: 3, amount: "900", to_amount: "1000" });
});

test("a typo in the amount is caught before sending", async () => {
  const fetchMock = stubApi();
  renderForm(<EntryForm />);
  await screen.findByRole("option", { name: "Groceries" });
  type("Amount in EUR", "12,345");
  fireEvent.click(screen.getByRole("button", { name: "Save entry" }));
  expect((await screen.findByRole("alert")).textContent).toBe("Leave out thousands separators: 12500, not 12,500.");
  expect(sent(fetchMock, "POST")).toBeUndefined();
});

test("the server's reason shows when it refuses", async () => {
  stubApi({}, json({ detail: "This currency has 2 decimals at most." }, 422));
  renderForm(<EntryForm />);
  await screen.findByRole("option", { name: "Groceries" });
  type("Amount in EUR", "1");
  fireEvent.click(screen.getByRole("button", { name: "Save entry" }));
  expect((await screen.findByRole("alert")).textContent).toBe("This currency has 2 decimals at most.");
});

test("a date with a balance warns that the balance already includes the entry", async () => {
  stubApi({ "/api/accounts/1/balances": [{ date: "2026-03-05", amount: "1000.00" }] });
  renderForm(<EntryForm accountId={1} />);
  await screen.findByRole("option", { name: "Groceries" });
  type("Date", "2026-03-04");
  expect(screen.queryByText(/already has a balance/)).toBeNull();
  type("Date", "2026-03-05");
  expect((await screen.findByText(/already has a balance/)).textContent).toBe(
    "Bank already has a balance on Mar 5, 2026. That balance includes this entry, so net worth on that date won't change.",
  );
});

const entry: Entry = {
  id: 7,
  template: "expense",
  date: "2026-03-05",
  note: "Market",
  account_id: 1,
  amount: "12.34",
  category_id: 11,
  to_account_id: null,
  to_amount: null,
};

test("editing keeps the template and the hidden category it already uses", async () => {
  const fetchMock = stubApi({ "/api/entries/7": entry }, json(entry));
  renderForm(<EditEntry id="7" />);
  expect(await screen.findByDisplayValue("12.34")).toBeTruthy();
  expect(screen.getByLabelText<HTMLInputElement>("Income").disabled).toBe(true);
  expect(screen.getByLabelText<HTMLSelectElement>("Category").value).toBe("11");
  type("Amount in EUR", "20");
  fireEvent.click(screen.getByRole("button", { name: "Save entry" }));
  await screen.findByText("Account page");
  expect(fetchMock).toHaveBeenCalledWith("/api/entries/7", expect.objectContaining({ method: "PUT" }));
  expect(sent(fetchMock, "PUT")).toMatchObject({ amount: "20", category_id: 11, note: "Market" });
});

test("deleting asks first", async () => {
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
  const fetchMock = stubApi({ "/api/entries/7": entry }, new Response(null, { status: 204 }));
  renderForm(<EditEntry id="7" />);
  fireEvent.click(await screen.findByRole("button", { name: "Delete" }));
  expect(confirm).toHaveBeenCalledWith("Delete this entry?");
  expect(sent(fetchMock, "DELETE")).toBeUndefined();
  confirm.mockReturnValue(true);
  fireEvent.click(screen.getByRole("button", { name: "Delete" }));
  await screen.findByText("Account page");
  expect(fetchMock).toHaveBeenCalledWith("/api/entries/7", expect.objectContaining({ method: "DELETE" }));
});

test("a missing entry says so", async () => {
  vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(json({ detail: "No such entry." }, 404))));
  renderForm(<EditEntry id="404" />);
  expect((await screen.findByRole("heading", { level: 1 })).textContent).toBe("Entry not found");
});

test("a second click on Save while the first is running sends nothing", async () => {
  let reply: (r: Response) => void = () => {};
  const fetchMock = stubApi();
  fetchMock.mockImplementation((path: string, init?: RequestInit) =>
    init?.method ? new Promise<Response>((resolve) => (reply = resolve)) : Promise.resolve(json(path === "/api/accounts" ? accounts : categories)),
  );
  renderForm(<EntryForm accountId={1} />);
  await screen.findByRole("option", { name: "Groceries" });
  type("Amount in EUR", "5");
  fireEvent.click(screen.getByRole("button", { name: "Save entry" }));
  fireEvent.click(screen.getByRole("button", { name: "Save entry" }));
  reply(json({ id: 99 }, 201));
  expect(await screen.findByText("Account page")).toBeTruthy();
  expect(fetchMock.mock.calls.filter(([, init]) => init?.method === "POST")).toHaveLength(1);
});

test("if the accounts can't load, the form says so", async () => {
  vi.stubGlobal("fetch", vi.fn(() => Promise.reject(new TypeError("offline"))));
  renderForm(<EntryForm />);
  expect(await screen.findByRole("alert")).toBeTruthy();
});

test("with no accounts yet, the form points to Accounts", async () => {
  stubApi({ "/api/accounts": [] });
  renderForm(<EntryForm />);
  expect(await screen.findByRole("link", { name: /go to accounts/i })).toBeTruthy();
});

test("Cancel goes back to the overview when the form wasn't opened from an account", async () => {
  stubApi();
  renderForm(<EntryForm />);
  expect((await screen.findByRole("link", { name: "Cancel" })).getAttribute("href")).toBe("/");
});

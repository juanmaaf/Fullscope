import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { MemoryRouter, Route, Routes } from "react-router";
import { AccountHeader, Accounts, type Account } from "./accounts";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const savings = { id: 1, name: "Savings", type: "cash", kind: "asset" as const, currency: "EUR", latest_balance: { date: "2026-03-31", amount: "1234.56" } };
const mortgage = { id: 2, name: "Home loan", type: "mortgage", kind: "liability", currency: "EUR", latest_balance: { date: "2026-02-28", amount: "150000.00" } };

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status });
}

// GET /api/accounts returns `list`; any change gets `changeResponse`.
function stubApi(list: unknown[], changeResponse: Response = new Response(null, { status: 204 })) {
  const fetchMock = vi.fn((_path: string, init?: RequestInit) =>
    Promise.resolve(init?.method && init.method !== "GET" ? changeResponse : json(list)),
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function section(title: string): HTMLElement {
  return screen.getByRole("heading", { name: title }).parentElement!;
}

test("groups accounts into assets and liabilities, with type and currency", async () => {
  stubApi([savings, mortgage]);
  render(<Accounts />, { wrapper: MemoryRouter });
  await screen.findByText("Savings");
  expect(within(section("Assets")).getByText("Bank account in EUR")).toBeTruthy();
  expect(within(section("Liabilities")).getByText("Mortgage in EUR")).toBeTruthy();
});

test("asks for the latest balances as of the browser's today", async () => {
  vi.useFakeTimers({ now: new Date(2026, 2, 31, 23, 30), toFake: ["Date"] });
  const fetchMock = stubApi([]);
  render(<Accounts />, { wrapper: MemoryRouter });
  vi.useRealTimers();
  await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledWith("/api/accounts?on=2026-03-31"));
});

test("shows each latest balance with its date; a liability's says owed", async () => {
  stubApi([savings, mortgage]);
  render(<Accounts />, { wrapper: MemoryRouter });
  await screen.findByText("Savings");
  const assets = within(section("Assets"));
  expect(assets.getByText("€1,234.56")).toBeTruthy();
  expect(assets.getByText("on Mar 31, 2026")).toBeTruthy();
  const liabilities = within(section("Liabilities"));
  expect(liabilities.getByText("€150,000.00")).toBeTruthy();
  expect(liabilities.getByText("owed on Feb 28, 2026")).toBeTruthy();
});

test("people are listed apart, each saying who owes whom", async () => {
  const person = (id: number, name: string, amount: string) => ({ id, name, type: "person", kind: "asset", currency: "EUR", latest_balance: { date: "2026-03-09", amount } });
  stubApi([savings, person(3, "Ana", "30.00"), person(4, "Bea", "-20.00"), person(5, "Carla", "0.00")]);
  render(<Accounts />, { wrapper: MemoryRouter });
  await screen.findByText("Ana");
  expect(within(section("Assets")).queryByText("Ana")).toBeNull();
  const people = within(section("Balances with people"));
  expect(people.getByText("€30.00")).toBeTruthy();
  expect(people.getByText("owes you, Mar 9, 2026")).toBeTruthy();
  expect(people.getByText("€20.00").className).toContain("text-liability");
  expect(people.getByText("you owe, Mar 9, 2026")).toBeTruthy();
  expect(people.getByText("settled, Mar 9, 2026")).toBeTruthy();
});

test("with no people, the section says how to start", async () => {
  stubApi([savings]);
  render(<Accounts />, { wrapper: MemoryRouter });
  await screen.findByText("Savings");
  expect(within(section("Balances with people")).getByText("No one yet. Add a person to track what you lend and owe.")).toBeTruthy();
});

test("an account without balances says so", async () => {
  stubApi([{ ...savings, latest_balance: null }]);
  render(<Accounts />, { wrapper: MemoryRouter });
  expect(await screen.findByText("No balance yet")).toBeTruthy();
});

test("empty lists say so", async () => {
  stubApi([]);
  render(<Accounts />, { wrapper: MemoryRouter });
  expect(await screen.findByText("No assets yet.")).toBeTruthy();
  expect(screen.getByText("No liabilities yet.")).toBeTruthy();
});

test("the add form has its own heading", () => {
  stubApi([]);
  render(<Accounts />, { wrapper: MemoryRouter });
  const form = section("Add an account");
  expect(within(form).getByRole("button", { name: "Add account" })).toBeTruthy();
});

test("adds an account and opens its page", async () => {
  const fetchMock = stubApi([], json(savings, 201));
  render(
    <MemoryRouter initialEntries={["/accounts"]}>
      <Routes>
        <Route path="/accounts" element={<Accounts />} />
        <Route path="/accounts/:id" element={<p>Account page</p>} />
      </Routes>
    </MemoryRouter>,
  );
  fireEvent.change(screen.getByLabelText("New account name"), { target: { value: "Savings" } });
  fireEvent.change(screen.getByLabelText("Currency"), { target: { value: "EUR" } });
  fireEvent.click(screen.getByRole("button", { name: "Add account" }));
  expect(await screen.findByText("Account page")).toBeTruthy();
  const [path, init] = fetchMock.mock.calls[1];
  expect(path).toBe("/api/accounts");
  expect(JSON.parse(init!.body as string)).toEqual({ name: "Savings", type: "cash", currency: "EUR" });
});

test("shows why a change failed", async () => {
  stubApi([], json({ detail: "An account named 'Savings' already exists." }, 409));
  render(<Accounts />, { wrapper: MemoryRouter });
  fireEvent.change(screen.getByLabelText("New account name"), { target: { value: "Savings" } });
  fireEvent.change(screen.getByLabelText("Currency"), { target: { value: "EUR" } });
  fireEvent.click(screen.getByRole("button", { name: "Add account" }));
  expect((await screen.findByRole("alert")).textContent).toBe("An account named 'Savings' already exists.");
});

test("list rows have no Edit or Delete: those are on the account page", async () => {
  stubApi([savings]);
  render(<Accounts />, { wrapper: MemoryRouter });
  await screen.findByText("Savings");
  expect(screen.queryByRole("button", { name: "Edit" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Delete" })).toBeNull();
});

// The account page header (#52), on /accounts/1, with the accounts page behind it.
function renderHeader(changeResponse: Response, error = "", account: Account = savings) {
  const fetchMock = stubApi([], changeResponse);
  const onChange = vi.fn(async (request: Promise<Response>) => (await request).ok);
  render(
    <MemoryRouter initialEntries={["/accounts/1"]}>
      <Routes>
        <Route path="/accounts" element={<p>Accounts page</p>} />
        <Route path="/accounts/:id" element={<AccountHeader account={account} error={error} onChange={onChange} />} />
      </Routes>
    </MemoryRouter>,
  );
  return { fetchMock, onChange };
}

test("the header names the account, its type and currency", () => {
  renderHeader(json(savings));
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Savings");
  expect(screen.getByText("Bank account in EUR")).toBeTruthy();
});

test("a cancelled delete deletes nothing", () => {
  const { fetchMock } = renderHeader(new Response(null, { status: 204 }));
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
  fireEvent.click(screen.getByRole("button", { name: "Delete" }));
  expect(confirm).toHaveBeenCalledWith('Delete "Savings" and all its balances?');
  expect(fetchMock).not.toHaveBeenCalled();
});

test("a confirmed delete returns to the accounts page", async () => {
  const { fetchMock } = renderHeader(new Response(null, { status: 204 }));
  vi.spyOn(window, "confirm").mockReturnValue(true);
  fireEvent.click(screen.getByRole("button", { name: "Delete" }));
  expect(await screen.findByText("Accounts page")).toBeTruthy();
  expect(fetchMock).toHaveBeenCalledWith("/api/accounts/1", { method: "DELETE" });
});

test("a failed delete stays on the account page", async () => {
  const { onChange } = renderHeader(json({ detail: "No such account." }, 404));
  vi.spyOn(window, "confirm").mockReturnValue(true);
  fireEvent.click(screen.getByRole("button", { name: "Delete" }));
  await vi.waitFor(() => expect(onChange).toHaveBeenCalled());
  expect(await onChange.mock.results[0].value).toBe(false); // the delete has finished, and failed
  await new Promise((resolve) => setTimeout(resolve)); // let remove() act on that result
  expect(screen.queryByText("Accounts page")).toBeNull();
});

test("edits the name and type in place", async () => {
  const { fetchMock } = renderHeader(json(savings));
  fireEvent.click(screen.getByRole("button", { name: "Edit" }));
  fireEvent.change(screen.getByLabelText("Name"), { target: { value: "Rainy day" } });
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
  await vi.waitFor(() => expect(screen.queryByRole("button", { name: "Save" })).toBeNull());
  const [path, init] = fetchMock.mock.calls[0];
  expect(path).toBe("/api/accounts/1");
  expect(init?.method).toBe("PATCH");
  expect(JSON.parse(init!.body as string)).toEqual({ name: "Rainy day", type: "cash" });
});

test("the header shows why a change failed", () => {
  renderHeader(json(savings), "An account named 'Savings' already exists.");
  expect(screen.getByRole("alert").textContent).toBe("An account named 'Savings' already exists.");
});

test("each account links to its page", async () => {
  stubApi([savings]);
  render(<Accounts />, { wrapper: MemoryRouter });
  const link = await screen.findByRole("link", { name: "Savings" });
  expect(link.getAttribute("href")).toBe("/accounts/1");
});

test("a new account starts with the base currency", () => {
  stubApi([]);
  render(<Accounts base="EUR" />, { wrapper: MemoryRouter });
  expect((screen.getByLabelText("Currency") as HTMLInputElement).value).toBe("EUR");
});

test("without a base currency the currency starts empty, with a hint", () => {
  stubApi([]);
  render(<Accounts />, { wrapper: MemoryRouter });
  const currency = screen.getByLabelText("Currency") as HTMLInputElement;
  expect(currency.placeholder).toBe("Currency, e.g. EUR");
  expect(currency.value).toBe("");
});

test("the currency follows a base currency that arrives later", () => {
  stubApi([]);
  const { rerender } = render(<Accounts />, { wrapper: MemoryRouter });
  rerender(<Accounts base="EUR" />);
  expect((screen.getByLabelText("Currency") as HTMLInputElement).value).toBe("EUR");
});

const fund: Account = { id: 1, name: "World fund", type: "investment", kind: "asset", currency: "EUR", isin: "IE00B0000001", units: "12.5" };

test("a new fund takes an ISIN and units; a bank account doesn't ask", async () => {
  const fetchMock = stubApi([], json(fund, 201));
  render(<Accounts base="EUR" />, { wrapper: MemoryRouter });
  expect(screen.queryByLabelText("ISIN (optional)")).toBeNull();
  fireEvent.change(screen.getByLabelText("New account name"), { target: { value: "World fund" } });
  fireEvent.change(screen.getByRole("combobox"), { target: { value: "investment" } });
  fireEvent.change(screen.getByLabelText("ISIN (optional)"), { target: { value: "IE00B0000001" } });
  fireEvent.change(screen.getByLabelText("Units (optional)"), { target: { value: "12,5" } });
  fireEvent.click(screen.getByRole("button", { name: "Add account" }));
  expect((await screen.findByRole("alert")).textContent).toContain("12");
  expect(fetchMock).not.toHaveBeenCalledWith("/api/accounts", expect.anything());
  fireEvent.change(screen.getByLabelText("Units (optional)"), { target: { value: "12.5" } });
  fireEvent.click(screen.getByRole("button", { name: "Add account" }));
  await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledWith("/api/accounts", expect.anything()));
  const init = fetchMock.mock.calls.find(([path]) => path === "/api/accounts")![1];
  expect(JSON.parse(init!.body as string)).toEqual({ name: "World fund", type: "investment", currency: "EUR", isin: "IE00B0000001", units: "12.5" });
});

test("a fund's header shows its ISIN and units, and Edit can clear them", async () => {
  const { fetchMock } = renderHeader(json(fund), "", fund);
  expect(screen.getByText("ISIN IE00B0000001")).toBeTruthy();
  expect(screen.getByText("Units: 12.5")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Edit" }));
  fireEvent.change(screen.getByLabelText("Units (optional)"), { target: { value: "" } });
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
  await vi.waitFor(() => expect(fetchMock).toHaveBeenCalled());
  expect(JSON.parse(fetchMock.mock.calls[0][1]!.body as string)).toEqual({ name: "World fund", type: "investment", isin: "IE00B0000001", units: "" });
});

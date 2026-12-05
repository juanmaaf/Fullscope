import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { MemoryRouter } from "react-router";
import { Accounts } from "./accounts";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const savings = { id: 1, name: "Savings", type: "cash", kind: "asset", currency: "EUR" };
const mortgage = { id: 2, name: "Home loan", type: "mortgage", kind: "liability", currency: "EUR" };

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

test("groups accounts into assets and liabilities", async () => {
  stubApi([savings, mortgage]);
  render(<Accounts />, { wrapper: MemoryRouter });
  await screen.findByText(/Savings/);
  expect(within(section("Assets")).getByText("Savings · Cash · EUR")).toBeTruthy();
  expect(within(section("Liabilities")).getByText("Home loan · Mortgage · EUR")).toBeTruthy();
});

test("adds an account and reloads the list", async () => {
  const fetchMock = stubApi([], json(savings, 201));
  render(<Accounts />, { wrapper: MemoryRouter });
  fireEvent.change(screen.getByLabelText("New account name"), { target: { value: "Savings" } });
  fireEvent.change(screen.getByLabelText("Currency"), { target: { value: "EUR" } });
  fireEvent.click(screen.getByRole("button", { name: "Add account" }));
  await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(3));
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

test("deletes only after confirmation", async () => {
  const fetchMock = stubApi([savings]);
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
  render(<Accounts />, { wrapper: MemoryRouter });
  fireEvent.click(await screen.findByRole("button", { name: "Delete" }));
  expect(confirm).toHaveBeenCalledWith('Delete "Savings" and all its balances?');
  expect(fetchMock).toHaveBeenCalledTimes(1);

  confirm.mockReturnValue(true);
  fireEvent.click(screen.getByRole("button", { name: "Delete" }));
  await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledWith("/api/accounts/1", { method: "DELETE" }));
});

test("edits the name and type in place", async () => {
  const fetchMock = stubApi([savings], json(savings));
  render(<Accounts />, { wrapper: MemoryRouter });
  fireEvent.click(await screen.findByRole("button", { name: "Edit" }));
  fireEvent.change(screen.getByLabelText("Name"), { target: { value: "Rainy day" } });
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
  await vi.waitFor(() => expect(screen.queryByRole("button", { name: "Save" })).toBeNull());
  const [path, init] = fetchMock.mock.calls[1];
  expect(path).toBe("/api/accounts/1");
  expect(init?.method).toBe("PATCH");
  expect(JSON.parse(init!.body as string)).toEqual({ name: "Rainy day", type: "cash" });
});

test("each account links to its page", async () => {
  stubApi([savings]);
  render(<Accounts />, { wrapper: MemoryRouter });
  const link = await screen.findByRole("link", { name: "Savings · Cash · EUR" });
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
  rerender(<Accounts base="EUR" />, { wrapper: MemoryRouter });
  expect((screen.getByLabelText("Currency") as HTMLInputElement).value).toBe("EUR");
});

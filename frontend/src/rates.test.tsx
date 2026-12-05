import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { MemoryRouter } from "react-router";
import { BaseCurrencyPrompt, Rates } from "./rates";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status });
}

// GET /api/rates returns `list`, GET /api/accounts `accounts`; any change gets `changeResponse`.
function stubApi(list: unknown[], changeResponse: Response = json({}), accounts: unknown[] = []) {
  const fetchMock = vi.fn((path: string, init?: RequestInit) => {
    if (init?.method && init.method !== "GET") return Promise.resolve(changeResponse);
    return Promise.resolve(json(path === "/api/accounts" ? accounts : list));
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

test("sets the base currency, then reports back", async () => {
  const fetchMock = stubApi([], json({ code: "EUR" }));
  const onSet = vi.fn();
  render(<BaseCurrencyPrompt onSet={onSet} />, { wrapper: MemoryRouter });
  fireEvent.change(screen.getByLabelText("Base currency"), { target: { value: "EUR" } });
  fireEvent.click(screen.getByRole("button", { name: "Set" }));
  await vi.waitFor(() => expect(onSet).toHaveBeenCalled());
  expect(fetchMock).toHaveBeenCalledWith("/api/base-currency", expect.objectContaining({ method: "PUT", body: '{"code":"EUR"}' }));
});

test("the base currency prompt points a restore to Settings", () => {
  stubApi([]);
  render(<BaseCurrencyPrompt onSet={vi.fn()} />, { wrapper: MemoryRouter });
  expect(screen.getByText(/Restoring a backup\?/)).toBeTruthy();
  expect(screen.getByRole("link", { name: "Import it in Settings instead." }).getAttribute("href")).toBe("/settings");
});

test("groups rates by currency, newest first, against the base currency", async () => {
  stubApi([
    { currency: "GBP", date: "2026-01-31", rate: "1.17" },
    { currency: "USD", date: "2026-02-28", rate: "0.93" },
    { currency: "USD", date: "2026-01-31", rate: "0.92" },
  ]);
  render(<Rates base="EUR" />);
  const usd = (await screen.findByRole("heading", { name: "USD" })).parentElement!;
  const rows = within(usd).getAllByRole("listitem").map((row) => row.textContent);
  expect(rows).toEqual(["Feb 28, 20261 USD = 0.93 EURDelete", "Jan 31, 20261 USD = 0.92 EURDelete"]);
  const headings = screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent);
  expect(headings).toEqual(["GBP", "USD"]);
});

test("explains what a rate means, with the base currency", () => {
  stubApi([]);
  render(<Rates base="EUR" />);
  expect(screen.getByText("1 USD = 0.92 EUR means each USD is worth 0.92 EUR from that date until the next rate.")).toBeTruthy();
});

test("lists currencies used by accounts with no rate as missing", async () => {
  const accounts = [
    { id: 1, name: "Savings", type: "cash", kind: "asset", currency: "EUR" },
    { id: 2, name: "Broker", type: "investment", kind: "asset", currency: "USD" },
    { id: 3, name: "Zurich flat", type: "property", kind: "asset", currency: "CHF" },
    { id: 4, name: "London", type: "cash", kind: "asset", currency: "GBP" },
  ];
  stubApi([{ currency: "USD", date: "2026-01-31", rate: "0.92" }], json({}), accounts);
  render(<Rates base="EUR" />);
  expect(await screen.findByText("No rate yet for CHF, GBP. Accounts in a currency without a rate are left out of net worth.")).toBeTruthy();
});

test("when the rates can't load, no currency is called missing", async () => {
  const usd = { id: 2, name: "Broker", type: "investment", kind: "asset", currency: "USD" };
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) => Promise.resolve(path === "/api/accounts" ? json([usd]) : json({}, 500))),
  );
  render(<Rates base="EUR" />);
  expect((await screen.findByRole("alert")).textContent).toBe("Can't reach the Fullscope server.");
  expect(screen.queryByText(/No rate yet/)).toBeNull();
});

test("no rates says so", async () => {
  stubApi([]);
  render(<Rates base="EUR" />);
  expect(await screen.findByText("No exchange rates yet.")).toBeTruthy();
});

test("deletes a rate only after confirmation", async () => {
  const fetchMock = stubApi([{ currency: "USD", date: "2026-01-31", rate: "0.92" }]);
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
  render(<Rates base="EUR" />);
  fireEvent.click(await screen.findByRole("button", { name: "Delete" }));
  expect(confirm).toHaveBeenCalledWith("Delete the USD rate of Jan 31, 2026?");
  expect(fetchMock).not.toHaveBeenCalledWith("/api/rates/USD/2026-01-31", { method: "DELETE" });
  confirm.mockReturnValue(true);
  fireEvent.click(screen.getByRole("button", { name: "Delete" }));
  await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledWith("/api/rates/USD/2026-01-31", { method: "DELETE" }));
});

test("saves the rate as typed, as a string", async () => {
  const fetchMock = stubApi([]);
  render(<Rates base="EUR" />);
  fireEvent.change(screen.getByLabelText("Rate currency"), { target: { value: "USD" } });
  fireEvent.change(screen.getByLabelText("Rate date"), { target: { value: "2026-01-31" } });
  fireEvent.change(screen.getByLabelText("Rate in EUR"), { target: { value: "0.9200" } });
  fireEvent.click(screen.getByRole("button", { name: "Save rate" }));
  await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledWith("/api/rates/USD/2026-01-31", expect.anything()));
  const [, init] = fetchMock.mock.calls.find(([path]) => path === "/api/rates/USD/2026-01-31")!;
  expect(init?.body).toBe('{"rate":"0.9200"}');
});

test("a negative rate is refused before anything is sent", async () => {
  const fetchMock = stubApi([]);
  render(<Rates base="EUR" />);
  fireEvent.change(screen.getByLabelText("Rate currency"), { target: { value: "USD" } });
  fireEvent.change(screen.getByLabelText("Rate in EUR"), { target: { value: "-0.92" } });
  fireEvent.click(screen.getByRole("button", { name: "Save rate" }));
  expect((await screen.findByRole("alert")).textContent).toBe("A rate must be more than 0.");
  expect(fetchMock).toHaveBeenCalledTimes(2); // only the initial lists of rates and accounts
});

test("shows why a rate was rejected", async () => {
  stubApi([], json({ detail: "A rate must be more than 0." }, 422));
  render(<Rates base="EUR" />);
  fireEvent.change(screen.getByLabelText("Rate currency"), { target: { value: "USD" } });
  fireEvent.change(screen.getByLabelText("Rate in EUR"), { target: { value: "0" } });
  fireEvent.click(screen.getByRole("button", { name: "Save rate" }));
  expect((await screen.findByRole("alert")).textContent).toBe("A rate must be more than 0.");
});

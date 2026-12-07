import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { Balances, type BalanceAccount } from "./balances";
import i18n from "./i18n";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const savings: BalanceAccount = { id: 1, name: "Savings", kind: "asset", currency: "EUR" };
const mortgage: BalanceAccount = { id: 2, name: "Home loan", kind: "liability", currency: "EUR" };

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status });
}

function stubApi(list: unknown[], changeResponse: Response = json({})) {
  const fetchMock = vi.fn((_path: string, init?: RequestInit) =>
    Promise.resolve(init?.method && init.method !== "GET" ? changeResponse : json(list)),
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

test("lists the balances in the server's order, newest first", async () => {
  stubApi([
    { date: "2026-02-28", amount: "1234.50" },
    { date: "2026-01-31", amount: "1000.00" },
  ]);
  render(<Balances account={savings} />);
  const rows = await screen.findAllByRole("listitem");
  expect(rows.map((row) => row.textContent)).toEqual(["Feb 28, 2026€1,234.50Delete", "Jan 31, 2026€1,000.00Delete"]);
});

test("a balance dated after today is marked as not counted yet; today's isn't", async () => {
  vi.useFakeTimers({ now: new Date(2026, 2, 31, 23, 30), toFake: ["Date"] });
  stubApi([
    { date: "2026-04-01", amount: "20.00" },
    { date: "2026-03-31", amount: "10.00" },
  ]);
  render(<Balances account={savings} />);
  const [future, todays] = await screen.findAllByRole("listitem");
  vi.useRealTimers();
  expect(future.textContent).toContain("Not counted yet");
  expect(todays.textContent).not.toContain("Not counted yet");
});

test("no balances says so", async () => {
  stubApi([]);
  render(<Balances account={savings} />);
  expect(await screen.findByText("No balances yet.")).toBeTruthy();
});

test("when the balances can't load, it doesn't claim there are none", async () => {
  vi.stubGlobal("fetch", vi.fn(() => Promise.reject(new TypeError("offline"))));
  render(<Balances account={savings} />);
  expect((await screen.findByRole("alert")).textContent).toBe("Can't reach the Fullscope server.");
  expect(screen.queryByText("No balances yet.")).toBeNull();
});

test("a liability lists amounts owed", () => {
  stubApi([]);
  render(<Balances account={mortgage} />);
  expect(screen.getByRole("heading", { name: "Amounts owed" })).toBeTruthy();
});

test("saves the amount as typed, as a string, on the chosen date", async () => {
  const fetchMock = stubApi([]);
  render(<Balances account={savings} />);
  fireEvent.change(screen.getByLabelText("Date"), { target: { value: "2026-01-31" } });
  fireEvent.change(screen.getByLabelText("Balance (EUR)"), { target: { value: "1234.5" } });
  fireEvent.click(screen.getByRole("button", { name: "Save balance" }));
  await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(3));
  const [path, init] = fetchMock.mock.calls[1];
  expect(path).toBe("/api/accounts/1/balances/2026-01-31");
  expect(init?.method).toBe("PUT");
  expect(init?.body).toBe('{"amount":"1234.5"}');
});

test("in Spanish, an amount typed with a comma is sent with a point", async () => {
  await i18n.changeLanguage("es");
  try {
    const fetchMock = stubApi([]);
    render(<Balances account={savings} />);
    fireEvent.change(screen.getByLabelText("Fecha"), { target: { value: "2026-01-31" } });
    fireEvent.change(screen.getByLabelText("Saldo (EUR)"), { target: { value: "1234,56" } });
    fireEvent.click(screen.getByRole("button", { name: "Guardar saldo" }));
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(3));
    expect(fetchMock.mock.calls[1][1]?.body).toBe('{"amount":"1234.56"}');
  } finally {
    await i18n.changeLanguage("en");
  }
});

test("a thousands separator is refused before anything is sent", async () => {
  const fetchMock = stubApi([]);
  render(<Balances account={savings} />);
  fireEvent.change(screen.getByLabelText("Balance (EUR)"), { target: { value: "12,500" } });
  fireEvent.click(screen.getByRole("button", { name: "Save balance" }));
  expect((await screen.findByRole("alert")).textContent).toBe("Leave out thousands separators: 12500, not 12,500.");
  expect(fetchMock).toHaveBeenCalledTimes(1); // only the initial list
});

test("asks for the amount owed on a liability", () => {
  stubApi([]);
  render(<Balances account={mortgage} />);
  expect(screen.getByLabelText("Amount owed (EUR)")).toBeTruthy();
});

test("shows why an amount was rejected", async () => {
  stubApi([], json({ detail: "This currency has 2 decimals at most." }, 422));
  render(<Balances account={savings} />);
  fireEvent.change(screen.getByLabelText("Balance (EUR)"), { target: { value: "1.234" } });
  fireEvent.click(screen.getByRole("button", { name: "Save balance" }));
  expect((await screen.findByRole("alert")).textContent).toBe("This currency has 2 decimals at most.");
});

test("deletes a balance only after confirmation", async () => {
  const fetchMock = stubApi([{ date: "2026-01-31", amount: "1.00" }]);
  vi.spyOn(window, "confirm").mockReturnValue(true);
  render(<Balances account={savings} />);
  fireEvent.click(await screen.findByRole("button", { name: "Delete" }));
  await vi.waitFor(() =>
    expect(fetchMock).toHaveBeenCalledWith("/api/accounts/1/balances/2026-01-31", { method: "DELETE" }),
  );
});

test("saving or deleting a balance tells the page, so the gaps load again", async () => {
  stubApi([{ date: "2026-01-31", amount: "1000.00" }]);
  vi.spyOn(window, "confirm").mockReturnValue(true);
  const onChange = vi.fn();
  render(<Balances account={savings} onChange={onChange} />);
  fireEvent.change(screen.getByLabelText("Balance (EUR)"), { target: { value: "5" } });
  fireEvent.click(screen.getByRole("button", { name: "Save balance" }));
  await vi.waitFor(() => expect(onChange).toHaveBeenCalledTimes(1));
  fireEvent.click(await screen.findByRole("button", { name: "Delete" }));
  await vi.waitFor(() => expect(onChange).toHaveBeenCalledTimes(2));
});

test("a wallet's balances are counts", async () => {
  vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(new Response(JSON.stringify([{ date: "2026-03-01", amount: "100.00" }])))));
  render(<Balances account={{ id: 1, name: "Wallet", kind: "asset", currency: "EUR" }} as="count" />);
  expect(await screen.findByRole("heading", { name: "Counts" })).toBeTruthy();
  expect(screen.getByLabelText("Count (EUR)")).toBeTruthy();
});

test("a vehicle's balances are values", async () => {
  vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(new Response(JSON.stringify([{ date: "2026-03-01", amount: "20000.00" }])))));
  render(<Balances account={{ id: 1, name: "Car", kind: "asset", currency: "EUR" }} as="value" />);
  expect(await screen.findByRole("heading", { name: "Values" })).toBeTruthy();
  expect(screen.getByLabelText("Value (EUR)")).toBeTruthy();
});

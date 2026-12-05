import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { BaseCurrencyPrompt, Rates } from "./rates";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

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

test("sets the base currency, then reports back", async () => {
  const fetchMock = stubApi([], json({ code: "EUR" }));
  const onSet = vi.fn();
  render(<BaseCurrencyPrompt onSet={onSet} />);
  fireEvent.change(screen.getByLabelText("Base currency"), { target: { value: "EUR" } });
  fireEvent.click(screen.getByRole("button", { name: "Set" }));
  await vi.waitFor(() => expect(onSet).toHaveBeenCalled());
  expect(fetchMock).toHaveBeenCalledWith("/api/base-currency", expect.objectContaining({ method: "PUT", body: '{"code":"EUR"}' }));
});

test("lists rates against the base currency", async () => {
  stubApi([{ currency: "USD", date: "2026-01-31", rate: "0.92" }]);
  render(<Rates base="EUR" />);
  expect(await screen.findByText("Jan 31, 2026 · 1 USD = 0.92 EUR")).toBeTruthy();
});

test("saves the rate as typed, as a string", async () => {
  const fetchMock = stubApi([]);
  render(<Rates base="EUR" />);
  fireEvent.change(screen.getByLabelText("Rate currency"), { target: { value: "USD" } });
  fireEvent.change(screen.getByLabelText("Rate date"), { target: { value: "2026-01-31" } });
  fireEvent.change(screen.getByLabelText("Rate in EUR"), { target: { value: "0.9200" } });
  fireEvent.click(screen.getByRole("button", { name: "Save rate" }));
  await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(3));
  const [path, init] = fetchMock.mock.calls[1];
  expect(path).toBe("/api/rates/USD/2026-01-31");
  expect(init?.body).toBe('{"rate":"0.9200"}');
});

test("a negative rate is refused before anything is sent", async () => {
  const fetchMock = stubApi([]);
  render(<Rates base="EUR" />);
  fireEvent.change(screen.getByLabelText("Rate currency"), { target: { value: "USD" } });
  fireEvent.change(screen.getByLabelText("Rate in EUR"), { target: { value: "-0.92" } });
  fireEvent.click(screen.getByRole("button", { name: "Save rate" }));
  expect((await screen.findByRole("alert")).textContent).toBe("A rate must be more than 0.");
  expect(fetchMock).toHaveBeenCalledTimes(1); // only the initial list
});

test("shows why a rate was rejected", async () => {
  stubApi([], json({ detail: "A rate must be more than 0." }, 422));
  render(<Rates base="EUR" />);
  fireEvent.change(screen.getByLabelText("Rate currency"), { target: { value: "USD" } });
  fireEvent.change(screen.getByLabelText("Rate in EUR"), { target: { value: "0" } });
  fireEvent.click(screen.getByRole("button", { name: "Save rate" }));
  expect((await screen.findByRole("alert")).textContent).toBe("A rate must be more than 0.");
});

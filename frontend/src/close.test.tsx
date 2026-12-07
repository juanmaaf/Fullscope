import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { CloseMonth, monthEnd, monthName } from "./close";

beforeEach(() => {
  vi.useFakeTimers({ now: new Date(2026, 4, 10, 12), toFake: ["Date"] }); // 10 May 2026
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const flag = { account_id: 1, currency: "EUR", from: "2026-04-02", to: "2026-04-15", amount: "-5.00", before: "10.00", after: "5.00" };

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status });
}

// GET answers `closed`; PUT answers `put`.
function stubApi(closed: string | null, put: Response = json({})) {
  const fetchMock = vi.fn((_path: string, init?: RequestInit) => Promise.resolve(init?.method === "PUT" ? put : json({ closed_through: closed })));
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function renderClose() {
  render(
    <MemoryRouter>
      <CloseMonth accounts={[{ id: 1, name: "Bank" }]} />
    </MemoryRouter>,
  );
}

test("month ends and names, across a year", () => {
  expect(monthEnd("2026-03-31", 1)).toBe("2026-04-30");
  expect(monthEnd("2026-03-31", -1)).toBe("2026-02-28");
  expect(monthEnd("2026-12-31", 1)).toBe("2027-01-31");
  expect(monthEnd("2026-05-10", -1)).toBe("2026-04-30");
  expect(monthName("2026-04-30", "en")).toBe("April 2026");
});

test("closed through March: closes April, reopens March", async () => {
  const fetchMock = stubApi("2026-03-31");
  renderClose();
  expect(await screen.findByText("Closed through Mar 31, 2026. Changes up to then ask first.")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Close April 2026" }));
  expect(await screen.findByText("Closed through Apr 30, 2026. Changes up to then ask first.")).toBeTruthy();
  const [, init] = fetchMock.mock.calls[1];
  expect(JSON.parse(String(init?.body))).toEqual({ through: "2026-04-30" });
  fireEvent.click(screen.getByRole("button", { name: "Reopen April 2026" }));
  expect(await screen.findByText("Closed through Mar 31, 2026. Changes up to then ask first.")).toBeTruthy();
});

test("nothing closed: offers last month; a month not over yet can't be closed", async () => {
  stubApi(null);
  renderClose();
  expect(await screen.findByText("No month closed yet.")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Close April 2026" })).toBeTruthy();
  cleanup();
  stubApi("2026-04-30");
  renderClose();
  await screen.findByText("Closed through Apr 30, 2026. Changes up to then ask first.");
  expect(screen.queryByRole("button", { name: /^Close/ })).toBeNull();
});

test("the gaps that block closing are listed, each linked to its account", async () => {
  stubApi("2026-03-31", json({ detail: { message: "Explain these gaps before closing the month.", flags: [flag] } }, 409));
  renderClose();
  fireEvent.click(await screen.findByRole("button", { name: "Close April 2026" }));
  const alert = await screen.findByRole("alert");
  expect(within(alert).getByText("Explain these gaps before closing April 2026:")).toBeTruthy();
  expect(within(alert).getByRole("link", { name: "Bank" }).getAttribute("href")).toBe("/accounts/1");
  expect(alert.textContent).toContain("Apr 2, 2026 to Apr 15, 2026");
  expect(screen.getByText("Closed through Mar 31, 2026. Changes up to then ask first.")).toBeTruthy();
});

test("Reopen every month clears the date", async () => {
  const fetchMock = stubApi("2026-03-31");
  renderClose();
  fireEvent.click(await screen.findByRole("button", { name: "Reopen every month" }));
  expect(await screen.findByText("No month closed yet.")).toBeTruthy();
  expect(JSON.parse(String(fetchMock.mock.calls[1][1]?.body))).toEqual({ through: null });
});

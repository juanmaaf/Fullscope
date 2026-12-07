import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { CloseLine, ClosePage, monthEnd, monthName } from "./close";
import type { Flag } from "./flags";

beforeEach(() => {
  vi.useFakeTimers({ now: new Date(2026, 4, 10, 12), toFake: ["Date"] }); // 10 May 2026
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const accounts = [
  { id: 1, name: "Bank" },
  { id: 2, name: "Card" },
  { id: 3, name: "Savings" },
];
const gap = (account_id: number, from: string, to: string, amount: string, currency = "EUR"): Flag => ({ account_id, currency, from, to, amount, before: "0.00", after: "0.00" });

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status });
}

// The API as the page sees it: PUT moves the closed date unless `refuse` is set (409).
function stubApi(closed: string | null, flags: Flag[] = [], refuse = false) {
  const state = { closed };
  const fetchMock = vi.fn((path: string, init?: RequestInit) => {
    if (init?.method === "PUT") {
      if (refuse) return Promise.resolve(json({ detail: { message: "Explain these gaps before closing the month.", flags } }, 409));
      state.closed = JSON.parse(String(init.body)).through;
      return Promise.resolve(json({ closed_through: state.closed }));
    }
    if (path === "/api/close") return Promise.resolve(json({ closed_through: state.closed }));
    if (path === "/api/flags") return Promise.resolve(json(flags));
    return Promise.resolve(json(accounts));
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

const puts = (fetchMock: ReturnType<typeof stubApi>) => fetchMock.mock.calls.filter(([, init]) => init?.method === "PUT").map(([, init]) => JSON.parse(String(init?.body)));

function renderPage() {
  render(
    <MemoryRouter>
      <ClosePage />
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

test("closed through March with no gaps: closes April, then May waits until it ends", async () => {
  const fetchMock = stubApi("2026-03-31");
  renderPage();
  expect(await screen.findByText("April 2026")).toBeTruthy();
  expect(screen.getByText("No gaps to explain.")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Close April 2026" }));
  expect(await screen.findByText("May 2026 can be closed once it has ended.")).toBeTruthy();
  expect(screen.getByText("Closed through Apr 30, 2026. Changes up to then ask first.")).toBeTruthy();
  expect(screen.queryByRole("button", { name: /^Close/ })).toBeNull();
  expect(puts(fetchMock)).toEqual([{ through: "2026-04-30" }]);
});

test("nothing closed: last month comes next, with nothing to reopen", async () => {
  stubApi(null);
  renderPage();
  expect(await screen.findByText("No month closed yet.")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Close April 2026" })).toBeTruthy();
  expect(screen.queryByRole("button", { name: /^Reopen/ })).toBeNull();
});

test("gaps are grouped by account, and those starting on or before the month's end disable closing", async () => {
  stubApi("2026-03-31", [
    gap(1, "2026-04-02", "2026-04-15", "-150.00"),
    gap(1, "2026-04-20", "2026-04-30", "-34.20"),
    gap(2, "2026-05-03", "2026-05-03", "8.00", "USD"),
  ]);
  renderPage();
  const button = await screen.findByRole("button", { name: "Close April 2026" });
  expect(button.hasAttribute("disabled")).toBe(true);
  expect(screen.getByText("2 gaps start on or before Apr 30, 2026. Explain them first.")).toBeTruthy();
  const rows = screen.getAllByRole("row").map((row) => Array.from(row.children).map((cell) => cell.textContent?.replaceAll(" ", " ")));
  expect(rows).toEqual([
    ["Account", "Gaps", "Dates", "Total"],
    ["Bank", "2", "Apr 2, 2026 to Apr 30, 2026", "-€184.20"],
    ["Card", "1", "May 3, 2026", "+$8.00"],
  ]);
  expect(screen.getByRole("link", { name: "Card" }).getAttribute("href")).toBe("/accounts/2");
  expect(screen.getByText("1 gap starts after April 2026, so it doesn't block this close.")).toBeTruthy();
});

test("a gap that starts after the month doesn't block it", async () => {
  stubApi("2026-03-31", [gap(1, "2026-05-01", "2026-05-05", "-5.00")]);
  renderPage();
  const button = await screen.findByRole("button", { name: "Close April 2026" });
  expect(button.hasAttribute("disabled")).toBe(false);
});

test("a gap that appeared since loading: the refused close loads the page again", async () => {
  const fetchMock = stubApi("2026-03-31", [], true);
  renderPage();
  fireEvent.click(await screen.findByRole("button", { name: "Close April 2026" }));
  await vi.waitFor(() => expect(fetchMock.mock.calls.filter(([path]) => path === "/api/flags")).toHaveLength(2));
  expect(screen.getByText("Closed through Mar 31, 2026. Changes up to then ask first.")).toBeTruthy();
});

test("reopens the last month, or every month", async () => {
  const fetchMock = stubApi("2026-03-31");
  renderPage();
  fireEvent.click(await screen.findByRole("button", { name: "Reopen March 2026" }));
  expect(await screen.findByText("Closed through Feb 28, 2026. Changes up to then ask first.")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Reopen every month" }));
  expect(await screen.findByText("No month closed yet.")).toBeTruthy();
  expect(puts(fetchMock)).toEqual([{ through: "2026-02-28" }, { through: null }]);
});

test("the overview line says what's closed and how many gaps wait, linking to the page", async () => {
  stubApi("2026-03-31");
  render(
    <MemoryRouter>
      <CloseLine gaps={2} />
    </MemoryRouter>,
  );
  const link = await screen.findByRole("link", { name: "Month close" });
  expect(link.getAttribute("href")).toBe("/close");
  expect(link.parentElement?.textContent).toBe("Closed through Mar 31, 2026. 2 gaps to explain. Month close");
  cleanup();
  render(
    <MemoryRouter>
      <CloseLine gaps={0} />
    </MemoryRouter>,
  );
  expect((await screen.findByRole("link", { name: "Month close" })).parentElement?.textContent).toBe("Closed through Mar 31, 2026. Month close");
});

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import App from "./App";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.pushState({}, "", "/");
});

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status });
}

function stubStatus(setup_needed: boolean, signed_in: boolean) {
  const fetchMock = vi.fn((path: string) =>
    Promise.resolve(
      path === "/api/auth/status"
        ? json({ setup_needed, signed_in })
        : json(path === "/api/base-currency" ? { code: null } : []),
    ),
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

test("setup and sign-in screens: the form title is the heading, under the wordmark", async () => {
  stubStatus(true, false);
  render(<App />);
  expect(await screen.findByRole("heading", { level: 1, name: "Create your account" })).toBeTruthy();
  expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
  expect(screen.getByText("Fullscope").querySelector("svg")?.getAttribute("aria-hidden")).toBe("true");
});

test("the setup code field says where to find the code", async () => {
  stubStatus(true, false);
  render(<App />);
  const code = await screen.findByLabelText("Setup code");
  const hint = document.getElementById(code.getAttribute("aria-describedby")!);
  expect(hint?.textContent).toBe('Each start logs a new code; use the latest: docker compose logs fullscope | grep "setup code" | tail -n 1');
});

test("asks for the setup code on a fresh install", async () => {
  stubStatus(true, false);
  render(<App />);
  expect(await screen.findByLabelText("Setup code")).toBeTruthy();
});

test("asks to sign in when signed out", async () => {
  stubStatus(false, false);
  render(<App />);
  expect(await screen.findByRole("heading", { name: "Sign in" })).toBeTruthy();
});

test("offers sign out when signed in", async () => {
  stubStatus(false, true);
  render(<App />);
  expect(await screen.findByRole("button", { name: "Sign out" })).toBeTruthy();
});

test("shows the server's message when sign-in fails", async () => {
  const fetchMock = stubStatus(false, false);
  render(<App />);
  fireEvent.change(await screen.findByLabelText("Username"), { target: { value: "owner" } });
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: "wrong" } });
  fetchMock.mockResolvedValueOnce(json({ detail: "Wrong username or password." }, 401));
  fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect((await screen.findByRole("alert")).textContent).toBe("Wrong username or password.");
  expect(fetchMock).toHaveBeenLastCalledWith("/api/auth/login", expect.objectContaining({ method: "POST" }));
});

test("says so when the server is down, under a Fullscope heading", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));
  render(<App />);
  expect(await screen.findByText("Can't reach the Fullscope server.")).toBeTruthy();
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Fullscope");
});

test("says so when sign-in can't reach the server", async () => {
  const fetchMock = stubStatus(false, false);
  render(<App />);
  fireEvent.change(await screen.findByLabelText("Username"), { target: { value: "owner" } });
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: "anything" } });
  fetchMock.mockRejectedValueOnce(new TypeError("offline"));
  fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect((await screen.findByRole("alert")).textContent).toBe("Can't reach the Fullscope server.");
});

test("asks for the base currency until it is set", async () => {
  stubStatus(false, true);
  render(<App />);
  expect(await screen.findByLabelText("Base currency")).toBeTruthy();
});

const line = { account_id: 1, name: "Savings", kind: "asset", currency: "EUR", balance_date: "2026-01-15", balance: "100.00", rate: null, rate_date: null, value: "100.00" };

// Signed in with base currency EUR and one account with a balance, at `url`; `lines: []` for none.
function signedInAt(url: string, lines: unknown[] = [line]) {
  const summary = { date: "2026-01-31", currency: "EUR", net_worth: "100.00", assets: "100.00", liabilities: "0.00", incomplete: [], lines };
  const responses: Record<string, unknown> = {
    "/api/auth/status": { setup_needed: false, signed_in: true },
    "/api/base-currency": { code: "EUR" },
    "/api/net-worth": summary,
    "/api/net-worth/history": [],
    "/api/allocation": { date: "2026-01-31", currency: "EUR", incomplete: [], assets: [], liabilities: [] },
    "/api/accounts": [{ id: 1, name: "Savings", type: "cash", kind: "asset", currency: "EUR" }],
    "/api/close": { closed_through: null },
    "/api/funds": { funds: [], totals: { currency: "EUR", value: "0.00", cost: "0.00", gain: "0.00", incomplete: [] } },
  };
  const fetchMock = vi.fn((path: string) => Promise.resolve(json(responses[path.split("?")[0]] ?? [])));
  vi.stubGlobal("fetch", fetchMock);
  window.history.pushState({}, "", url);
  render(<App />);
  return fetchMock;
}

test.each([
  ["/", "Net worth on Jan 31, 2026", "How it's calculated", "Overview"],
  ["/accounts", "Accounts", "Assets", "Accounts"],
  ["/accounts/1", "Savings", "Balances", "Accounts"],
  ["/funds", "Funds and pension plans", "No fund has a value or a purchase yet.", "Funds"],
  ["/rates", "Exchange rates", "Exchange rates", "Exchange rates"],
  ["/settings", "Settings", "Export", "Settings"],
  ["/settings/categories", "Categories", "Add a category", "Settings"],
])("%s shows its title, its content and marks its link", async (url, title, section, link) => {
  signedInAt(url);
  expect(await screen.findByRole("heading", { level: 2, name: section })).toBeTruthy();
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(title);
  const current = screen.getAllByRole("link").filter((a) => a.getAttribute("aria-current") === "page");
  expect(current.map((a) => a.textContent)).toEqual([link]);
});

test("settings shows the base currency and that it can't change", async () => {
  signedInAt("/settings");
  const base = (await screen.findByRole("heading", { name: "Base currency" })).parentElement!;
  expect(base.textContent).toBe("Base currencyEURIt can't be changed: every exchange rate is relative to it.");
});

test("a skip link leads past the header to the content", async () => {
  signedInAt("/");
  const skip = await screen.findByRole("link", { name: "Skip to content" });
  expect(skip.getAttribute("href")).toBe("#content");
  expect(document.getElementById("content")?.tagName).toBe("MAIN");
});

test("the account page says so when the accounts can't load", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) => {
      if (path === "/api/accounts") return Promise.reject(new TypeError("offline"));
      return Promise.resolve(json(path === "/api/auth/status" ? { setup_needed: false, signed_in: true } : { code: "EUR" }));
    }),
  );
  window.history.pushState({}, "", "/accounts/1");
  render(<App />);
  expect((await screen.findByRole("alert")).textContent).toBe("Can't reach the Fullscope server.");
});

test("an unknown account shows not found with a link to Accounts", async () => {
  signedInAt("/accounts/999");
  expect(await screen.findByRole("heading", { level: 1, name: "Account not found" })).toBeTruthy();
  expect(screen.getByRole("link", { name: "Go to Accounts" }).getAttribute("href")).toBe("/accounts");
});

test("an unknown URL shows not found with a link to the overview", async () => {
  signedInAt("/nope");
  expect(await screen.findByRole("heading", { name: "Page not found" })).toBeTruthy();
  expect(screen.getByRole("link", { name: "Go to the overview" }).getAttribute("href")).toBe("/");
});

test("the menu button opens the links and Escape closes them", async () => {
  signedInAt("/");
  const menu = await screen.findByRole("button", { name: "Menu" });
  expect(menu.getAttribute("aria-expanded")).toBe("false");
  fireEvent.click(menu);
  expect(menu.getAttribute("aria-expanded")).toBe("true");
  fireEvent.keyDown(screen.getByRole("link", { name: "Accounts" }), { key: "Escape" });
  expect(menu.getAttribute("aria-expanded")).toBe("false");
  expect(document.activeElement).toBe(menu);
});

test("following a link closes the menu", async () => {
  signedInAt("/");
  const menu = await screen.findByRole("button", { name: "Menu" });
  fireEvent.click(menu);
  fireEvent.click(screen.getByRole("link", { name: "Accounts" }));
  expect(await screen.findByRole("heading", { name: "Assets" })).toBeTruthy();
  expect(menu.getAttribute("aria-expanded")).toBe("false");
});


test("the overview loads its three figures once", async () => {
  const fetchMock = signedInAt("/");
  await screen.findByRole("heading", { level: 2, name: "How it's calculated" });
  const overviewCalls = fetchMock.mock.calls.map(([path]) => path.split("?")[0]).filter((path) => path.startsWith("/api/net-worth") || path === "/api/allocation");
  expect(overviewCalls.sort()).toEqual(["/api/allocation", "/api/net-worth", "/api/net-worth/history"]);
});

test("with no balances, the overview links to the accounts page", async () => {
  signedInAt("/", []);
  expect(await screen.findByRole("heading", { level: 1, name: "No balances yet." })).toBeTruthy();
  expect(screen.getByRole("link", { name: "Go to accounts" }).getAttribute("href")).toBe("/accounts");
  expect(screen.queryByRole("table")).toBeNull();
});

test("when the figures can't load, the overview says so under its title", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) => {
      if (path === "/api/auth/status") return Promise.resolve(json({ setup_needed: false, signed_in: true }));
      if (path === "/api/base-currency") return Promise.resolve(json({ code: "EUR" }));
      return Promise.reject(new TypeError("offline"));
    }),
  );
  render(<App />);
  expect((await screen.findByRole("alert")).textContent).toBe("Can't reach the Fullscope server.");
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Overview");
});

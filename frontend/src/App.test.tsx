import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import App from "./App";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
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

test("the header reads Fullscope, with the logo hidden from screen readers", async () => {
  stubStatus(true, false);
  render(<App />);
  const heading = await screen.findByRole("heading", { level: 1, name: "Fullscope" });
  expect(heading.querySelector("svg")?.getAttribute("aria-hidden")).toBe("true");
});

test("asks for the setup code on a fresh install", async () => {
  stubStatus(true, false);
  render(<App />);
  expect(await screen.findByLabelText("Setup code (in the container log)")).toBeTruthy();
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

test("says so when the server is down", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));
  render(<App />);
  expect(await screen.findByText("Can't reach the Fullscope server.")).toBeTruthy();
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

test("after a change, net worth and allocation still show once each", async () => {
  const summary = { date: "2026-01-31", currency: "EUR", net_worth: "0.00", assets: "0.00", liabilities: "0.00", incomplete: [], lines: [] };
  const empty = { date: "2026-01-31", currency: "EUR", incomplete: [], assets: [], liabilities: [] };
  const responses: Record<string, unknown> = {
    "/api/auth/status": { setup_needed: false, signed_in: true },
    "/api/base-currency": { code: "EUR" },
    "/api/net-worth": summary,
    "/api/net-worth/history": [],
    "/api/allocation": empty,
  };
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string, init?: RequestInit) => {
      if (init?.method === "POST") return Promise.resolve(json({}, 201));
      return Promise.resolve(json(responses[path.split("?")[0]] ?? []));
    }),
  );
  render(<App />);
  await screen.findByRole("heading", { name: "Net worth: 0.00 EUR" });
  fireEvent.change(screen.getByLabelText("New account name"), { target: { value: "Savings" } });
  fireEvent.change(screen.getByLabelText("Currency"), { target: { value: "EUR" } });
  fireEvent.click(screen.getByRole("button", { name: "Add account" }));
  await new Promise((resolve) => setTimeout(resolve, 50)); // let the reload after the change settle
  expect(screen.getAllByRole("heading", { name: "Net worth: 0.00 EUR" })).toHaveLength(1);
  expect(screen.getAllByRole("heading", { name: "Allocation" })).toHaveLength(1);
});

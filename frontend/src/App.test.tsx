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

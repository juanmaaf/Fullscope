import { afterEach, expect, test, vi } from "vitest";
import { attempt, send } from "./api";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const closed = () => new Response(JSON.stringify({ detail: { code: "closed_month", closed_through: "2026-03-31" } }), { status: 409 });

function stubApi() {
  const fetchMock = vi.fn<(path: string, init?: RequestInit) => Promise<Response>>((path) => Promise.resolve(path.includes("confirm_closed=true") ? new Response("{}") : closed()));
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

test("a change to a closed month asks, and OK sends it again with the confirmation", async () => {
  const fetchMock = stubApi();
  const ask = vi.spyOn(window, "confirm").mockReturnValue(true);
  const response = await send("PUT", "/api/accounts/1/balances/2026-03-31", { amount: "1.00" });
  expect(response.ok).toBe(true);
  expect(ask).toHaveBeenCalledWith("This changes a closed month (closed through Mar 31, 2026). Change it anyway?");
  expect(fetchMock.mock.calls.map(([path]) => path)).toEqual(["/api/accounts/1/balances/2026-03-31", "/api/accounts/1/balances/2026-03-31?confirm_closed=true"]);
  expect(JSON.parse(String(fetchMock.mock.calls[1][1]?.body))).toEqual({ amount: "1.00" });
});

test("Cancel sends nothing more and says nothing changed", async () => {
  const fetchMock = stubApi();
  vi.spyOn(window, "confirm").mockReturnValue(false);
  expect(await attempt(send("DELETE", "/api/entries/7"))).toBe("Nothing changed: that month is closed.");
  expect(fetchMock).toHaveBeenCalledTimes(1);
});

test("a path with a query keeps it", async () => {
  const fetchMock = stubApi();
  vi.spyOn(window, "confirm").mockReturnValue(true);
  await send("DELETE", "/api/imports/3?x=1");
  expect(fetchMock.mock.calls[1][0]).toBe("/api/imports/3?x=1&confirm_closed=true");
});

test("any other refusal is returned without asking", async () => {
  vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(new Response(JSON.stringify({ detail: "Nope." }), { status: 409 }))));
  const ask = vi.spyOn(window, "confirm");
  expect(await attempt(send("POST", "/api/entries", {}))).toBe("Nope.");
  expect(ask).not.toHaveBeenCalled();
});

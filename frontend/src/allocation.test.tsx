import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { Allocation } from "./allocation";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function stub(body: unknown) {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify(body))));
}

test("shows each side's groups with the API's values and shares", async () => {
  stub({
    date: "2026-01-31",
    currency: "EUR",
    incomplete: [],
    assets: [
      { type: "cash", value: "600.00", share: "60.0" },
      { type: "investment", value: "400.00", share: "40.0" },
    ],
    liabilities: [{ type: "mortgage", value: "300.00", share: "100.0" }],
  });
  render(<Allocation />);
  const assets = await screen.findByRole("list", { name: "Assets" });
  expect(within(assets).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
    "Cash600.00 EUR · 60.0 %",
    "Investment400.00 EUR · 40.0 %",
  ]);
  expect(within(screen.getByRole("list", { name: "Liabilities" })).getByText("300.00 EUR · 100.0 %")).toBeTruthy();
});

test("leaves out the share when there is none", async () => {
  stub({
    date: "2026-01-31",
    currency: "EUR",
    incomplete: [],
    assets: [{ type: "cash", value: "0.00", share: null }],
    liabilities: [],
  });
  render(<Allocation />);
  expect(await screen.findByText("0.00 EUR")).toBeTruthy();
  expect(screen.queryByRole("list", { name: "Liabilities" })).toBeNull();
});

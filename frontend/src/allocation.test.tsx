import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import { Allocation } from "./allocation";

afterEach(cleanup);

test("shows each side's groups with the API's values and shares", () => {
  render(<Allocation allocation={{
    date: "2026-01-31",
    currency: "EUR",
    incomplete: [],
    assets: [
      { type: "cash", value: "600.00", share: "60.0", accounts: ["Current", "Savings"] },
      { type: "investment", value: "400.00", share: "40.0", accounts: ["Brokerage"] },
    ],
    liabilities: [{ type: "mortgage", value: "300.00", share: "100.0", accounts: ["Home loan"] }],
  }} />);
  const assets = screen.getByRole("list", { name: "Assets" });
  expect(within(assets).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
    "CashCurrent, Savings€600.00 · 60.0%",
    "InvestmentBrokerage€400.00 · 40.0%",
  ]);
  expect(within(screen.getByRole("list", { name: "Liabilities" })).getByText("€300.00 · 100.0%")).toBeTruthy();
});

test("leaves out the share when there is none", () => {
  render(<Allocation allocation={{
    date: "2026-01-31",
    currency: "EUR",
    incomplete: [],
    assets: [{ type: "cash", value: "0.00", share: null, accounts: ["Savings"] }],
    liabilities: [],
  }} />);
  expect(screen.getByText("€0.00")).toBeTruthy();
  expect(screen.queryByRole("list", { name: "Liabilities" })).toBeNull();
});

test("a share over 100 % still fits", () => {
  render(<Allocation allocation={{
    date: "2026-01-31",
    currency: "EUR",
    incomplete: [],
    assets: [
      { type: "cash", value: "200.00", share: "200.0", accounts: ["Savings"] },
      { type: "investment", value: "-100.00", share: "-100.0", accounts: ["Brokerage"] },
    ],
    liabilities: [],
  }} />);
  const bars = (screen.getAllByRole("listitem")).map(
    (li) => (li.querySelector("span.bg-accent") as HTMLElement).style.width,
  );
  expect(bars).toEqual(["100%", "0%"]);
});

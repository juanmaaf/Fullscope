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
    "Bank account€600.0060.0%Current, Savings",
    "Investment€400.0040.0%Brokerage",
  ]);
  const liabilities = within(screen.getByRole("list", { name: "Liabilities" }));
  expect(liabilities.getByText("€300.00")).toBeTruthy();
  expect(liabilities.getByText("100.0%")).toBeTruthy();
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
  const bars = screen.getAllByRole("listitem").map((li) => (li.querySelector("[aria-hidden] > div") as HTMLElement).style.width);
  expect(bars).toEqual(["100%", "0%"]);
});

test("bars are hidden from screen readers, assets in ink and liabilities in their colour", () => {
  render(<Allocation allocation={{
    date: "2026-01-31",
    currency: "EUR",
    incomplete: [],
    assets: [{ type: "cash", value: "600.00", share: "100.0", accounts: ["Savings"] }],
    liabilities: [{ type: "loan", value: "300.00", share: "100.0", accounts: ["Car loan"] }],
  }} />);
  const bar = (list: string) => within(screen.getByRole("list", { name: list })).getByRole("listitem").querySelector("[aria-hidden] > div")!;
  expect(bar("Assets").className).toContain("bg-text");
  expect(bar("Liabilities").className).toContain("bg-liability");
});

test("every account of a type is listed in full", () => {
  const many = ["Everyday current account", "Emergency fund", "Holiday savings", "Joint account"];
  render(<Allocation allocation={{
    date: "2026-01-31",
    currency: "EUR",
    incomplete: [],
    assets: [{ type: "cash", value: "100.00", share: "100.0", accounts: many }],
    liabilities: [],
  }} />);
  // Not cut short by CSS: jsdom finds truncated text too, so check the class.
  expect(screen.getByText(many.join(", ")).className).not.toContain("truncate");
});

test("money in transit is named among the accounts summed", () => {
  render(<Allocation allocation={{
    date: "2026-04-01",
    currency: "EUR",
    incomplete: [],
    assets: [{ type: "cash", value: "2000.00", share: "100.0", accounts: ["Bank", "Savings", null] }],
    liabilities: [],
  }} />);
  expect(screen.getByText("Bank, Savings, Money in transit")).toBeTruthy();
});

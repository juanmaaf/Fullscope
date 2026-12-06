import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import type { Category } from "./categories";
import i18n from "./i18n";
import { Rules, type Rule } from "./rules";

afterEach(async () => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  await i18n.changeLanguage("en");
});

// Fake data only.
const categories: Category[] = [
  { id: 10, default_key: "groceries", name: null, parent_code: "602", hidden: false, posting_count: 0 },
  { id: 11, default_key: null, name: "Old shop", parent_code: "629", hidden: true, posting_count: 0 },
  { id: 20, default_key: "salary", name: null, parent_code: "705", hidden: false, posting_count: 0 },
];
const rules: Rule[] = [
  { id: 1, text: "SHOP", category_id: 10 },
  { id: 2, text: "PAYROLL", category_id: 20 },
  { id: 3, text: "OLD", category_id: 11 },
];

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status });
}

type Call = { path: string; method: string; body: unknown };

function stubApi(answers: Record<string, () => Response> = {}) {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      calls.push({ path, method, body: init?.body });
      const answer = answers[`${method} ${path}`];
      if (answer) return Promise.resolve(answer());
      if (method !== "GET") return Promise.resolve(json({}));
      if (path === "/api/categories") return Promise.resolve(json(categories));
      return Promise.resolve(json(rules));
    }),
  );
  return calls;
}

const sent = (calls: Call[], method: string) => calls.filter((c) => c.method === method).map((c) => [c.path, JSON.parse(c.body as string)]);

test("rules are listed in order with their category", async () => {
  stubApi();
  render(<Rules />);
  const items = await screen.findAllByRole("listitem");
  expect(items.map((li) => li.firstChild!.textContent)).toEqual(["“SHOP” → Groceries", "“PAYROLL” → Salary", "“OLD” → Old shop"]);
  // The first can't move up, the last can't move down.
  expect(screen.getByRole("button", { name: "Move SHOP up" }).getAttribute("aria-disabled")).toBe("true");
  expect(screen.getByRole("button", { name: "Move OLD down" }).getAttribute("aria-disabled")).toBe("true");
});

test("moving a rule sends every rule in its new order", async () => {
  const calls = stubApi();
  render(<Rules />);
  fireEvent.click(await screen.findByRole("button", { name: "Move PAYROLL up" }));
  await new Promise((resolve) => setTimeout(resolve, 0));
  expect(sent(calls, "PUT")).toEqual([["/api/rules/order", { rule_ids: [2, 1, 3] }]]);
});

test("moving the first rule up sends nothing and keeps the button", async () => {
  const calls = stubApi();
  render(<Rules />);
  const up = await screen.findByRole("button", { name: "Move SHOP up" });
  fireEvent.click(up);
  await new Promise((resolve) => setTimeout(resolve, 0));
  expect(calls.some((c) => c.method === "PUT")).toBe(false);
  expect((up as HTMLButtonElement).disabled).toBe(false);
});

test("adding offers only visible categories and sends the text and category", async () => {
  const calls = stubApi();
  render(<Rules />);
  await screen.findAllByRole("listitem");
  const form = screen.getByRole("button", { name: "Add rule" }).closest("form")!;
  const select = within(form).getByLabelText("Category");
  await within(select).findByRole("option", { name: "Groceries" });
  expect(within(select).queryByRole("option", { name: "Old shop" })).toBeNull();
  fireEvent.change(within(form).getByLabelText("Text to look for"), { target: { value: "MARKET" } });
  fireEvent.change(select, { target: { value: "10" } });
  fireEvent.click(within(form).getByRole("button", { name: "Add rule" }));
  await new Promise((resolve) => setTimeout(resolve, 0));
  expect(sent(calls, "POST")).toEqual([["/api/rules", { text: "MARKET", category_id: 10 }]]);
});

test("a rule whose category is now hidden keeps it when edited", async () => {
  const calls = stubApi();
  render(<Rules />);
  fireEvent.click(await screen.findByRole("button", { name: "Edit OLD" }));
  const item = screen.getByRole("button", { name: "Save" }).closest("li")!;
  const select = within(item).getByLabelText("Category") as HTMLSelectElement;
  expect(select.value).toBe("11");
  fireEvent.change(within(item).getByLabelText("Text to look for"), { target: { value: "OLDER" } });
  fireEvent.click(within(item).getByRole("button", { name: "Save" }));
  await new Promise((resolve) => setTimeout(resolve, 0));
  expect(sent(calls, "PUT")).toEqual([["/api/rules/3", { text: "OLDER", category_id: 11 }]]);
});

test("deleting asks first", async () => {
  const calls = stubApi();
  vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
  render(<Rules />);
  fireEvent.click(await screen.findByRole("button", { name: "Edit SHOP" }));
  const remove = screen.getByRole("button", { name: "Delete" });
  fireEvent.click(remove);
  expect(calls.some((c) => c.method === "DELETE")).toBe(false);
  fireEvent.click(remove);
  await new Promise((resolve) => setTimeout(resolve, 0));
  expect(calls.find((c) => c.method === "DELETE")!.path).toBe("/api/rules/1");
});

test("with no rules it says how to add one, in Spanish too", async () => {
  await i18n.changeLanguage("es");
  stubApi({ "GET /api/rules": () => json([]) });
  render(<Rules />);
  expect(await screen.findByText("Aún no hay reglas. Añade una arriba o desde una importación.")).toBeTruthy();
});

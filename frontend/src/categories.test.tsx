import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { Categories, type Category } from "./categories";
import en from "./locales/en.json";
import es from "./locales/es.json";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const groceries: Category = { id: 1, default_key: "groceries", name: null, parent_code: "602", hidden: false, posting_count: 12 };
const eatingOut: Category = { id: 2, default_key: "eating_out", name: null, parent_code: "629", hidden: false, posting_count: 3 };
const pets: Category = { id: 3, default_key: null, name: "Pets", parent_code: "629", hidden: true, posting_count: 0 };
const salary: Category = { id: 4, default_key: "salary", name: "Nómina ACME", parent_code: "705", hidden: false, posting_count: 1 };

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status });
}

// GET returns `list`; any change gets `changeResponse`.
function stubApi(list: Category[], changeResponse: Response = new Response(null, { status: 204 })) {
  const fetchMock = vi.fn((_path: string, init?: RequestInit) => Promise.resolve(init?.method ? changeResponse : json(list)));
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function row(name: string): HTMLElement {
  return screen.getByText(name).closest("tr")!;
}

// The open edit form: the table row right below the category's.
function editor(name: string): HTMLElement {
  return row(name).nextElementSibling as HTMLElement;
}

test("lists expenses and income in two tables, in statement line order", async () => {
  stubApi([eatingOut, salary, groceries, pets]);
  render(<Categories />);
  await screen.findByText("Groceries");
  expect(screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent)).toEqual(["Add a category", "Expenses", "Income"]);
  const [expenses, income] = screen.getAllByRole("table");
  const rows = (table: HTMLElement) => within(table).getAllByRole("row").map((r) => [...(r as HTMLTableRowElement).cells].map((c) => c.textContent));
  expect(rows(expenses)).toEqual([
    ["Category", "Statement line", "Edit"],
    ["Groceries", "Purchases", "Edit"],
    ["Eating out", "Other services", "Edit"],
    ["PetsHidden", "Other services", "Edit"],
  ]);
  expect(rows(income)).toEqual([
    ["Category", "Statement line", "Edit"],
    ["Nómina ACME", "Salary", "Edit"],
  ]);
});

test("adds a category on the chosen line", async () => {
  const fetchMock = stubApi([], json(pets, 201));
  render(<Categories />);
  fireEvent.change(screen.getByLabelText("Category name"), { target: { value: "Pets" } });
  fireEvent.change(screen.getByLabelText("Income statement line"), { target: { value: "629" } });
  fireEvent.click(screen.getByRole("button", { name: "Add category" }));
  await vi.waitFor(() =>
    expect(fetchMock).toHaveBeenCalledWith("/api/categories", expect.objectContaining({ method: "POST", body: '{"name":"Pets","parent_code":"629"}' })),
  );
});

test("editing a default without renaming it keeps its translation", async () => {
  const fetchMock = stubApi([groceries, eatingOut], json(groceries));
  render(<Categories />);
  fireEvent.click(await screen.findByRole("button", { name: "Edit Groceries" }));
  fireEvent.click(screen.getByLabelText("Hide when choosing a category"));
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
  await vi.waitFor(() =>
    expect(fetchMock).toHaveBeenCalledWith("/api/categories/1", expect.objectContaining({ method: "PATCH", body: '{"parent_code":"602","hidden":true}' })),
  );
});

test("an expense moves only to expense lines and merges only into expenses", async () => {
  stubApi([groceries, eatingOut, salary]);
  render(<Categories />);
  fireEvent.click(await screen.findByRole("button", { name: "Edit Eating out" }));
  const editing = editor("Eating out");
  const options = (name: string) => [...within(editing).getByRole<HTMLSelectElement>("combobox", { name }).options].map((o) => o.text);
  expect(options("Income statement line")).toEqual(Object.values(en.categoryLines).slice(0, 12));
  expect(options("Merge into")).toEqual(["Merge into", "Groceries"]);
  expect(within(editing).getByRole<HTMLSelectElement>("combobox", { name: "Merge into" }).value).toBe("");
});

test("merging says how many entries move, and asks first", async () => {
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
  const fetchMock = stubApi([groceries, eatingOut]);
  render(<Categories />);
  fireEvent.click(await screen.findByRole("button", { name: "Edit Eating out" }));
  fireEvent.change(screen.getByRole("combobox", { name: "Merge into" }), { target: { value: "1" } });
  fireEvent.click(screen.getByRole("button", { name: "Merge" }));
  await vi.waitFor(() => expect(confirm).toHaveBeenCalledWith("Move 3 entries from Eating out to Groceries, then delete Eating out?"));
  expect(fetchMock).not.toHaveBeenCalledWith("/api/categories/2/merge", expect.anything());

  confirm.mockReturnValue(true);
  fireEvent.click(screen.getByRole("button", { name: "Merge" }));
  await vi.waitFor(() =>
    expect(fetchMock).toHaveBeenCalledWith("/api/categories/2/merge", expect.objectContaining({ method: "POST", body: '{"into":1}' })),
  );
});

test("merging says how many budget limits go with the category", async () => {
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
  const limits = [
    { category_id: 2, line: null, month: "2026-03", amount: "50.00" },
    { category_id: 2, line: null, month: "2026-06", amount: "60.00" },
    { category_id: 2, line: null, month: "2026-08", amount: null }, // a removal isn't a limit
    { category_id: 1, line: null, month: "2026-03", amount: "10.00" },
  ];
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) => Promise.resolve(json(path === "/api/budgets/limits" ? limits : [groceries, eatingOut]))),
  );
  render(<Categories />);
  fireEvent.click(await screen.findByRole("button", { name: "Edit Eating out" }));
  fireEvent.change(screen.getByRole("combobox", { name: "Merge into" }), { target: { value: "1" } });
  fireEvent.click(screen.getByRole("button", { name: "Merge" }));
  await vi.waitFor(() =>
    expect(confirm).toHaveBeenCalledWith("Move 3 entries from Eating out to Groceries, then delete Eating out? Its 2 budget limits are deleted too."),
  );
});

test("only a category without entries offers Delete", async () => {
  stubApi([groceries, pets]);
  render(<Categories />);
  fireEvent.click(await screen.findByRole("button", { name: "Edit Groceries" }));
  expect(within(editor("Groceries")).queryByRole("button", { name: "Delete" })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
  fireEvent.click(screen.getByRole("button", { name: "Edit Pets" }));
  expect(screen.getByRole("button", { name: "Delete" })).toBeTruthy();
});

test("a refused change shows the server's reason", async () => {
  stubApi([], json({ detail: "A category named 'Pets' already exists." }, 409));
  render(<Categories />);
  fireEvent.change(screen.getByLabelText("Category name"), { target: { value: "Pets" } });
  fireEvent.click(screen.getByRole("button", { name: "Add category" }));
  expect((await screen.findByRole("alert")).textContent).toBe("A category named 'Pets' already exists.");
});

test("a refused rename shows its reason under the row", async () => {
  stubApi([groceries, salary], json({ detail: "A category named 'Groceries' already exists." }, 409));
  render(<Categories />);
  fireEvent.click(await screen.findByRole("button", { name: "Edit Nómina ACME" }));
  const input = screen.getByDisplayValue("Nómina ACME");
  fireEvent.change(input, { target: { value: "Groceries" } });
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toBe("A category named 'Groceries' already exists.");
  expect(alert.closest("tr")).toBe(input.closest("tr"));

  fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
  fireEvent.click(screen.getByRole("button", { name: "Edit Nómina ACME" }));
  expect(screen.queryByRole("alert")).toBeNull();
});

test("every statement line and default category has an English and a Spanish name", () => {
  expect(Object.keys(es.categoryLines)).toEqual(Object.keys(en.categoryLines));
  expect(Object.keys(es.categoryNames)).toEqual(Object.keys(en.categoryNames));
});

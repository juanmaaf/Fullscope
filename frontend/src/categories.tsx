import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { attempt, send, useList } from "./api";
import i18n from "./i18n";
import en from "./locales/en.json";

// Categories API (backend/fullscope/categories/routes.py).
export type Category = {
  id: number;
  default_key: string | null;
  name: string | null; // null: a default, shown by its translated key
  parent_code: string;
  hidden: boolean;
  posting_count: number;
};

type Line = keyof typeof en.categoryLines;
type DefaultKey = keyof typeof en.categoryNames;

// The statement lines a category can sit on (journal/chart.py CATEGORY_PARENTS), in order.
export const LINES = Object.keys(en.categoryLines) as Line[];
export const isExpense = (line: string) => line.startsWith("6");

export function categoryName(category: Category): string {
  return category.name ?? i18n.t(`categoryNames.${category.default_key as DefaultKey}`, { defaultValue: category.default_key ?? "" });
}

function LineSelect({ lines, value }: { lines: Line[]; value?: string }) {
  const { t } = useTranslation();
  return (
    <select name="parent_code" aria-label={t("categories.line")} defaultValue={value} required className="rounded border border-border bg-surface px-2 py-1">
      {[true, false].map((expense) => {
        const group = lines.filter((line) => isExpense(line) === expense);
        return (
          group.length > 0 && (
            <optgroup key={String(expense)} label={t(expense ? "categories.expenses" : "categories.income")}>
              {group.map((line) => (
                <option key={line} value={line}>
                  {t(`categoryLines.${line}`)}
                </option>
              ))}
            </optgroup>
          )
        );
      })}
    </select>
  );
}

function CategoryRow({ category, all, reload }: { category: Category; all: Category[]; reload: () => void }) {
  const { t } = useTranslation();
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState("");

  // Opening or closing the row starts it without an old error.
  function edit(open: boolean) {
    setEditing(open);
    setError("");
  }

  // A refused change shows its reason under this row, not at the top of the page.
  async function onChange(request: Promise<Response>): Promise<boolean> {
    const message = await attempt(request);
    setError(message);
    if (!message) reload();
    return !message;
  }

  const name = categoryName(category);
  const path = `/api/categories/${category.id}`;
  const expense = isExpense(category.parent_code);
  // Merging and moving stay within expenses or within income (#118).
  const others = all.filter((c) => c.id !== category.id && isExpense(c.parent_code) === expense);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const typed = String(data.get("name")).trim();
    const change = {
      // A default keeps its translation until the user types a different name.
      ...(typed !== name && { name: typed }),
      parent_code: data.get("parent_code"),
      hidden: data.get("hidden") === "on",
    };
    if (await onChange(send("PATCH", path, change))) setEditing(false);
  }

  async function merge(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const into = Number(new FormData(event.currentTarget).get("into"));
    const target = others.find((c) => c.id === into);
    if (!target) return;
    let question = t("categories.confirmMerge", { count: category.posting_count, from: name, into: categoryName(target) });
    // Its budget limits go with it (#181).
    const limits: { category_id: number | null; amount: string | null }[] = await fetch("/api/budgets/limits")
      .then((response) => (response.ok ? response.json() : []))
      .catch(() => []);
    const lost = limits.filter((limit) => limit.category_id === category.id && limit.amount !== null).length;
    if (lost > 0) question += ` ${t("categories.mergeLimits", { count: lost })}`;
    if (window.confirm(question)) await onChange(send("POST", `${path}/merge`, { into }));
  }

  async function remove() {
    if (window.confirm(t("categories.confirmDelete", { name }))) await onChange(send("DELETE", path));
  }

  const toggle = (
    <button onClick={() => edit(!editing)} aria-expanded={editing} className="text-sm text-muted hover:text-text" aria-label={`${t("common.edit")} ${name}`}>
      {t("common.edit")}
    </button>
  );
  return (
    <>
      <tr className="border-t border-border">
        <td className="py-2 pr-4 [overflow-wrap:anywhere]">
          {name}
          {category.hidden && <span className="ml-3 text-sm text-muted">{t("categories.hidden")}</span>}
        </td>
        <td className="py-2 pr-4 text-sm text-muted">{t(`categoryLines.${category.parent_code as Line}`)}</td>
        <td className="py-2 text-right">{toggle}</td>
      </tr>
      {editing && (
        <tr>
          <td colSpan={3} className="pb-4">
            <div className="flex flex-col gap-4">
              <form onSubmit={save} className="flex flex-wrap items-center gap-2">
                <input name="name" aria-label={t("categories.name")} defaultValue={name} required maxLength={100} className="rounded border border-border bg-surface px-2 py-1" />
                <LineSelect lines={LINES.filter((line) => isExpense(line) === expense)} value={category.parent_code} />
                <label className="flex items-center gap-2">
                  <input name="hidden" type="checkbox" defaultChecked={category.hidden} />
                  {t("categories.hide")}
                </label>
                <button type="submit" className="rounded bg-accent px-3 py-1 font-semibold text-bg">
                  {t("common.save")}
                </button>
                <button type="button" onClick={() => edit(false)} className="px-3 py-1">
                  {t("common.cancel")}
                </button>
              </form>
              {/* Merge and Delete remove this category: set apart from Save. */}
              <div className="flex flex-wrap items-center gap-x-6 gap-y-2 border-t border-border pt-3 text-sm">
                {others.length > 0 && (
                  <form onSubmit={merge} className="flex flex-wrap items-center gap-2">
                    <select name="into" aria-label={t("categories.mergeInto")} defaultValue="" required className="rounded border border-border bg-surface px-2 py-1">
                      <option value="" disabled>
                        {t("categories.mergeInto")}
                      </option>
                      {others.map((c) => (
                        <option key={c.id} value={c.id}>
                          {categoryName(c)}
                        </option>
                      ))}
                    </select>
                    <button type="submit" className="rounded border border-border px-3 py-1">
                      {t("categories.merge")}
                    </button>
                  </form>
                )}
                {/* With entries, merging is the way out: the server refuses the delete (ADR-0016). */}
                {category.posting_count === 0 && (
                  <button onClick={remove} className="text-muted hover:text-text">
                    {t("common.delete")}
                  </button>
                )}
              </div>
              {error && (
                <p role="alert" className="text-danger">
                  {error}
                </p>
              )}
            </div>
          </td>
        </tr>
      )}
    </>
  );
}

// One table: Expenses or Income, in statement line order.
function Side({ title, lines, categories, reload }: { title: string; lines: Line[]; categories: Category[]; reload: () => void }) {
  const { t } = useTranslation();
  const rows = categories.filter((c) => lines.includes(c.parent_code as Line)).sort((a, b) => lines.indexOf(a.parent_code as Line) - lines.indexOf(b.parent_code as Line));
  return (
    <section className="flex min-w-0 flex-col gap-3">
      <h2 className="text-lg font-semibold">{title}</h2>
      {rows.length === 0 ? (
        <p className="text-muted">{t("categories.none")}</p>
      ) : (
        <table className="w-full">
          <thead className="text-left text-sm text-muted">
            <tr>
              <th className="py-2 pr-4 font-normal">{t("categories.category")}</th>
              <th className="py-2 pr-4 font-normal">{t("categories.lineColumn")}</th>
              <th className="py-2 font-normal">
                <span className="sr-only">{t("common.edit")}</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((category) => (
              <CategoryRow key={category.id} category={category} all={categories} reload={reload} />
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

export function Categories() {
  const { t } = useTranslation();
  const { items: categories, error, loaded, change, reload } = useList<Category>("/api/categories");

  async function add(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    if (await change(send("POST", "/api/categories", { name: data.get("name"), parent_code: data.get("parent_code") }))) form.reset();
  }

  return (
    <div className="flex flex-col gap-12">
      <section className="flex flex-col gap-3">
        <p className="max-w-prose text-muted">{t("categories.intro")}</p>
        <h2 className="text-lg font-semibold">{t("categories.addTitle")}</h2>
        <form onSubmit={add} className="flex flex-wrap gap-2">
          <input name="name" aria-label={t("categories.name")} placeholder={t("categories.name")} required maxLength={100} className="rounded border border-border bg-surface px-2 py-1" />
          <LineSelect lines={LINES} />
          <button type="submit" className="rounded bg-accent px-3 py-1 font-semibold text-bg">
            {t("categories.add")}
          </button>
        </form>
        {error && (
          <p role="alert" className="text-danger">
            {error}
          </p>
        )}
      </section>
      {loaded && (
        <div className="grid gap-12 lg:grid-cols-2">
          <Side title={t("categories.expenses")} lines={LINES.filter(isExpense)} categories={categories} reload={reload} />
          <Side title={t("categories.income")} lines={LINES.filter((line) => !isExpense(line))} categories={categories} reload={reload} />
        </div>
      )}
    </div>
  );
}

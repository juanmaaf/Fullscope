import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { attempt, send, useList } from "./api";
import { categoryName, type Category } from "./categories";

// Category rules (#136): text in a bank row's label picks its category on import.
// API: backend/fullscope/rules/routes.py.
export type Rule = { id: number; text: string; category_id: number };

export const TEXT_MAX = 100;
const input = "rounded border border-border bg-surface px-2 py-1";
const isExpense = (category: Category) => category.parent_code.startsWith("6");

// Visible categories, expenses then income. `keep` stays listed even when hidden: a rule keeps
// the category it already has (the server allows that, and refuses a newly chosen hidden one).
function CategorySelect({ categories, value, keep }: { categories: Category[]; value?: number; keep?: number }) {
  const { t } = useTranslation();
  const shown = categories.filter((c) => !c.hidden || c.id === keep);
  return (
    <select name="category_id" aria-label={t("rules.category")} defaultValue={value ?? ""} required className={input}>
      <option value="" disabled>
        {t("imports.chooseCategory")}
      </option>
      {[true, false].map((expense) => (
        <optgroup key={String(expense)} label={t(expense ? "categories.expenses" : "categories.income")}>
          {shown
            .filter((c) => isExpense(c) === expense)
            .map((c) => (
              <option key={c.id} value={c.id}>
                {categoryName(c)}
              </option>
            ))}
        </optgroup>
      ))}
    </select>
  );
}

const formRule = (form: HTMLFormElement) => {
  const data = new FormData(form);
  return { text: String(data.get("text")), category_id: Number(data.get("category_id")) };
};

function RuleRow({ rule, categories, first, last, onMove, onChange }: { rule: Rule; categories: Category[]; first: boolean; last: boolean; onMove: (step: -1 | 1) => void; onChange: (request: Promise<Response>) => Promise<string> }) {
  const { t } = useTranslation();
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState("");
  const category = categories.find((c) => c.id === rule.category_id);
  const name = category ? categoryName(category) : "";
  const path = `/api/rules/${rule.id}`;

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const message = await onChange(send("PUT", path, formRule(event.currentTarget)));
    setError(message);
    if (!message) setEditing(false);
  }

  async function remove() {
    if (window.confirm(t("rules.confirmDelete", { text: rule.text }))) setError(await onChange(send("DELETE", path)));
  }

  if (editing) {
    return (
      <li className="flex flex-col gap-2 border-b border-border py-3 last:border-0">
        <form onSubmit={save} className="flex flex-wrap items-center gap-2">
          <input name="text" aria-label={t("rules.text")} defaultValue={rule.text} required maxLength={TEXT_MAX} className={input} />
          <CategorySelect categories={categories} value={rule.category_id} keep={rule.category_id} />
          <button type="submit" className="rounded bg-accent px-3 py-1 font-semibold text-bg">
            {t("common.save")}
          </button>
          <button type="button" onClick={() => (setEditing(false), setError(""))} className="px-3 py-1">
            {t("common.cancel")}
          </button>
          <button type="button" onClick={remove} className="px-3 py-1 text-sm text-muted hover:text-text">
            {t("common.delete")}
          </button>
        </form>
        {error && (
          <p role="alert" className="text-danger">
            {error}
          </p>
        )}
      </li>
    );
  }
  return (
    <li className="flex flex-wrap items-baseline gap-x-6 gap-y-1 border-b border-border py-2 last:border-0">
      <span className="grow break-words">{t("rules.line", { text: rule.text, category: name })}</span>
      <span className="flex gap-4 text-sm">
        <button type="button" onClick={() => !first && onMove(-1)} aria-disabled={first} aria-label={t("rules.moveUp", { text: rule.text })} className="text-muted hover:text-text aria-disabled:opacity-40">
          {t("rules.up")}
        </button>
        <button type="button" onClick={() => !last && onMove(1)} aria-disabled={last} aria-label={t("rules.moveDown", { text: rule.text })} className="text-muted hover:text-text aria-disabled:opacity-40">
          {t("rules.down")}
        </button>
        <button type="button" onClick={() => setEditing(true)} aria-label={`${t("common.edit")} ${rule.text}`} className="text-muted hover:text-text">
          {t("common.edit")}
        </button>
      </span>
    </li>
  );
}

export function Rules() {
  const { t } = useTranslation();
  const { items: rules, error, loaded, change, reload } = useList<Rule>("/api/rules");
  const { items: categories } = useList<Category>("/api/categories");
  const [moveError, setMoveError] = useState("");

  async function add(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    if (await change(send("POST", "/api/rules", formRule(form)))) form.reset();
  }

  // A row's own error shows under it; the list reloads on success.
  async function rowChange(request: Promise<Response>): Promise<string> {
    const message = await attempt(request);
    if (!message) reload();
    return message;
  }

  async function move(index: number, step: -1 | 1) {
    const ids = rules.map((r) => r.id);
    [ids[index], ids[index + step]] = [ids[index + step], ids[index]];
    const message = await attempt(send("PUT", "/api/rules/order", { rule_ids: ids }));
    setMoveError(message);
    if (!message) reload();
  }

  return (
    <div className="flex flex-col gap-10">
      <section className="flex flex-col gap-3">
        <p className="max-w-prose text-muted">{t("rules.intro")}</p>
        <h2 className="text-lg font-semibold">{t("rules.addTitle")}</h2>
        <form onSubmit={add} className="flex flex-wrap gap-2">
          <input name="text" aria-label={t("rules.text")} placeholder={t("rules.textPlaceholder")} required maxLength={TEXT_MAX} className={input} />
          <CategorySelect categories={categories} />
          <button type="submit" className="rounded bg-accent px-3 py-1 font-semibold text-bg">
            {t("rules.add")}
          </button>
        </form>
        {error && (
          <p role="alert" className="text-danger">
            {error}
          </p>
        )}
      </section>
      {loaded && (
        <section className="flex flex-col gap-2">
          <h2 className="text-lg font-semibold">{t("rules.listTitle")}</h2>
          {rules.length === 0 ? (
            <p className="text-muted">{t("rules.none")}</p>
          ) : (
            <>
              <p className="text-sm text-muted">{t("rules.order")}</p>
              <ol>
                {rules.map((rule, i) => (
                  <RuleRow key={rule.id} rule={rule} categories={categories} first={i === 0} last={i === rules.length - 1} onMove={(step) => move(i, step)} onChange={rowChange} />
                ))}
              </ol>
            </>
          )}
          {moveError && (
            <p role="alert" className="text-danger">
              {moveError}
            </p>
          )}
        </section>
      )}
    </div>
  );
}

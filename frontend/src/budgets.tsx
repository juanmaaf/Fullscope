import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router";
import { attempt, send, today, unreachable, useList } from "./api";
import { categoryName, isExpense, LINES, type Category } from "./categories";
import { monthEnd, monthName } from "./close";
import { formatAmount, formatDate } from "./format";
import { systemName } from "./journal";
import { useBase } from "./layout";
import { StatementRows, type StatementRow } from "./statement";

// Budgets API (backend/fullscope/budgets/routes.py, ADR-0023): a limit per expense category,
// PGC 6 line or cash spending, from a month until changed. Every amount is in the base currency.
type Bar = {
  category_id: number | null;
  line: string | null; // a PGC 6 parent code, or 629.EF
  limit: string;
  spent: string; // net of refunds, as the income statement counts it
  over: string; // "0.00" within the limit
  left: string; // "0.00" past the limit
  pace: string | null; // this month only: the day's share of the limit
  rows: StatementRow[];
};
type Budgets = { month: string; currency: string; bars: Bar[]; missing: { currency: string; date: string }[] };

const CASH_SPENDING = "629.EF";
const primary = "rounded bg-accent px-3 py-1 font-medium text-bg hover:opacity-90";

// Did I stay within my budget? Each limit in force in a month, spent against it (#181).
export function BudgetsPage() {
  const { t } = useTranslation();
  const [params, setParams] = useSearchParams();
  const month = params.get("month") ?? today().slice(0, 7);
  const [data, setData] = useState<Budgets | null>(null);
  const [error, setError] = useState("");
  const { items: accounts } = useList<{ id: number; name: string }>("/api/accounts");
  const { items: categories } = useList<Category>("/api/categories");

  // Waits for the base currency: until then the layout asks for it.
  const base = useBase();
  const load = useCallback(() => {
    if (!base) return;
    fetch(`/api/budgets?month=${month}&today=${today()}`)
      .then((response) => (response.ok ? response.json() : Promise.reject(new Error())))
      .then((body: Budgets) => {
        setData(body);
        setError("");
      })
      .catch(() => setError(unreachable()));
  }, [month, base]);
  useEffect(load, [load]);

  const go = (offset: number) => setParams({ month: monthEnd(`${month}-01`, offset).slice(0, 7) });
  const name = monthName(`${month}-01`);
  const shown = data?.month === month ? data : null;
  const lineLabel = (code: string) => (code === CASH_SPENDING ? systemName(code) : t(`categoryLines.${code}` as "categoryLines.602"));
  const label = (bar: Bar) => {
    const category = categories.find((c) => c.id === bar.category_id);
    return category ? categoryName(category) : lineLabel(bar.line ?? "");
  };
  // A row's own category, as the income statement shows it; else the bar's (cash spending).
  const rowLabel = (row: StatementRow, bar: Bar) => {
    const category = categories.find((c) => c.id === row.category_id);
    return category ? categoryName(category) : label(bar);
  };
  const within = shown ? shown.bars.filter((bar) => Number(bar.over) === 0).length : 0;

  return (
    <div className="flex flex-col gap-10">
      <div className="flex flex-col gap-4">
        <h1 className="text-xl font-semibold">{t("budgets.title")}</h1>
        <div className="flex flex-wrap items-baseline gap-x-6 gap-y-2">
          <h2 className="grow text-lg font-semibold">{name}</h2>
          <span className="flex gap-6">
            <button type="button" onClick={() => go(-1)} className="text-accent hover:underline">
              {t("statement.previous")}
            </button>
            <button type="button" onClick={() => go(1)} className="text-accent hover:underline">
              {t("statement.next")}
            </button>
          </span>
        </div>
        {error && (
          <p role="alert" className="text-danger">
            {error}
          </p>
        )}
        {shown && shown.bars.length > 0 && <p className="text-3xl font-semibold">{t("budgets.within", { count: shown.bars.length, within })}</p>}
        {shown && shown.missing.length > 0 && (
          <p className="text-sm text-muted">
            {t("statement.missing", { list: shown.missing.map((m) => `${m.currency} ${formatDate(m.date)}`).join(", ") })}{" "}
            <Link to="/rates" className="text-accent hover:underline">
              {t("nav.rates")}
            </Link>
          </p>
        )}
      </div>
      {shown &&
        (shown.bars.length === 0 ? (
          <p className="text-muted">{t("budgets.empty", { month: name })}</p>
        ) : (
          <ul aria-label={t("budgets.title")} className="flex flex-col">
            {shown.bars.map((bar) => (
              <li key={`${bar.category_id}-${bar.line}`}>
                <BarRow bar={bar} label={label(bar)} rowLabel={(row) => rowLabel(row, bar)} currency={shown.currency} accounts={accounts} />
              </li>
            ))}
          </ul>
        ))}
      {base && <LimitForm month={month} categories={categories} lineLabel={lineLabel} onSaved={load} />}
    </div>
  );
}

type BarProps = { bar: Bar; label: string; rowLabel: (row: StatementRow) => string; currency: string; accounts: { id: number; name: string }[] };

// Spent against the limit; opens to the rows behind spent, as the income statement shows them.
function BarRow({ bar, label, rowLabel, currency, accounts }: BarProps) {
  const { t } = useTranslation();
  const limit = Number(bar.limit);
  const over = Number(bar.over) > 0;
  // The figures in words come from the API; the numbers here only size the bar.
  const width = Math.min(100, Math.max(0, (Number(bar.spent) / limit) * 100));
  const pace = bar.pace === null ? null : Math.min(100, (Number(bar.pace) / limit) * 100);
  return (
    <details className="group border-b border-border">
      <summary className="flex cursor-pointer list-none flex-col gap-1 py-3 [&::-webkit-details-marker]:hidden">
        <span className="flex items-baseline gap-2">
          <span aria-hidden="true" className="inline-block w-3 origin-center text-center text-muted transition-transform group-open:rotate-90 motion-reduce:transition-none">
            ›
          </span>
          <span className="grow">{label}</span>
          <span className="whitespace-nowrap tabular-nums">
            {t("budgets.spentOf", { spent: formatAmount(bar.spent, currency), limit: formatAmount(bar.limit, currency) })}
          </span>
        </span>
        <span aria-hidden="true" className="relative ml-5 h-2 rounded-full bg-track">
          <span className={`absolute inset-y-0 left-0 rounded-full ${over ? "bg-warning" : "bg-text"}`} style={{ width: `${width}%` }} />
          {pace !== null && <span className="absolute -inset-y-1 w-0.5 bg-muted" style={{ left: `${pace}%` }} />}
        </span>
        <span className="ml-5 flex flex-wrap gap-x-4 text-sm text-muted">
          <span className={over ? "font-medium text-warning" : undefined}>
            {over ? t("budgets.over", { amount: formatAmount(bar.over, currency) }) : t("budgets.left", { amount: formatAmount(bar.left, currency) })}
          </span>
          {bar.pace !== null && <span>{t("budgets.pace", { amount: formatAmount(bar.pace, currency) })}</span>}
        </span>
      </summary>
      {bar.rows.length === 0 ? (
        <p className="mb-3 pl-5 text-sm text-muted">{t("budgets.noRows")}</p>
      ) : (
        <StatementRows rows={bar.rows} label={rowLabel} currency={currency} accounts={accounts} />
      )}
    </details>
  );
}

type FormProps = { month: string; categories: Category[]; lineLabel: (code: string) => string; onSaved: () => void };

// Set, change or remove a limit from a month on. The target is "line:602" or "category:12".
function LimitForm({ month, categories, lineLabel, onSaved }: FormProps) {
  const { t } = useTranslation();
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const lines = [...LINES.filter(isExpense), CASH_SPENDING];
  const expenses = categories.filter((c) => isExpense(c.parent_code) && !c.hidden);

  async function save(form: HTMLFormElement, remove: boolean) {
    const data = new FormData(form);
    const [kind, id] = String(data.get("target")).split(":");
    const from = String(data.get("month"));
    const body = {
      ...(kind === "line" ? { line: id } : { category_id: Number(id) }),
      month: from,
      amount: remove ? null : String(data.get("amount")).trim(),
    };
    const message = await attempt(send("PUT", "/api/budgets/limits", body));
    setError(message);
    if (message) return setNotice("");
    setNotice(t(remove ? "budgets.removed" : "budgets.saved", { month: monthName(`${from}-01`) }));
    onSaved();
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void save(event.currentTarget, false);
  }

  return (
    <section className="flex flex-col gap-3">
      <h2 className="text-lg font-semibold">{t("budgets.setTitle")}</h2>
      <form onSubmit={submit} className="flex flex-wrap items-end gap-3">
        <label className="flex flex-col gap-1">
          {t("budgets.target")}
          <select name="target" required defaultValue="" className="rounded border border-border bg-surface px-2 py-1">
            <option value="" disabled>
              {t("budgets.choose")}
            </option>
            <optgroup label={t("budgets.lines")}>
              {lines.map((code) => (
                <option key={code} value={`line:${code}`}>
                  {lineLabel(code)}
                </option>
              ))}
            </optgroup>
            <optgroup label={t("budgets.categories")}>
              {expenses.map((c) => (
                <option key={c.id} value={`category:${c.id}`}>
                  {categoryName(c)}
                </option>
              ))}
            </optgroup>
          </select>
        </label>
        <label className="flex flex-col gap-1">
          {t("budgets.from")}
          <input name="month" type="month" required defaultValue={month} key={month} className="rounded border border-border bg-surface px-2 py-1" />
        </label>
        <label className="flex flex-col gap-1">
          {t("budgets.amount")}
          <input name="amount" inputMode="decimal" className="w-32 rounded border border-border bg-surface px-2 py-1 text-right tabular-nums" />
        </label>
        <button type="submit" className={primary}>
          {t("budgets.save")}
        </button>
        <button
          type="button"
          onClick={(event) => {
            const form = event.currentTarget.form;
            if (form?.reportValidity()) void save(form, true);
          }}
          className="text-muted hover:text-text"
        >
          {t("budgets.remove")}
        </button>
      </form>
      <p className="text-sm text-muted">{t("budgets.hint")}</p>
      {notice && <p role="status">{notice}</p>}
      {error && (
        <p role="alert" className="text-danger">
          {error}
        </p>
      )}
    </section>
  );
}

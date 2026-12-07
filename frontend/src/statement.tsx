import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router";
import { today, unreachable, useList } from "./api";
import { categoryName, type Category } from "./categories";
import { monthEnd, monthName } from "./close";
import { formatAmount, formatDate } from "./format";
import { systemName } from "./journal";
import { useBase } from "./layout";

// Statement API (backend/fullscope/statement/routes.py, #163): one month by PGC line. Income and
// expenses are both shown positive; a line is the exact sum of its rows' base amounts.
type Row = {
  entry_id: number | null; // null: worked out from balances (cash spending, depreciation)
  date: string;
  note: string | null;
  account_id: number | null;
  category_id: number | null;
  currency: string;
  amount: string;
  rate: string | null;
  base_amount: string;
};
export type StatementRow = Row;
type Line = { code: string; total: string; rows: Row[] };

type RowsProps = { rows: Row[]; label: (row: Row) => string; currency: string; accounts: { id: number; name: string }[] };

// The rows behind a figure: date, entry (linked to the journal) and account, base amount.
// Also opens a budget bar (budgets.tsx).
export function StatementRows({ rows, label, currency, accounts }: RowsProps) {
  const accountName = (id: number | null) => accounts.find((a) => a.id === id)?.name ?? "";
  return (
    // Fixed widths, so every line's rows share the same columns.
    <table className="mb-3 w-full table-fixed border-collapse text-sm">
      <colgroup>
        <col className="w-32" />
        <col />
        <col className="w-28" />
      </colgroup>
      <tbody>
        {rows.map((row, i) => (
          <tr key={i} className="align-baseline text-muted">
            <td className="py-1 pr-4 pl-5 whitespace-nowrap">{formatDate(row.date)}</td>
            <td className="py-1 pr-4 [overflow-wrap:anywhere]">
              {row.entry_id === null ? (
                label(row)
              ) : (
                <Link to={`/journal/${row.entry_id}`} className="text-accent hover:underline">
                  {row.note || label(row)}
                </Link>
              )}
              <span className="block">{accountName(row.account_id)}</span>
            </td>
            <td className="py-1 text-right whitespace-nowrap tabular-nums">
              {formatAmount(row.base_amount, currency)}
              {/* A foreign amount sits under its translation (ADR-0021). */}
              {row.currency !== currency && <span className="block">{formatAmount(row.amount, row.currency)}</span>}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
type Statement = {
  month: string;
  currency: string;
  income: Line[];
  expenses: Line[];
  total_income: string;
  total_expenses: string;
  result: string;
  missing: { currency: string; date: string }[];
};

// One month's income and expenses (#163), starting on the last month that has ended.
export function StatementPage() {
  const { t } = useTranslation();
  const [params, setParams] = useSearchParams();
  const month = params.get("month") ?? monthEnd(today(), -1).slice(0, 7);
  const [data, setData] = useState<Statement | null>(null);
  const [error, setError] = useState("");
  const { items: accounts } = useList<{ id: number; name: string }>("/api/accounts");
  const { items: categories } = useList<Category>("/api/categories");

  // Waits for the base currency: until then the layout asks for it.
  const base = useBase();
  useEffect(() => {
    if (!base) return;
    fetch(`/api/statement?month=${month}`)
      .then((response) => (response.ok ? response.json() : Promise.reject(new Error())))
      .then((body: Statement) => {
        setData(body);
        setError("");
      })
      .catch(() => setError(unreachable()));
  }, [month, base]);

  const go = (offset: number) => setParams({ month: monthEnd(`${month}-01`, offset).slice(0, 7) });
  const name = monthName(`${month}-01`);
  const shown = data?.month === month ? data : null;
  // A category parent's line (602 Purchases), or a system account's (629.EF Cash spending).
  const lineLabel = (code: string) => t(`categoryLines.${code}` as "categoryLines.602", { defaultValue: systemName(code) });
  // A row's category, or for a system line (cash spending, tax withheld) the line's own name.
  const rowLabel = (row: Row, code: string) => {
    const category = categories.find((c) => c.id === row.category_id);
    return category ? categoryName(category) : systemName(code);
  };
  function section(title: string, totalLabel: string, lines: Line[], total: string, currency: string) {
    return (
      <section className="flex flex-col gap-2">
        <h2 className="text-lg font-semibold">{title}</h2>
        {lines.map((line) => (
          <details key={line.code} className="group border-b border-border">
            <summary className="flex cursor-pointer list-none items-baseline gap-2 py-2 [&::-webkit-details-marker]:hidden">
              {/* Turns when open: the line opens to the rows behind it. */}
              <span aria-hidden="true" className="inline-block w-3 origin-center text-center text-muted transition-transform group-open:rotate-90 motion-reduce:transition-none">
                ›
              </span>
              <span className="grow">{lineLabel(line.code)}</span>
              <span className="whitespace-nowrap tabular-nums">{formatAmount(line.total, currency)}</span>
            </summary>
            <StatementRows rows={line.rows} label={(row) => rowLabel(row, line.code)} currency={currency} accounts={accounts} />
          </details>
        ))}
        <p className="flex items-baseline gap-4 py-2 pl-5 font-semibold">
          <span className="grow">{totalLabel}</span>
          <span className="whitespace-nowrap tabular-nums">{formatAmount(total, currency)}</span>
        </p>
      </section>
    );
  }

  return (
    <div className="flex flex-col gap-10">
      <div className="flex flex-col gap-4">
        <h1 className="text-xl font-semibold">{t("statement.title")}</h1>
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
        {shown && (
          <div className="flex flex-col gap-1">
            <p className="text-3xl font-semibold tabular-nums">
              {shown.result.startsWith("-")
                ? t("statement.overspent", { amount: formatAmount(shown.result.slice(1), shown.currency) })
                : t("statement.saved", { amount: formatAmount(shown.result, shown.currency) })}
            </p>
            <p className="text-muted">
              {t("statement.summary", { income: formatAmount(shown.total_income, shown.currency), expenses: formatAmount(shown.total_expenses, shown.currency) })}
            </p>
          </div>
        )}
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
        (shown.income.length + shown.expenses.length === 0 ? (
          <p className="text-muted">{t("statement.empty", { month: name })}</p>
        ) : (
          <>
            {section(t("statement.income"), t("statement.totalIncome"), shown.income, shown.total_income, shown.currency)}
            {section(t("statement.expenses"), t("statement.totalExpenses"), shown.expenses, shown.total_expenses, shown.currency)}
          </>
        ))}
    </div>
  );
}

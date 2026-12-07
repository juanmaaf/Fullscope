import { useId, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { attempt, send, useList } from "./api";
import type { BalanceAccount } from "./balances";
import { categoryName, type Category } from "./categories";
import { amountInput, formatAmount, formatChange, formatDate, parseAmount } from "./format";

// Flags API (backend/fullscope/flags/routes.py): gaps between two balances that the entries
// don't explain (#138, ADR-0015). Worked out on each request; amounts in the account's currency.
export type Flag = { account_id: number; currency: string; from: string; to: string; amount: string; before: string; after: string };

// What an adjustment saves: `amount` is the signed change to the account's amount; no category means Unexplained changes (117).
export type AdjustmentValues = { date: string; amount: string; category_id: number | null; note: string | null };

const field = "flex flex-col gap-1";
const input = "rounded border border-border bg-surface px-2 py-1";

// An account's open flags, each with the two ways to settle it (ADR-0017). Nothing when there are none.
export function Flags({ account }: { account: BalanceAccount }) {
  const { t } = useTranslation();
  const { items: flags, error, reload } = useList<Flag>(`/api/flags?account_id=${account.id}`);
  const [open, setOpen] = useState<string | null>(null); // the `to` date of the flag being adjusted

  if (flags.length === 0) {
    return (
      error && (
        <p role="alert" className="text-danger">
          {error}
        </p>
      )
    );
  }
  async function save(values: AdjustmentValues): Promise<string> {
    const message = await attempt(send("POST", "/api/entries", { template: "adjustment", account_id: account.id, ...values }));
    if (!message) {
      setOpen(null);
      reload(); // the flag it settles goes away
    }
    return message;
  }
  return (
    <section className="flex flex-col gap-2">
      <h2 className="text-lg font-semibold">{t("flags.title")}</h2>
      <p className="text-sm text-muted">{t("flags.why")}</p>
      <ul>
        {flags.map((flag) => (
          <li key={flag.to} className="flex flex-col gap-3 border-b border-border py-3 last:border-0">
            <div className="flex flex-wrap items-baseline gap-x-6 gap-y-1">
              <span className="grow">
                {t("flags.dates", { from: formatDate(flag.from), to: formatDate(flag.to) })}
                <span className="block text-sm text-muted">
                  {t("flags.between", { before: formatAmount(flag.before, flag.currency), after: formatAmount(flag.after, flag.currency) })}
                </span>
              </span>
              <span className="whitespace-nowrap">{formatChange(flag.amount, flag.currency)}</span>
            </div>
            {open === flag.to ? (
              <AdjustmentForm
                account={account}
                initial={{ date: flag.to, amount: flag.amount, category_id: null, note: null }}
                onSave={save}
                onCancel={() => setOpen(null)}
              />
            ) : (
              <div className="flex flex-wrap gap-x-6 gap-y-1 text-sm">
                <button type="button" onClick={() => setOpen(flag.to)} className="text-accent hover:underline">
                  {t("flags.adjust")}
                </button>
                <Link to={`/imports?account=${account.id}`} className="text-accent hover:underline">
                  {t("flags.import")}
                </Link>
              </div>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

type FormProps = {
  account: BalanceAccount;
  initial: AdjustmentValues;
  onSave: (values: AdjustmentValues) => Promise<string>; // the error to show, or ""
  onCancel: () => void;
};

// An adjustment's date, signed amount, what it counts as (Unexplained changes or any visible category) and note.
export function AdjustmentForm({ account, initial, onSave, onCancel }: FormProps) {
  const { t } = useTranslation();
  const { items: categories } = useList<Category>("/api/categories");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const hint = useId();
  const choices = categories.filter((c) => !c.hidden || c.id === initial.category_id);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const amount = parseAmount(String(data.get("amount")));
    if ("error" in amount) return setError(t(amount.error));
    if (saving) return;
    setSaving(true);
    const category = String(data.get("category_id"));
    const message = await onSave({
      date: String(data.get("date")),
      amount: amount.value,
      category_id: category ? Number(category) : null,
      note: String(data.get("note")) || null,
    });
    setSaving(false);
    setError(message);
  }

  const owed = account.kind === "liability";
  return (
    <form onSubmit={submit} className="flex max-w-md flex-col gap-4">
      <div className="flex flex-wrap gap-4">
        <label className={field}>
          {t("entry.date")}
          <input name="date" type="date" defaultValue={initial.date} required className={input} />
        </label>
        <label className={field}>
          {t("flags.amount", { currency: account.currency })}
          <input name="amount" inputMode="decimal" defaultValue={amountInput(initial.amount)} required aria-describedby={hint} className={input} />
        </label>
      </div>
      <p id={hint} className="text-sm text-muted">
        {t(owed ? "flags.hintOwed" : "flags.hintBalance")}
      </p>
      <label className={field}>
        {t("flags.countsAs")}
        <select name="category_id" key={choices.length} defaultValue={initial.category_id ?? ""} className={input}>
          <option value="">{t("systemNames.117")}</option>
          {choices.map((c) => (
            <option key={c.id} value={c.id}>
              {categoryName(c)}
            </option>
          ))}
        </select>
      </label>
      <label className={field}>
        {t("entry.note")}
        <input name="note" defaultValue={initial.note ?? ""} maxLength={1000} className={input} />
      </label>
      {error && (
        <p role="alert" className="text-danger">
          {error}
        </p>
      )}
      <div className="flex flex-wrap items-center gap-4">
        <button type="submit" disabled={saving} className="rounded bg-accent px-3 py-1 font-semibold text-bg disabled:opacity-60">
          {t("flags.save")}
        </button>
        <button type="button" onClick={onCancel} className="px-3 py-1">
          {t("common.cancel")}
        </button>
      </div>
    </form>
  );
}

// The overview's one line: how many gaps wait, and the accounts that have them.
export function GapsToExplain({ flags, accounts }: { flags: Flag[]; accounts: { id: number; name: string }[] }) {
  const { t } = useTranslation();
  if (flags.length === 0) return null;
  const flagged = accounts.filter((a) => flags.some((f) => f.account_id === a.id));
  return (
    <p className="text-sm text-muted">
      {t("flags.toExplain", { count: flags.length })}{" "}
      {flagged.map((a, i) => (
        <span key={a.id}>
          {i > 0 && ", "}
          <Link to={`/accounts/${a.id}`} className="text-accent hover:underline">
            {a.name}
          </Link>
        </span>
      ))}
    </p>
  );
}

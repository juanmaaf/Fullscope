import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { send, today, useList } from "./api";
import { formatAmount, formatDate, parseAmount } from "./format";

// Balances API (backend/fullscope/balances/routes.py). Amounts are decimal strings, never numbers.
type Balance = { date: string; amount: string };
export type BalanceAccount = { id: number; name: string; kind: "asset" | "liability"; currency: string };


export function Balances({ account }: { account: BalanceAccount }) {
  const { t } = useTranslation();
  const path = `/api/accounts/${account.id}/balances`;
  const { items: balances, error, change } = useList<Balance>(path);
  const [typo, setTypo] = useState("");

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const amount = parseAmount(String(data.get("amount")));
    setTypo("error" in amount ? t(amount.error) : "");
    if ("error" in amount) return;
    if (await change(send("PUT", `${path}/${data.get("date")}`, { amount: amount.value }))) {
      form.reset();
    }
  }

  function remove(balance: Balance) {
    if (window.confirm(t("balances.confirmDelete", { date: formatDate(balance.date) }))) change(send("DELETE", `${path}/${balance.date}`));
  }

  const label = t(account.kind === "liability" ? "balances.amountOwed" : "balances.balance");
  return (
    <section className="mt-6 flex flex-col gap-2">
      <h2 className="text-xl font-semibold">{account.name}</h2>
      <form onSubmit={save} className="flex gap-2">
        <input name="date" type="date" aria-label={t("balances.date")} defaultValue={today()} required className="rounded border border-border bg-surface px-2 py-1" />
        <input
          name="amount"
          aria-label={t("balances.amountLabel", { label, currency: account.currency })}
          placeholder={t("balances.amountPlaceholder", { label })}
          inputMode="decimal"
          required
          className="rounded border border-border bg-surface px-2 py-1"
        />
        <button type="submit" className="rounded bg-accent px-3 py-1 text-bg">
          {t("balances.save")}
        </button>
      </form>
      {(typo || error) && (
        <p role="alert" className="text-danger">
          {typo || error}
        </p>
      )}
      <ul>
        {balances.map((balance) => (
          <li key={balance.date} className="flex gap-2">
            <span className="grow tabular-nums">
              {formatDate(balance.date)} · {formatAmount(balance.amount, account.currency)}
            </span>
            <button onClick={() => remove(balance)}>{t("common.delete")}</button>
          </li>
        ))}
      </ul>
    </section>
  );
}

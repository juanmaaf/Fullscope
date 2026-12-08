import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { send, today, useList } from "./api";
import { formatAmount, formatDate, parseAmount } from "./format";

// Balances API (backend/fullscope/balances/routes.py). Amounts are decimal strings, never numbers.
type Balance = { date: string; amount: string };
export type BalanceAccount = { id: number; name: string; kind: "asset" | "liability"; currency: string; type?: string };


// onChange: called after a balance is saved or deleted. as: a wallet's balances are counts (#160),
// a vehicle's are values (#165).
export function Balances({ account, onChange, as }: { account: BalanceAccount; onChange?: () => void; as?: "count" | "value" }) {
  const { t } = useTranslation();
  const path = `/api/accounts/${account.id}/balances`;
  const { items: balances, error, loaded, change } = useList<Balance>(path);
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
      onChange?.();
    }
  }

  async function remove(balance: Balance) {
    if (!window.confirm(t("balances.confirmDelete", { date: formatDate(balance.date) }))) return;
    if (await change(send("DELETE", `${path}/${balance.date}`))) onChange?.();
  }

  const liability = account.kind === "liability";
  const label = t(liability ? "balances.amountOwed" : as ? `balances.${as}` : "balances.balance");
  const day = today();
  return (
    <div className="flex flex-col gap-10">
      <form onSubmit={save} className="flex flex-col gap-2">
        <div className="flex flex-wrap gap-2">
          <input name="date" type="date" aria-label={t("balances.date")} defaultValue={day} required className="rounded border border-border bg-surface px-2 py-1" />
          <input
            name="amount"
            aria-label={t("balances.amountLabel", { label, currency: account.currency })}
            placeholder={t("balances.amountPlaceholder", { label })}
            inputMode="decimal"
            required
            className="rounded border border-border bg-surface px-2 py-1"
          />
          <button type="submit" className="rounded bg-accent px-3 py-1 font-semibold text-bg">
            {t("balances.save")}
          </button>
        </div>
        {/* A person's balance is signed (ADR-0024). */}
        {account.type === "person" && <p className="text-sm text-muted">{t("balances.personHint")}</p>}
        {(typo || error) && (
          <p role="alert" className="text-danger">
            {typo || error}
          </p>
        )}
      </form>
      <section className="flex flex-col gap-2">
        <h2 className="text-lg font-semibold">{t(liability ? "balances.owedTitle" : as ? `balances.${as}sTitle` : "balances.title")}</h2>
        {/* Only once loaded: before that, or when the load fails, "no balances" would be wrong. */}
        {balances.length === 0 ? (
          loaded && <p className="text-muted">{t("common.noBalances")}</p>
        ) : (
          <ul>
            {balances.map((balance) => (
              <li key={balance.date} className="flex flex-wrap items-baseline gap-x-6 gap-y-1 border-b border-border py-2 last:border-0">
                <span className="grow">
                  {formatDate(balance.date)}
                  {/* Net worth counts a balance from its date on (ISO dates compare as text). */}
                  {balance.date > day && <span className="ml-3 text-sm text-muted">{t("balances.notCounted")}</span>}
                </span>
                <span className={liability ? "text-liability" : ""}>{formatAmount(balance.amount, account.currency)}</span>
                <button onClick={() => remove(balance)} className="text-sm text-muted hover:text-text">
                  {t("common.delete")}
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

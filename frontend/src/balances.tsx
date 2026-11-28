import { useCallback, useEffect, useState, type FormEvent } from "react";
import { attempt, send, unreachable } from "./api";

// Balances API (backend/fullscope/balances/routes.py). Amounts are decimal strings, never numbers.
type Balance = { date: string; amount: string };
export type BalanceAccount = { id: number; name: string; kind: "asset" | "liability"; currency: string };

// Today as YYYY-MM-DD in the user's time zone (en-CA formats dates that way).
const today = () => new Date().toLocaleDateString("en-CA");

export function Balances({ account }: { account: BalanceAccount }) {
  const [balances, setBalances] = useState<Balance[]>([]);
  const [error, setError] = useState("");
  const path = `/api/accounts/${account.id}/balances`;

  const load = useCallback(() => {
    fetch(path)
      .then((response) => (response.ok ? response.json() : Promise.reject(new Error())))
      .then(setBalances)
      .catch(() => setError(unreachable));
  }, [path]);

  useEffect(load, [load]);

  async function change(request: Promise<Response>): Promise<boolean> {
    const message = await attempt(request);
    setError(message);
    if (!message) load();
    return !message;
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    if (await change(send("PUT", `${path}/${data.get("date")}`, { amount: data.get("amount") }))) {
      form.reset();
    }
  }

  function remove(balance: Balance) {
    if (window.confirm(`Delete the balance of ${balance.date}?`)) change(send("DELETE", `${path}/${balance.date}`));
  }

  const amountLabel = account.kind === "liability" ? "Amount owed" : "Balance";
  return (
    <section className="mt-6 flex flex-col gap-2">
      <h2 className="text-xl font-semibold">{account.name}</h2>
      <form onSubmit={save} className="flex gap-2">
        <input name="date" type="date" aria-label="Date" defaultValue={today()} required className="rounded border px-2 py-1" />
        <input
          name="amount"
          aria-label={`${amountLabel} (${account.currency})`}
          placeholder={`${amountLabel}, e.g. 1234.56`}
          inputMode="decimal"
          required
          className="rounded border px-2 py-1"
        />
        <button type="submit" className="rounded bg-black px-3 py-1 text-white">
          Save balance
        </button>
      </form>
      {error && (
        <p role="alert" className="text-red-700">
          {error}
        </p>
      )}
      <ul>
        {balances.map((balance) => (
          <li key={balance.date} className="flex gap-2">
            <span className="grow">
              {balance.date} · {balance.amount} {account.currency}
            </span>
            <button onClick={() => remove(balance)}>Delete</button>
          </li>
        ))}
      </ul>
    </section>
  );
}

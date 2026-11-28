import { useCallback, useEffect, useState, type FormEvent } from "react";
import { attempt, send, unreachable } from "./api";

// Base currency and rates API (backend/fullscope/rates/routes.py). Rates are decimal strings.
type Rate = { currency: string; date: string; rate: string };

const today = () => new Date().toLocaleDateString("en-CA");

export function BaseCurrencyPrompt({ onSet }: { onSet: () => void }) {
  const [error, setError] = useState("");

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const code = new FormData(event.currentTarget).get("code");
    const message = await attempt(send("PUT", "/api/base-currency", { code }));
    setError(message);
    if (!message) onSet();
  }

  return (
    <form onSubmit={save} className="mt-6 flex flex-col gap-2 rounded border p-4">
      <h2 className="text-xl font-semibold">Currency for totals</h2>
      <p>Net worth is shown in this currency. It can't be changed later.</p>
      <div className="flex gap-2">
        <input name="code" aria-label="Base currency" placeholder="EUR" maxLength={3} required className="w-20 rounded border px-2 py-1" />
        <button type="submit" className="rounded bg-black px-3 py-1 text-white">
          Set
        </button>
      </div>
      {error && (
        <p role="alert" className="text-red-700">
          {error}
        </p>
      )}
    </form>
  );
}

export function Rates({ base }: { base: string }) {
  const [rates, setRates] = useState<Rate[]>([]);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    fetch("/api/rates")
      .then((response) => (response.ok ? response.json() : Promise.reject(new Error())))
      .then(setRates)
      .catch(() => setError(unreachable));
  }, []);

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
    const path = `/api/rates/${data.get("currency")}/${data.get("date")}`;
    if (await change(send("PUT", path, { rate: data.get("rate") }))) form.reset();
  }

  function remove(rate: Rate) {
    if (window.confirm(`Delete the ${rate.currency} rate of ${rate.date}?`)) {
      change(send("DELETE", `/api/rates/${rate.currency}/${rate.date}`));
    }
  }

  return (
    <section className="mt-6 flex flex-col gap-2">
      <h2 className="text-xl font-semibold">Exchange rates</h2>
      <p>1 unit of a currency = how many {base}, from that date on.</p>
      <form onSubmit={save} className="flex gap-2">
        <input name="currency" aria-label="Rate currency" placeholder="USD" maxLength={3} required className="w-20 rounded border px-2 py-1" />
        <input name="date" type="date" aria-label="Rate date" defaultValue={today()} required className="rounded border px-2 py-1" />
        <input name="rate" aria-label={`Rate in ${base}`} placeholder="0.92" inputMode="decimal" required className="rounded border px-2 py-1" />
        <button type="submit" className="rounded bg-black px-3 py-1 text-white">
          Save rate
        </button>
      </form>
      {error && (
        <p role="alert" className="text-red-700">
          {error}
        </p>
      )}
      <ul>
        {rates.map((rate) => (
          <li key={`${rate.currency}-${rate.date}`} className="flex gap-2">
            <span className="grow">
              {rate.date} · 1 {rate.currency} = {rate.rate} {base}
            </span>
            <button onClick={() => remove(rate)}>Delete</button>
          </li>
        ))}
      </ul>
    </section>
  );
}

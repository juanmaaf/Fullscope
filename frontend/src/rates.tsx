import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import type { Account } from "./accounts";
import { attempt, send, today, useList } from "./api";
import { formatDate, formatNumber, parseAmount } from "./format";

// Base currency and rates API (backend/fullscope/rates/routes.py). Rates are decimal strings.
type Rate = { currency: string; date: string; rate: string };


export function BaseCurrencyPrompt({ onSet }: { onSet: () => void }) {
  const { t } = useTranslation();
  const [error, setError] = useState("");

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const code = new FormData(event.currentTarget).get("code");
    const message = await attempt(send("PUT", "/api/base-currency", { code }));
    setError(message);
    if (!message) onSet();
  }

  return (
    <form onSubmit={save} className="mb-12 flex flex-col gap-2 rounded border border-border bg-surface p-4">
      <h2 className="text-xl font-semibold">{t("rates.baseTitle")}</h2>
      <p>{t("rates.baseHint")}</p>
      {/* Import needs an install with no base currency yet (transfer/service.py). */}
      <p className="text-sm text-muted">
        {t("rates.restore")}{" "}
        <Link to="/settings" className="text-accent hover:underline">
          {t("rates.restoreLink")}
        </Link>
      </p>
      <div className="flex gap-2">
        <input name="code" aria-label={t("rates.baseLabel")} placeholder={t("rates.basePlaceholder")} maxLength={3} required className="w-24 rounded border border-border bg-surface px-2 py-1" />
        <button type="submit" className="rounded bg-accent px-3 py-1 text-bg">
          {t("rates.set")}
        </button>
      </div>
      {error && (
        <p role="alert" className="text-danger">
          {error}
        </p>
      )}
    </form>
  );
}

export function Rates({ base }: { base: string }) {
  const { t } = useTranslation();
  const { items: rates, error, loaded, change } = useList<Rate>("/api/rates");
  const { items: accounts } = useList<Account>("/api/accounts");
  const [typo, setTypo] = useState("");

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const path = `/api/rates/${data.get("currency")}/${data.get("date")}`;
    const rate = parseAmount(String(data.get("rate")));
    // parseAmount allows "-" (an overdrawn balance); a rate never is negative.
    const typo = "error" in rate ? t(rate.error) : rate.value.startsWith("-") ? t("rates.positive") : "";
    setTypo(typo);
    if (typo || "error" in rate) return;
    if (await change(send("PUT", path, { rate: rate.value }))) form.reset();
  }

  function remove(rate: Rate) {
    if (window.confirm(t("rates.confirmDelete", { currency: rate.currency, date: formatDate(rate.date) }))) {
      change(send("DELETE", `/api/rates/${rate.currency}/${rate.date}`));
    }
  }

  // The API sends rates by currency, newest first; group them in that order.
  const groups = new Map<string, Rate[]>();
  for (const rate of rates) groups.set(rate.currency, [...(groups.get(rate.currency) ?? []), rate]);
  // Currencies an account uses with no rate at all: those accounts are left out of net worth.
  const missing = [...new Set(accounts.map((a) => a.currency))].filter((c) => c !== base && !groups.has(c)).sort();
  const example = base === "USD" ? "EUR" : "USD";

  return (
    <div className="flex flex-col gap-12">
      <section className="flex flex-col gap-3">
        <h2 className="text-lg font-semibold">{t("rates.addTitle")}</h2>
        <form onSubmit={save} className="flex flex-wrap gap-2">
          <input name="currency" aria-label={t("rates.currency")} placeholder={t("rates.currencyPlaceholder")} maxLength={3} required className="w-40 rounded border border-border bg-surface px-2 py-1" />
          <input name="date" type="date" aria-label={t("rates.date")} defaultValue={today()} required className="rounded border border-border bg-surface px-2 py-1" />
          <input name="rate" aria-label={t("rates.rateLabel", { base })} placeholder={t("rates.ratePlaceholder")} inputMode="decimal" required className="rounded border border-border bg-surface px-2 py-1" />
          <button type="submit" className="rounded bg-accent px-3 py-1 font-semibold text-bg">
            {t("rates.save")}
          </button>
        </form>
        <p className="text-sm text-muted">{t("rates.meaning", { currency: example, base })}</p>
        {(typo || error) && (
          <p role="alert" className="text-danger">
            {typo || error}
          </p>
        )}
      </section>
      <section className="flex flex-col gap-6">
        <h2 className="text-lg font-semibold">{t("rates.title")}</h2>
        {/* Only once the rates have loaded: before that, every currency would look missing. */}
        {loaded && missing.length > 0 && <p className="text-warning">{t("rates.missing", { currencies: missing.join(", ") })}</p>}
        {loaded && groups.size === 0 && <p className="text-muted">{t("rates.none")}</p>}
        {[...groups].map(([currency, list]) => (
          <div key={currency} className="flex flex-col gap-1">
            <h3 className="font-semibold">{currency}</h3>
            <ul>
              {list.map((rate) => (
                <li key={rate.date} className="flex flex-wrap items-baseline gap-x-6 gap-y-1 border-b border-border py-2 last:border-0">
                  <span className="grow">{formatDate(rate.date)}</span>
                  <span>{t("rates.line", { currency, rate: formatNumber(rate.rate), base })}</span>
                  <button onClick={() => remove(rate)} className="text-sm text-muted hover:text-text">
                    {t("common.delete")}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </section>
    </div>
  );
}

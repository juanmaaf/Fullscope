import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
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
    <form onSubmit={save} className="mt-6 flex flex-col gap-2 rounded border border-border bg-surface p-4">
      <h2 className="text-xl font-semibold">{t("rates.baseTitle")}</h2>
      <p>{t("rates.baseHint")}</p>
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
  const { items: rates, error, change } = useList<Rate>("/api/rates");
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

  return (
    <section className="mt-6 flex flex-col gap-2">
      <h2 className="text-xl font-semibold">{t("rates.title")}</h2>
      <p>{t("rates.hint", { base })}</p>
      <form onSubmit={save} className="flex gap-2">
        <input name="currency" aria-label={t("rates.currency")} placeholder={t("rates.currencyPlaceholder")} maxLength={3} required className="w-40 rounded border border-border bg-surface px-2 py-1" />
        <input name="date" type="date" aria-label={t("rates.date")} defaultValue={today()} required className="rounded border border-border bg-surface px-2 py-1" />
        <input name="rate" aria-label={t("rates.rateLabel", { base })} placeholder={t("rates.ratePlaceholder")} inputMode="decimal" required className="rounded border border-border bg-surface px-2 py-1" />
        <button type="submit" className="rounded bg-accent px-3 py-1 text-bg">
          {t("rates.save")}
        </button>
      </form>
      {(typo || error) && (
        <p role="alert" className="text-danger">
          {typo || error}
        </p>
      )}
      <ul>
        {rates.map((rate) => (
          <li key={`${rate.currency}-${rate.date}`} className="flex gap-2">
            <span className="grow tabular-nums">
              {t("rates.line", { date: formatDate(rate.date), currency: rate.currency, rate: formatNumber(rate.rate), base })}
            </span>
            <button onClick={() => remove(rate)}>{t("common.delete")}</button>
          </li>
        ))}
      </ul>
    </section>
  );
}

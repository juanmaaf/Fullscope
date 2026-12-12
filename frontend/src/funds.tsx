import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { today, unreachable } from "./api";
import { formatAmount, formatChange, formatDate, formatNumber } from "./format";
import { useBase } from "./layout";

// Funds API (backend/fullscope/funds/routes.py, ADR-0018). Amounts are decimal strings: a fund's
// in its own currency, `base` and the totals in the base currency.
type Figures = { value: string; cost: string; gain: string }; // gain: unrealised, value - cost
type Fund = Figures & {
  account_id: number;
  name: string;
  currency: string;
  value_date: string | null; // null: entries only, no value yet
  entries: number[]; // the entries behind the cost
  entries_since: number; // the entries added to the value after its date
  rate: string | null;
  rate_date: string | null;
  base: Figures | null; // null: no rate
};
type Totals = Figures & { currency: string; incomplete: string[] };
export type Funds = { funds: Fund[]; totals: Totals | null }; // null: no base currency yet

export function useFunds(on: string) {
  const [data, setData] = useState<Funds | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    fetch(`/api/funds?on=${on}`)
      .then((response) => (response.ok ? response.json() : Promise.reject(new Error())))
      .then((body: Funds) => {
        setData(body);
        setError("");
      })
      .catch(() => setError(unreachable()));
  }, [on]);
  return { data, error };
}

// What my funds and pension plans are worth, what they cost and what they have gained (#203).
export function FundsPage() {
  const { t } = useTranslation();
  const base = useBase();
  return (
    <div className="flex flex-col gap-10">
      <h1 className="text-xl font-semibold">{t("funds.title")}</h1>
      {/* Waits for the base currency: until then the layout asks for it. */}
      {base && <FundsToday />}
    </div>
  );
}

function FundsToday() {
  const { t } = useTranslation();
  const [on] = useState(today);
  const { data, error } = useFunds(on);
  if (error) {
    return (
      <p role="alert" className="text-danger">
        {error}
      </p>
    );
  }
  if (!data?.totals) return <p className="text-muted">{t("app.loading")}</p>;
  if (data.funds.length === 0) {
    return (
      <section className="flex flex-col items-start gap-3">
        <h2 className="text-lg font-semibold">{t("funds.empty")}</h2>
        <Link to="/accounts" className="rounded-md bg-accent px-4 py-2 font-semibold text-bg">
          {t("accounts.toAccounts")}
        </Link>
      </section>
    );
  }
  return (
    <>
      <Summary totals={data.totals} on={on} />
      <FundsTable funds={data.funds} totals={data.totals} />
    </>
  );
}

function Summary({ totals, on }: { totals: Totals; on: string }) {
  const { t } = useTranslation();
  const { currency, gain } = totals;
  const loss = gain.startsWith("-");
  return (
    <div className="flex flex-col gap-1">
      <p className="text-3xl font-semibold tabular-nums">{formatAmount(totals.value, currency)}</p>
      <p className="text-muted">
        {t(loss ? "funds.summaryLoss" : "funds.summary", {
          date: formatDate(on),
          cost: formatAmount(totals.cost, currency),
          gain: formatAmount(loss ? gain.slice(1) : gain, currency),
        })}
      </p>
      {totals.incomplete.length > 0 && (
        <p role="alert" className="text-warning">
          {t("netWorth.incomplete", { currencies: totals.incomplete.join(", "), date: formatDate(on) })}{" "}
          <Link to="/rates" className="text-accent hover:underline">
            {t("nav.rates")}
          </Link>
        </p>
      )}
    </div>
  );
}

// Below sm a row is a grid: the fund's name on its own line, its three figures under it.
const row = "max-sm:grid max-sm:grid-cols-3 max-sm:gap-x-3";
const nameCell = "text-left max-sm:col-span-3 sm:pr-6";
const figureCell = "text-right align-top sm:w-52 sm:pl-6";

function FundsTable({ funds, totals }: { funds: Fund[]; totals: Totals }) {
  const { t } = useTranslation();
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm max-sm:block">
        <thead className="text-muted max-sm:block">
          <tr className={`border-b border-border ${row}`}>
            <th scope="col" className={`py-2 font-medium max-sm:sr-only ${nameCell}`}>
              {t("funds.fund")}
            </th>
            <th scope="col" className={`py-2 font-medium ${figureCell}`}>
              {t("funds.value")}
            </th>
            <th scope="col" className={`py-2 font-medium ${figureCell}`}>
              {t("funds.cost")}
            </th>
            <th scope="col" className={`py-2 font-medium ${figureCell}`}>
              {t("funds.gain")}
            </th>
          </tr>
        </thead>
        <tbody className="max-sm:block">
          {funds.map((fund) => (
            <FundRow key={fund.account_id} fund={fund} base={totals.currency} />
          ))}
        </tbody>
        <tfoot className="font-semibold max-sm:block">
          <tr className={row}>
            <th scope="row" className={`pt-3 font-semibold ${nameCell}`}>
              {t("funds.total")}
            </th>
            <td className={`tabular-nums sm:pt-3 ${figureCell}`}>{formatAmount(totals.value, totals.currency)}</td>
            <td className={`tabular-nums sm:pt-3 ${figureCell}`}>{formatAmount(totals.cost, totals.currency)}</td>
            <td className={`tabular-nums sm:pt-3 ${figureCell}`}>{formatChange(totals.gain, totals.currency)}</td>
          </tr>
        </tfoot>
      </table>
    </div>
  );
}

// Each figure with what is behind it: the value's date, the cost's entries, the rate.
function FundRow({ fund, base }: { fund: Fund; base: string }) {
  const { t } = useTranslation();
  // A foreign amount sits under its translation (ADR-0021); with no rate it stands alone.
  const figure = (key: keyof Figures, format: typeof formatAmount) => (
    <>
      <span className="block whitespace-nowrap tabular-nums">{fund.base ? format(fund.base[key], base) : format(fund[key], fund.currency)}</span>
      {fund.base && fund.currency !== base && <span className="block whitespace-nowrap text-muted tabular-nums">{format(fund[key], fund.currency)}</span>}
    </>
  );
  return (
    <tr className={`border-b border-border py-3 ${row}`}>
      <th scope="row" className={`align-top font-normal [overflow-wrap:anywhere] sm:py-3 ${nameCell}`}>
        <Link to={`/accounts/${fund.account_id}`} className="text-accent hover:underline">
          {fund.name}
        </Link>
        {fund.rate && fund.rate_date && (
          <span className="block text-muted">{t("netWorth.rate", { rate: formatNumber(fund.rate), date: formatDate(fund.rate_date) })}</span>
        )}
        {!fund.base && <span className="block text-warning">{t("funds.noRate")}</span>}
      </th>
      <td className={`sm:py-3 ${figureCell}`}>
        {figure("value", formatAmount)}
        <span className="block text-muted">{fund.value_date ? t("funds.valueOn", { date: formatDate(fund.value_date) }) : t("funds.noValue")}</span>
        {fund.value_date && fund.entries_since > 0 && <span className="block text-muted">{t("funds.since", { count: fund.entries_since })}</span>}
      </td>
      <td className={`sm:py-3 ${figureCell}`}>
        {figure("cost", formatAmount)}
        {fund.entries.length > 0 ? (
          <Link to={`/journal?account=${fund.account_id}`} className="text-accent hover:underline">
            {t("funds.entries", { count: fund.entries.length })}
          </Link>
        ) : (
          <span className="block text-muted">{t("funds.noEntries")}</span>
        )}
      </td>
      <td className={`sm:py-3 ${figureCell}`}>{figure("gain", formatChange)}</td>
    </tr>
  );
}

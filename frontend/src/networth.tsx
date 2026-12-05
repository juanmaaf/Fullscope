import { useTranslation } from "react-i18next";
import { formatAmount, formatDate, formatNumber } from "./format";

// Net worth API (backend/fullscope/networth/routes.py). Amounts are decimal strings.
type Line = {
  account_id: number;
  name: string;
  kind: "asset" | "liability";
  currency: string;
  balance_date: string;
  balance: string;
  rate: string | null;
  rate_date: string | null;
  value: string | null;
};
export type Summary = {
  date: string;
  currency: string;
  net_worth: string;
  assets: string;
  liabilities: string;
  incomplete: string[];
  lines: Line[];
};
export type Point = { date: string; net_worth: string; incomplete: boolean };

// A liability's value is an amount owed: shown with the opposite sign, as text.
export function owed(value: string): string {
  if (/^0(\.0+)?$/.test(value)) return value;
  return value.startsWith("-") ? value.slice(1) : `-${value}`;
}

// The page's one big figure: net worth on the summary's date, with the totals behind it.
export function NetWorthHero({ summary }: { summary: Summary }) {
  const { t } = useTranslation();
  const { currency } = summary;
  return (
    <div className="flex flex-col gap-2">
      <h1 className="text-sm font-medium text-muted">{t("netWorth.heading", { date: formatDate(summary.date) })}</h1>
      {summary.incomplete.length > 0 && (
        <p role="alert" className="text-warning">
          {t("netWorth.incomplete", { currencies: summary.incomplete.join(", "), date: formatDate(summary.date) })}
        </p>
      )}
      <p className="text-4xl font-semibold tracking-tight md:text-5xl">{formatAmount(summary.net_worth, currency)}</p>
      <p className="text-sm text-muted">
        {t("netWorth.totals", {
          assets: formatAmount(summary.assets, currency),
          liabilities: formatAmount(summary.liabilities, currency),
        })}
      </p>
    </div>
  );
}

// How each figure was computed: one row per account, from the records behind it.
export function Breakdown({ summary }: { summary: Summary }) {
  const { t } = useTranslation();
  const { currency } = summary;
  return (
    <section className="flex flex-col gap-3">
      <h2 className="text-lg font-semibold">{t("breakdown.title")}</h2>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-muted">
            <tr className="border-b border-border">
              <th className="py-2 pr-6 font-medium">{t("breakdown.account")}</th>
              <th className="py-2 pr-6 font-medium">{t("breakdown.balance")}</th>
              <th className="py-2 pr-6 font-medium">{t("breakdown.rate")}</th>
              <th className="py-2 text-right font-medium">{t("breakdown.value", { currency })}</th>
            </tr>
          </thead>
          <tbody>
            {summary.lines.map((line) => (
              <tr key={line.account_id} className="border-b border-border last:border-0">
                <td className="py-2 pr-6">{line.name}</td>
                <td className="py-2 pr-6 whitespace-nowrap">
                  {t("netWorth.line", { balance: formatAmount(line.balance, line.currency), date: formatDate(line.balance_date) })}
                </td>
                <td className="py-2 pr-6 whitespace-nowrap text-muted">
                  {line.rate && line.rate_date && t("netWorth.rate", { rate: formatNumber(line.rate), date: formatDate(line.rate_date) })}
                </td>
                <td className={`py-2 text-right whitespace-nowrap ${line.kind === "liability" ? "text-liability" : ""}`}>
                  {line.value === null
                    ? t("netWorth.noRate")
                    : formatAmount(line.kind === "liability" ? owed(line.value) : line.value, currency)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

const WIDTH = 600;
const HEIGHT = 160;

// Net worth only changes on the dates in `points`, so it is drawn as steps.
// Numbers here only place pixels; every figure shown as text comes from the API.
export function StepChart({ points }: { points: Point[] }) {
  const { t } = useTranslation();
  if (points.length === 0) return null;
  const times = points.map((p) => Date.parse(p.date));
  const values = points.map((p) => Number(p.net_worth));
  const [t0, t1] = [Math.min(...times), Math.max(...times)];
  const [v0, v1] = [Math.min(0, ...values), Math.max(0, ...values)];
  const x = (t: number) => (t1 === t0 ? WIDTH : ((t - t0) / (t1 - t0)) * WIDTH);
  const y = (v: number) => (v1 === v0 ? HEIGHT / 2 : HEIGHT - ((v - v0) / (v1 - v0)) * HEIGHT);
  // Ends with H WIDTH so a single point still draws a flat line.
  const steps = points.map((_, i) => (i === 0 ? `M 0 ${y(values[0])}` : `H ${x(times[i])} V ${y(values[i])}`));
  const path = [...steps, `H ${WIDTH}`].join(" ");
  return (
    <figure>
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="img" aria-label={t("netWorth.chartLabel")} className="w-full text-accent">
        <line x1={0} x2={WIDTH} y1={y(0)} y2={y(0)} stroke="currentColor" strokeOpacity={0.2} />
        <path d={path} fill="none" stroke="currentColor" strokeWidth={2} />
      </svg>
      <figcaption className="flex justify-between text-sm text-muted">
        <span>{formatDate(points[0].date)}</span>
        <span>{formatDate(points[points.length - 1].date)}</span>
      </figcaption>
    </figure>
  );
}

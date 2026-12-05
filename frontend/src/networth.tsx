import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { today, unreachable } from "./api";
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
type Summary = {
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

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(path);
  if (!response.ok) throw new Error(path);
  return response.json() as Promise<T>;
}

export function NetWorth() {
  const { t } = useTranslation();
  const [summary, setSummary] = useState<Summary | null>(null);
  const [points, setPoints] = useState<Point[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    const day = today();
    Promise.all([
      getJson<Summary>(`/api/net-worth?on=${day}`),
      getJson<Point[]>(`/api/net-worth/history?until=${day}`),
    ])
      .then(([s, p]) => {
        setSummary(s);
        setPoints(p);
      })
      .catch(() => setError(unreachable()));
  }, []);

  if (error) return <p className="mt-6">{error}</p>;
  if (!summary) return null;
  const { currency } = summary;
  return (
    <section className="mt-6 flex flex-col gap-2">
      <h2 className="text-xl font-semibold tabular-nums">
        {t("netWorth.title", { value: formatAmount(summary.net_worth, currency) })}
      </h2>
      <p>
        {t("netWorth.totals", {
          assets: formatAmount(summary.assets, currency),
          liabilities: formatAmount(summary.liabilities, currency),
          date: formatDate(summary.date),
        })}
      </p>
      {summary.incomplete.length > 0 && (
        <p role="alert" className="text-warning">
          {t("netWorth.incomplete", { currencies: summary.incomplete.join(", "), date: formatDate(summary.date) })}
        </p>
      )}
      <StepChart points={points} />
      <table className="text-sm tabular-nums">
        <tbody>
          {summary.lines.map((line) => (
            <tr key={line.account_id}>
              <td>{line.name}</td>
              <td>
                {t("netWorth.line", {
                  balance: formatAmount(line.balance, line.currency),
                  date: formatDate(line.balance_date),
                })}
              </td>
              <td>{line.rate && line.rate_date && t("netWorth.rate", { rate: formatNumber(line.rate), date: formatDate(line.rate_date) })}</td>
              <td className="text-right">
                {line.value === null
                  ? t("netWorth.noRate")
                  : formatAmount(line.kind === "liability" ? owed(line.value) : line.value, currency)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

// Each value holds until the next point, so an incomplete stretch runs from its first
// incomplete point until the next complete one (or on, if it never ends: no `until`).
export type Run = { from: string; until?: string };

export function incompleteRuns(points: Point[]): Run[] {
  const runs: Run[] = [];
  let start: string | null = null;
  for (const point of points) {
    if (point.incomplete && start === null) start = point.date;
    if (!point.incomplete && start !== null) {
      runs.push({ from: start, until: point.date });
      start = null;
    }
  }
  if (start !== null) runs.push({ from: start });
  return runs;
}

const WIDTH = 600;
const HEIGHT = 160;

// Net worth only changes on the dates in `points`, so it is drawn as steps.
// Numbers here only place pixels; every figure shown as text comes from the API.
export function StepChart({ points }: { points: Point[] }) {
  const { t } = useTranslation();
  if (points.length === 0) return <p>{t("common.noBalances")}</p>;
  const times = points.map((p) => Date.parse(p.date));
  const values = points.map((p) => Number(p.net_worth));
  const [t0, t1] = [Math.min(...times), Math.max(...times)];
  const [v0, v1] = [Math.min(0, ...values), Math.max(0, ...values)];
  const x = (t: number) => (t1 === t0 ? WIDTH : ((t - t0) / (t1 - t0)) * WIDTH);
  const y = (v: number) => (v1 === v0 ? HEIGHT / 2 : HEIGHT - ((v - v0) / (v1 - v0)) * HEIGHT);
  // Ends with H WIDTH so a single point still draws a flat line.
  const steps = points.map((_, i) => (i === 0 ? `M 0 ${y(values[0])}` : `H ${x(times[i])} V ${y(values[i])}`));
  const path = [...steps, `H ${WIDTH}`].join(" ");
  const incomplete = incompleteRuns(points).map((run) =>
    run.until
      ? t("netWorth.runUntil", { from: formatDate(run.from), until: formatDate(run.until) })
      : t("netWorth.runOn", { from: formatDate(run.from) }),
  );
  return (
    <figure>
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="img" aria-label={t("netWorth.chartLabel")} className="w-full text-accent">
        <line x1={0} x2={WIDTH} y1={y(0)} y2={y(0)} stroke="currentColor" strokeOpacity={0.2} />
        <path d={path} fill="none" stroke="currentColor" strokeWidth={2} />
      </svg>
      <figcaption className="text-sm">
        <div className="flex justify-between">
          <span>{formatDate(points[0].date)}</span>
          <span>{formatDate(points[points.length - 1].date)}</span>
        </div>
        {incomplete.length > 0 && (
          <p className="text-warning">
            {t("netWorth.incompleteRuns", { runs: incomplete.join("; ") })}
          </p>
        )}
      </figcaption>
    </figure>
  );
}

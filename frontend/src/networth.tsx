import { useTranslation } from "react-i18next";
import { Dot, type DotItemDotProps, Line as ChartLine, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { formatAmount, formatChange, formatDate, formatNumber } from "./format";
import i18n from "./i18n";

// Net worth API (backend/fullscope/networth/routes.py). Amounts are decimal strings.
type Line = {
  account_id: number | null; // null: money in transit in `currency` (#138)
  name: string | null; // null for money in transit: named here
  kind: "asset" | "liability";
  currency: string;
  balance_date: string | null; // null: no balance yet, entries only
  balance: string | null;
  postings: string; // the entries after the balance, in the account's currency
  postings_count: number;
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
export type Point = { date: string; net_worth: string; incomplete: boolean; started: string[] }; // started: accounts whose first record is this date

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
              <tr key={line.account_id ?? `transit-${line.currency}`} className="border-b border-border last:border-0">
                <td className="py-2 pr-6">{line.name ?? t("systemNames.572_TR")}</td>
                <td className="py-2 pr-6 whitespace-nowrap">
                  {line.account_id === null ? (
                    t("netWorth.inTransit", { count: line.postings_count, amount: formatChange(line.postings, line.currency) })
                  ) : line.balance === null || line.balance_date === null ? (
                    t("netWorth.noBalance", { count: line.postings_count, amount: formatChange(line.postings, line.currency) })
                  ) : (
                    <>
                      {t("netWorth.line", { balance: formatAmount(line.balance, line.currency), date: formatDate(line.balance_date) })}
                      {line.postings_count > 0 && (
                        <span className="block text-muted">
                          {t("netWorth.entriesSince", { count: line.postings_count, amount: formatChange(line.postings, line.currency) })}
                        </span>
                      )}
                    </>
                  )}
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

const DAY = 24 * 60 * 60 * 1000;

// A calendar date as a UTC timestamp: the X axis is time, and UTC keeps every day in place.
const time = (isoDate: string) => Date.parse(`${isoDate}T00:00:00Z`);

// From the first point to the last plus 5% of the span (at least 3 days), so the last step
// isn't drawn on the chart's edge. A single point gets 3 days on each side, off the Y axis.
export function chartDomain(points: Point[]): [number, number] {
  const first = time(points[0].date);
  const last = time(points[points.length - 1].date);
  if (points.length === 1) return [first - 3 * DAY, last + 3 * DAY];
  return [first, last + Math.max((last - first) * 0.05, 3 * DAY)];
}

// X ticks: day and month for spans under three months, else month and year.
export function dateTick(value: number, span: number, lang = i18n.language): string {
  const parts: Intl.DateTimeFormatOptions = span < 90 * DAY ? { day: "numeric", month: "short" } : { month: "short", year: "numeric" };
  return new Intl.DateTimeFormat(lang, { ...parts, timeZone: "UTC" }).format(value);
}

// Y ticks label the scale with round numbers Recharts picks; they are not recorded figures (ADR-0013).
export function amountTick(value: number, currency: string, lang = i18n.language): string {
  return new Intl.NumberFormat(lang, { style: "currency", currency, notation: "compact", maximumFractionDigits: 2 }).format(value);
}

// The text alternative. Highest and lowest compare numbers; the figures shown are the API's strings.
export function chartSummary(points: Point[], currency: string): string {
  const amount = (p: Point) => formatAmount(p.net_worth, currency);
  const first = points[0];
  const last = points[points.length - 1];
  if (points.length === 1) return i18n.t("netWorth.chartOne", { date: formatDate(first.date), value: amount(first) });
  const byValue = [...points].sort((a, b) => Number(a.net_worth) - Number(b.net_worth));
  const [low, high] = [byValue[0], byValue[byValue.length - 1]];
  return i18n.t("netWorth.chartSummary", {
    from: formatDate(first.date),
    to: formatDate(last.date),
    start: amount(first),
    end: amount(last),
    high: amount(high),
    highDate: formatDate(high.date),
    low: amount(low),
    lowDate: formatDate(low.date),
  });
}

type Row = { time: number; value: number; point: Point };

// Shown on hover and on keyboard focus: the point's date and the API's figure.
export function ChartTooltip({ active, payload, currency }: { active?: boolean; payload?: { payload: Row }[]; currency: string }) {
  const { t } = useTranslation();
  const point = payload?.[0]?.payload.point;
  if (!active || !point) return null;
  return (
    <div className="rounded border border-border bg-surface px-3 py-2 text-sm">
      <p className="text-muted">{formatDate(point.date)}</p>
      <p className="font-semibold">{formatAmount(point.net_worth, currency)}</p>
      {point.incomplete && <p className="text-warning">{t("netWorth.incompletePoint")}</p>}
      {point.started.map((name) => (
        <p key={name} className="text-muted">
          {t("netWorth.newAccount", { name })}
        </p>
      ))}
    </div>
  );
}

// A dot where an account starts (#205), or on a lone point; nowhere else.
function accountDot({ key, cx, cy, payload }: DotItemDotProps, alone: boolean) {
  const marked = alone || (payload as Row).point.started.length > 0;
  return marked ? <Dot key={key} cx={cx} cy={cy} r={4} fill="var(--color-accent)" /> : <g key={key} />;
}

// Net worth only changes on the dates in `points`, so it is drawn as steps (Recharts, ADR-0013).
// Numbers here only place pixels; every figure shown as text comes from the API.
export function NetWorthChart({ points, currency }: { points: Point[]; currency: string }) {
  const { t } = useTranslation();
  if (points.length === 0) return null;
  const rows: Row[] = points.map((point) => ({ time: time(point.date), value: Number(point.net_worth), point }));
  const domain = chartDomain(points);
  const span = domain[1] - domain[0];
  const negative = rows.some((row) => row.value < 0);
  const muted = { fill: "var(--color-muted)", fontSize: 12 };
  return (
    // The chart takes keyboard focus (Recharts' accessibility layer): the theme's focus ring.
    <figure className="min-w-0 [&_svg:focus-visible]:outline-2 [&_svg:focus-visible]:outline-offset-2 [&_svg:focus-visible]:outline-accent">
      <ResponsiveContainer width="100%" height={240} initialDimension={{ width: 600, height: 240 }}>
        <LineChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 0 }} aria-label={t("netWorth.chartLabel")}>
          <XAxis
            dataKey="time"
            type="number"
            scale="time"
            domain={domain}
            tickFormatter={(value: number) => dateTick(value, span)}
            tick={muted}
            stroke="var(--color-border)"
            minTickGap={24}
          />
          <YAxis tickFormatter={(value: number) => amountTick(value, currency)} tick={muted} stroke="var(--color-border)" width={64} />
          {negative && <ReferenceLine y={0} stroke="var(--color-border)" />}
          <Tooltip content={<ChartTooltip currency={currency} />} cursor={{ stroke: "var(--color-border)" }} />
          <ChartLine type="stepAfter" dataKey="value" stroke="var(--color-accent)" strokeWidth={2} dot={(props: DotItemDotProps) => accountDot(props, rows.length === 1)} isAnimationActive={false} />
        </LineChart>
      </ResponsiveContainer>
      <figcaption className="sr-only">{chartSummary(points, currency)}</figcaption>
    </figure>
  );
}

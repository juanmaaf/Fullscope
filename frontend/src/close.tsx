import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { send, today, unreachable } from "./api";
import { gapDates, type Flag } from "./flags";
import { addAmounts, formatChange, formatDate } from "./format";
import i18n from "./i18n";

// Close API (backend/fullscope/closing/routes.py, #139): one date, a month's last day;
// everything on or before it is closed, and changing it asks first (ADR-0017).

// The last day of the month `offset` months after the one `isoDate` falls in, as YYYY-MM-DD.
export function monthEnd(isoDate: string, offset: number): string {
  const [year, month] = isoDate.split("-").map(Number);
  return new Date(Date.UTC(year, month + offset, 0)).toISOString().slice(0, 10);
}

// "March 2026" for any date in it.
export function monthName(isoDate: string, lang = i18n.language): string {
  const [year, month] = isoDate.split("-").map(Number);
  return new Intl.DateTimeFormat(lang, { month: "long", year: "numeric", timeZone: "UTC" }).format(Date.UTC(year, month - 1, 1));
}

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(path);
  if (!response.ok) throw new Error(path);
  return response.json() as Promise<T>;
}

// The overview's one line under net worth: what's closed, how many gaps wait, and the way to this page.
export function CloseLine({ gaps }: { gaps: number }) {
  const { t } = useTranslation();
  const [closed, setClosed] = useState<string | null | undefined>(undefined); // undefined: loading or unreachable

  useEffect(() => {
    getJson<{ closed_through: string | null }>("/api/close")
      .then((body) => setClosed(body.closed_through))
      .catch(() => setClosed(undefined));
  }, []);

  if (closed === undefined) return null;
  return (
    <p className="text-sm text-muted">
      {closed ? t("close.closedOn", { date: formatDate(closed) }) : t("close.nothingClosed")} {gaps > 0 && `${t("close.gaps", { count: gaps })} `}
      <Link to="/close" className="text-accent hover:underline">
        {t("close.title")}
      </Link>
    </p>
  );
}

type Data = { closed: string | null; flags: Flag[]; accounts: { id: number; name: string }[] };

// Month close (#159): the next month to close and what blocks it, gaps grouped by account, reopening.
// A month can close once it has ended and no gap starts on or before its last day (ADR-0017).
export function ClosePage() {
  const { t } = useTranslation();
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    Promise.all([getJson<{ closed_through: string | null }>("/api/close"), getJson<Flag[]>("/api/flags"), getJson<Data["accounts"]>("/api/accounts")])
      .then(([close, flags, accounts]) => setData({ closed: close.closed_through, flags, accounts }))
      .catch(() => setError(unreachable()));
  }, []);

  useEffect(load, [load]);

  async function move(through: string | null) {
    const response = await send("PUT", "/api/close", { through }).catch(() => null);
    if (response === null) return setError(unreachable());
    // 409: a gap appeared since the page loaded; loading again shows it and disables the button.
    if (!response.ok && response.status !== 409) return setError(t("common.genericError"));
    setError("");
    load();
  }

  const title = <h1 className="text-lg font-semibold">{t("close.title")}</h1>;
  if (!data) {
    return (
      <>
        {title}
        {error && (
          <p role="alert" className="text-danger">
            {error}
          </p>
        )}
      </>
    );
  }
  const { closed, flags, accounts } = data;
  const day = today();
  // Nothing closed yet: last month comes next.
  const next = closed ? monthEnd(closed, 1) : monthEnd(day, -1);
  const ended = next < day;
  const blocking = flags.filter((flag) => flag.from <= next).length;
  const groups = accounts.map((account) => ({ account, flags: flags.filter((f) => f.account_id === account.id) })).filter((g) => g.flags.length > 0);
  const button = "rounded-md px-4 py-2 font-semibold";

  return (
    <div className="flex flex-col gap-10">
      <section className="flex flex-col gap-3">
        {title}
        <p className="text-4xl font-semibold tracking-tight">{monthName(next)}</p>
        <p className="text-muted">{closed ? t("close.closedThrough", { date: formatDate(closed) }) : t("close.nothingClosed")}</p>
        <div className="mt-2 flex flex-wrap items-center gap-x-6 gap-y-3">
          {!ended ? (
            <p>{t("close.notOver", { month: monthName(next) })}</p>
          ) : blocking > 0 ? (
            <>
              <button type="button" disabled aria-describedby="close-why" className={`${button} cursor-not-allowed bg-track text-muted`}>
                {t("close.close", { month: monthName(next) })}
              </button>
              <span id="close-why">{t("close.blockedBy", { count: blocking, date: formatDate(next) })}</span>
            </>
          ) : (
            <button type="button" onClick={() => move(next)} className={`${button} bg-accent text-bg`}>
              {t("close.close", { month: monthName(next) })}
            </button>
          )}
        </div>
        {closed && (
          <div className="flex flex-wrap gap-x-6 gap-y-2 text-sm">
            <button type="button" onClick={() => move(monthEnd(closed, -1))} className="text-muted hover:text-text">
              {t("close.reopen", { month: monthName(closed) })}
            </button>
            <button type="button" onClick={() => move(null)} className="text-muted hover:text-text">
              {t("close.reopenAll")}
            </button>
          </div>
        )}
        {error && (
          <p role="alert" className="text-danger">
            {error}
          </p>
        )}
      </section>
      {groups.length === 0 ? (
        <p className="text-muted">{t("close.noGaps")}</p>
      ) : (
        <section className="flex flex-col gap-2">
          <h2 className="text-lg font-semibold">{t("flags.title")}</h2>
          <p className="mb-2 text-sm text-muted">{t("flags.why")}</p>
          <div className="overflow-x-auto">
            <table className="w-full border-collapse">
              <thead>
                <tr className="border-b border-border text-left text-sm text-muted">
                  <th className="py-2 pr-4 font-medium">{t("close.account")}</th>
                  <th className="py-2 pr-4 text-right font-medium">{t("close.count")}</th>
                  <th className="py-2 pr-4 font-medium">{t("close.dates")}</th>
                  <th className="py-2 text-right font-medium">{t("close.total")}</th>
                </tr>
              </thead>
              <tbody>
                {groups.map(({ account, flags: own }) => {
                  // Every flag of an account is in its currency.
                  const first = own.reduce((min, f) => (f.from < min ? f.from : min), own[0].from);
                  const last = own.reduce((max, f) => (f.to > max ? f.to : max), own[0].to);
                  return (
                    <tr key={account.id} className="border-b border-border last:border-0">
                      <td className="py-3 pr-4 [overflow-wrap:anywhere]">
                        <Link to={`/accounts/${account.id}`} className="text-accent hover:underline">
                          {account.name}
                        </Link>
                      </td>
                      <td className="py-3 pr-4 text-right tabular-nums">{own.length}</td>
                      <td className="py-3 pr-4">{gapDates(first, last)}</td>
                      <td className="py-3 text-right whitespace-nowrap tabular-nums">{formatChange(addAmounts(own.map((f) => f.amount)), own[0].currency)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {ended && blocking < flags.length && <p className="text-sm text-muted">{t("close.later", { count: flags.length - blocking, month: monthName(next) })}</p>}
        </section>
      )}
    </div>
  );
}

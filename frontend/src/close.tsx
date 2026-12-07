import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { send, today, unreachable } from "./api";
import type { Flag } from "./flags";
import { formatDate } from "./format";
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

type Props = { accounts: { id: number; name: string }[] };

// The overview's monthly close: what's closed, closing the next finished month, reopening the last one.
export function CloseMonth({ accounts }: Props) {
  const { t } = useTranslation();
  const [closed, setClosed] = useState<string | null | undefined>(undefined); // undefined: loading
  const [blocking, setBlocking] = useState<Flag[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    fetch("/api/close")
      .then((response) => (response.ok ? response.json() : Promise.reject(new Error())))
      .then((body: { closed_through: string | null }) => setClosed(body.closed_through))
      .catch(() => setError(unreachable()));
  }, []);

  if (closed === undefined) return error ? <p className="text-danger">{error}</p> : null;
  const day = today();
  // Nothing closed yet: offer last month. Only a month that has ended can be closed.
  const next = closed ? monthEnd(closed, 1) : monthEnd(day, -1);
  const canClose = next < day;

  async function move(through: string | null) {
    const response = await send("PUT", "/api/close", { through }).catch(() => null);
    if (response === null) return setError(unreachable());
    if (response.status === 409) {
      const body = (await response.json()) as { detail: { flags: Flag[] } };
      setBlocking(body.detail.flags);
      return setError("");
    }
    if (!response.ok) return setError(t("common.genericError"));
    setClosed(through);
    setBlocking([]);
    setError("");
  }

  const name = (id: number) => accounts.find((a) => a.id === id)?.name ?? "";
  return (
    <section className="flex flex-col gap-2">
      <h2 className="text-lg font-semibold">{t("close.title")}</h2>
      <p className="text-muted">{closed ? t("close.closedThrough", { date: formatDate(closed) }) : t("close.nothingClosed")}</p>
      <div className="flex flex-wrap items-center gap-4">
        {canClose && (
          <button type="button" onClick={() => move(next)} className="rounded bg-accent px-3 py-1 font-semibold text-bg">
            {t("close.close", { month: monthName(next) })}
          </button>
        )}
        {closed && (
          <>
            <button type="button" onClick={() => move(monthEnd(closed, -1))} className="text-sm text-muted hover:text-text">
              {t("close.reopen", { month: monthName(closed) })}
            </button>
            <button type="button" onClick={() => move(null)} className="text-sm text-muted hover:text-text">
              {t("close.reopenAll")}
            </button>
          </>
        )}
      </div>
      {blocking.length > 0 && (
        <div role="alert" className="flex flex-col gap-1">
          <p>{t("close.blocked", { month: monthName(next) })}</p>
          <ul className="text-sm">
            {blocking.map((flag) => (
              <li key={`${flag.account_id}-${flag.to}`}>
                <Link to={`/accounts/${flag.account_id}`} className="text-accent hover:underline">
                  {name(flag.account_id)}
                </Link>
                {": "}
                {t("flags.dates", { from: formatDate(flag.from), to: formatDate(flag.to) })}
              </li>
            ))}
          </ul>
        </div>
      )}
      {error && (
        <p role="alert" className="text-danger">
          {error}
        </p>
      )}
    </section>
  );
}

import { useCallback, useEffect, useState } from "react";
import { formatDate } from "./format";
import i18n from "./i18n";

// Calls to the Fullscope API under /api.

export const unreachable = () => i18n.t("common.unreachable");

// Today as YYYY-MM-DD in the user's time zone (en-CA formats dates that way).
export const today = () => new Date().toLocaleDateString("en-CA");

function request(method: string, path: string, body?: unknown): Promise<Response> {
  if (body === undefined) return fetch(path, { method });
  return fetch(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

type ClosedMonth = { code: "closed_month"; closed_through: string };

async function closedMonth(response: Response): Promise<ClosedMonth | null> {
  if (response.status !== 409) return null;
  const body: unknown = await response.clone().json().catch(() => null);
  const detail = (body as { detail?: { code?: unknown } } | null)?.detail;
  return detail?.code === "closed_month" ? (detail as ClosedMonth) : null;
}

// Every change goes through here. A change to a closed month (#139) asks first: OK sends it
// again with the confirmation, Cancel keeps the refusal, so nothing changes.
export async function send(method: string, path: string, body?: unknown): Promise<Response> {
  const response = await request(method, path, body);
  const closed = await closedMonth(response);
  if (!closed || !window.confirm(i18n.t("close.confirm", { date: formatDate(closed.closed_through) }))) return response;
  return request(method, `${path}${path.includes("?") ? "&" : "?"}confirm_closed=true`, body);
}

export function post(path: string, body: unknown = {}): Promise<Response> {
  return send("POST", path, body);
}

// The server's messages are in English; these are the ones the fund forms can meet (ADR-0018),
// said in the UI's language. Any other shows as it comes.
const translated = [
  [/^Record the fund's value first/, "serverErrors.needsValue"],
  [/^The fund's cost is already/, "serverErrors.sameCost"],
  [/^A cost can't be below 0/, "serverErrors.negativeCost"],
  [/^Enter an amount above 0/, "serverErrors.aboveZero"],
  [/^This currency has (\d+) decimals/, "serverErrors.decimals"],
  [/^Choose a fund or a pension plan/, "serverErrors.notFund"],
  [/^A switch goes to another fund/, "serverErrors.switchKind"],
  [/^Between funds, use a switch/, "serverErrors.useSwitch"],
  [/^This fund has unrealised gain entries/, "serverErrors.staysFund"],
  [/^An ISIN has/, "serverErrors.isin"],
  [/^Units are a number/, "serverErrors.units"],
] as const;

function translate(detail: string): string {
  for (const [pattern, key] of translated) {
    const match = pattern.exec(detail);
    if (match) return i18n.t(key, { decimals: match[1] });
  }
  return detail;
}

async function errorMessage(response: Response): Promise<string> {
  const body: unknown = await response.json().catch(() => null);
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return translate(detail);
  if ((detail as { code?: unknown } | null)?.code === "closed_month") return i18n.t("close.notChanged");
  return i18n.t("common.genericError");
}

// Waits for a change; returns the message to show, or "" when it worked.
export async function attempt(request: Promise<Response>): Promise<string> {
  const response = await request.catch(() => null);
  if (response === null) return unreachable();
  return response.ok ? "" : errorMessage(response);
}

// A list from GET `path`, and `change` to send an edit: on success it reloads the list;
// otherwise `error` says why. `loaded` turns true once the first list has arrived.
export function useList<T>(path: string) {
  const [items, setItems] = useState<T[]>([]);
  const [error, setError] = useState("");
  const [loaded, setLoaded] = useState(false);

  const load = useCallback(() => {
    fetch(path)
      .then((response) => (response.ok ? response.json() : Promise.reject(new Error())))
      .then((list: T[]) => {
        setItems(list);
        setLoaded(true);
      })
      .catch(() => setError(unreachable()));
  }, [path]);

  useEffect(load, [load]);

  async function change(request: Promise<Response>): Promise<boolean> {
    const message = await attempt(request);
    setError(message);
    if (!message) {
      load();
    }
    return !message;
  }

  return { items, error, loaded, change, reload: load };
}

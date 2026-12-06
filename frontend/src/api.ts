import { useCallback, useEffect, useState } from "react";
import i18n from "./i18n";

// Calls to the Fullscope API under /api.

export const unreachable = () => i18n.t("common.unreachable");

// Today as YYYY-MM-DD in the user's time zone (en-CA formats dates that way).
export const today = () => new Date().toLocaleDateString("en-CA");

export function send(method: string, path: string, body?: unknown): Promise<Response> {
  if (body === undefined) return fetch(path, { method });
  return fetch(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function post(path: string, body: unknown = {}): Promise<Response> {
  return send("POST", path, body);
}

async function errorMessage(response: Response): Promise<string> {
  const body: unknown = await response.json().catch(() => null);
  const detail = (body as { detail?: unknown } | null)?.detail;
  // The server's messages are in English for now.
  return typeof detail === "string" ? detail : i18n.t("common.genericError");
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

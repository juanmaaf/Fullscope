// Calls to the Fullscope API under /api.

export const unreachable = "Can't reach the Fullscope server.";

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
  return typeof detail === "string" ? detail : "Something went wrong. Check the form.";
}

// Waits for a change; returns the message to show, or "" when it worked.
export async function attempt(request: Promise<Response>): Promise<string> {
  const response = await request.catch(() => null);
  if (response === null) return unreachable;
  return response.ok ? "" : errorMessage(response);
}

import { useState, type FormEvent } from "react";

// Sign-in API (backend/fullscope/auth/routes.py).
export const unreachable = "Can't reach the Fullscope server.";

export type AuthStatus = { setup_needed: boolean; signed_in: boolean };

export function post(path: string, body: unknown = {}): Promise<Response> {
  return fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

async function errorMessage(response: Response): Promise<string> {
  const body: unknown = await response.json().catch(() => null);
  const detail = (body as { detail?: unknown } | null)?.detail;
  return typeof detail === "string" ? detail : "Something went wrong. Check the form.";
}

type Field = { name: string; label: string; type: string; autoComplete: string };

const username: Field = { name: "username", label: "Username", type: "text", autoComplete: "username" };

export const setupFields: Field[] = [
  { name: "setup_code", label: "Setup code (in the container log)", type: "text", autoComplete: "off" },
  username,
  { name: "password", label: "Password (12 characters or more)", type: "password", autoComplete: "new-password" },
];

export const signInFields: Field[] = [
  username,
  { name: "password", label: "Password", type: "password", autoComplete: "current-password" },
];

type Props = { title: string; path: string; fields: Field[]; onDone: () => void };

export function AuthForm({ title, path, fields, onDone }: Props) {
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const body = Object.fromEntries(new FormData(event.currentTarget));
    const response = await post(path, body).catch(() => null);
    if (response === null) setError(unreachable);
    else if (response.ok) onDone();
    else setError(await errorMessage(response));
  }

  return (
    <form onSubmit={submit} className="mt-6 flex flex-col gap-4">
      <h2 className="text-xl font-semibold">{title}</h2>
      {fields.map(({ label, ...input }) => (
        <label key={input.name} className="flex flex-col gap-1">
          {label}
          <input {...input} required className="rounded border px-2 py-1" />
        </label>
      ))}
      {error && (
        <p role="alert" className="text-red-700">
          {error}
        </p>
      )}
      <button type="submit" className="rounded bg-black px-3 py-1 text-white">
        {title}
      </button>
    </form>
  );
}

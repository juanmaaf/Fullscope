import { useState, type FormEvent } from "react";
import { attempt, post } from "./api";

// Sign-in API (backend/fullscope/auth/routes.py).
export type AuthStatus = { setup_needed: boolean; signed_in: boolean };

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
    const message = await attempt(post(path, Object.fromEntries(new FormData(event.currentTarget))));
    if (message) setError(message);
    else onDone();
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

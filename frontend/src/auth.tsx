import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { attempt, post } from "./api";

// Sign-in API (backend/fullscope/auth/routes.py).
export type AuthStatus = { setup_needed: boolean; signed_in: boolean };

// `label` is a translation key.
type Field = { name: string; label: "auth.setupCode" | "auth.username" | "auth.newPasswordLabel" | "auth.passwordLabel"; type: string; autoComplete: string };

const username: Field = { name: "username", label: "auth.username", type: "text", autoComplete: "username" };

export const setupFields: Field[] = [
  { name: "setup_code", label: "auth.setupCode", type: "text", autoComplete: "off" },
  username,
  { name: "password", label: "auth.newPasswordLabel", type: "password", autoComplete: "new-password" },
];

export const signInFields: Field[] = [
  username,
  { name: "password", label: "auth.passwordLabel", type: "password", autoComplete: "current-password" },
];

type Props = { title: string; path: string; fields: Field[]; onDone: () => void };

export function AuthForm({ title, path, fields, onDone }: Props) {
  const { t } = useTranslation();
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
          {t(label)}
          <input {...input} required className="rounded border border-border bg-surface px-2 py-1" />
        </label>
      ))}
      {error && (
        <p role="alert" className="text-danger">
          {error}
        </p>
      )}
      <button type="submit" className="rounded bg-accent px-3 py-1 text-bg">
        {title}
      </button>
    </form>
  );
}

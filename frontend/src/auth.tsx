import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { attempt, post } from "./api";

// Sign-in API (backend/fullscope/auth/routes.py).
export type AuthStatus = { setup_needed: boolean; signed_in: boolean };

// `label` is a translation key; `hint` adds a line under the input.
type Field = {
  name: string;
  label: "auth.setupCode" | "auth.username" | "auth.newPasswordLabel" | "auth.passwordLabel";
  type: string;
  autoComplete: string;
  hint?: boolean;
};

const username: Field = { name: "username", label: "auth.username", type: "text", autoComplete: "username" };

export const setupFields: Field[] = [
  { name: "setup_code", label: "auth.setupCode", type: "text", autoComplete: "off", hint: true },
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
    <form onSubmit={submit} className="flex flex-col gap-5 rounded-xl border border-border bg-surface p-6 md:p-8">
      <h1 className="text-xl font-semibold">{title}</h1>
      {fields.map(({ label, hint, ...input }) => (
        <div key={input.name} className="flex flex-col gap-1.5">
          <label htmlFor={input.name} className="text-sm font-medium">
            {t(label)}
          </label>
          <input
            {...input}
            id={input.name}
            required
            aria-describedby={hint ? `${input.name}-hint` : undefined}
            className="h-10 rounded-md border border-border bg-bg px-3 focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-accent"
          />
          {hint && (
            <p id={`${input.name}-hint`} className="text-sm text-muted">
              {t("auth.setupHint")} <code className="break-all">{'docker compose logs fullscope | grep "setup code" | tail -n 1'}</code>
            </p>
          )}
        </div>
      ))}
      {error && (
        <p role="alert" className="text-danger">
          {error}
        </p>
      )}
      <button type="submit" className="h-10 rounded-md bg-accent font-semibold text-bg focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent">
        {title}
      </button>
    </form>
  );
}

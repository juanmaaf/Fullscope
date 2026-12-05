import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Accounts } from "./accounts";
import { post, unreachable } from "./api";
import { AuthForm, setupFields, signInFields, type AuthStatus } from "./auth";
import { Allocation } from "./allocation";
import { Wordmark } from "./logo";
import { NetWorth } from "./networth";
import { BaseCurrencyPrompt, Rates } from "./rates";
import { Transfer } from "./transfer";

export default function App() {
  const { t } = useTranslation();
  const [status, setStatus] = useState<AuthStatus | "loading" | "down">("loading");

  const refresh = useCallback(() => {
    fetch("/api/auth/status")
      .then((response) => (response.ok ? response.json() : "down"))
      .then(setStatus)
      .catch(() => setStatus("down"));
  }, []);

  useEffect(refresh, [refresh]);

  async function signOut() {
    // If the server is down, refresh() says so.
    await post("/api/auth/logout").catch(() => null);
    refresh();
  }

  return (
    <main className="mx-auto max-w-xl p-8">
      <h1>
        <Wordmark />
      </h1>
      {status === "loading" && <p className="mt-2">{t("app.loading")}</p>}
      {status === "down" && <p className="mt-2">{unreachable()}</p>}
      {typeof status === "object" && status.setup_needed && (
        <AuthForm title={t("auth.setupTitle")} path="/api/auth/setup" fields={setupFields} onDone={refresh} />
      )}
      {typeof status === "object" && !status.setup_needed && !status.signed_in && (
        <AuthForm title={t("auth.signInTitle")} path="/api/auth/login" fields={signInFields} onDone={refresh} />
      )}
      {typeof status === "object" && status.signed_in && (
        <>
          <button onClick={signOut} className="mt-4 rounded border border-border px-3 py-1">
            {t("app.signOut")}
          </button>
          <SignedIn />
        </>
      )}
    </main>
  );
}

// Until the base currency is chosen, ask for it above the accounts (ADR-0010).
function SignedIn() {
  const [base, setBase] = useState<string | null | undefined>(undefined);
  // Bumped after any change to accounts, balances or rates: remounts the totals to reload them.
  const [version, setVersion] = useState(0);
  const changed = useCallback(() => setVersion((v) => v + 1), []);

  const loadBase = useCallback(() => {
    fetch("/api/base-currency")
      .then((response) => (response.ok ? response.json() : Promise.reject(new Error())))
      .then((body: { code: string | null }) => setBase(body.code))
      .catch(() => setBase(undefined));
  }, []);

  useEffect(loadBase, [loadBase]);

  return (
    <>
      {base === null && <BaseCurrencyPrompt onSet={loadBase} />}
      {base && (
        // One keyed wrapper: sibling elements must not share a key.
        <div key={version}>
          <NetWorth />
          <Allocation />
        </div>
      )}
      <Accounts base={base ?? undefined} onChange={changed} />
      {base && <Rates base={base} onChange={changed} />}
      <Transfer />
    </>
  );
}

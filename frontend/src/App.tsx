import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { BrowserRouter, Route, Routes } from "react-router";
import { post, unreachable } from "./api";
import { AuthForm, setupFields, signInFields, type AuthStatus } from "./auth";
import { Layout } from "./layout";
import { Wordmark } from "./logo";
import { AccountPage, AccountsPage, NotFound, Overview, RatesPage } from "./pages";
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

  if (typeof status === "object" && status.signed_in) {
    return (
      <BrowserRouter>
        <Routes>
          <Route element={<Layout onSignOut={signOut} />}>
            <Route index element={<Overview />} />
            <Route path="accounts" element={<AccountsPage />} />
            <Route path="accounts/:id" element={<AccountPage />} />
            <Route path="rates" element={<RatesPage />} />
            <Route path="settings" element={<Transfer />} />
            <Route path="*" element={<NotFound />} />
          </Route>
        </Routes>
      </BrowserRouter>
    );
  }

  // Sign-in and first setup stay outside the app shell (#38).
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
      {typeof status === "object" && !status.setup_needed && (
        <AuthForm title={t("auth.signInTitle")} path="/api/auth/login" fields={signInFields} onDone={refresh} />
      )}
    </main>
  );
}

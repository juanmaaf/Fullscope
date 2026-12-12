import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { BrowserRouter, Route, Routes } from "react-router";
import { post, unreachable } from "./api";
import { AuthForm, setupFields, signInFields, type AuthStatus } from "./auth";
import { ClosePage } from "./close";
import { BudgetsPage } from "./budgets";
import { FundsPage } from "./funds";
import { StatementPage } from "./statement";
import { Layout } from "./layout";
import { Wordmark } from "./logo";
import { Imports } from "./imports";
import { Journal } from "./journal";
import { AccountPage, AccountsPage, CategoriesPage, EditEntryPage, ImportPage, JournalEntryPage, NewEntryPage, NotFound, Overview, RatesPage, RulesPage, SettingsPage } from "./pages";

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
            <Route path="funds" element={<FundsPage />} />
            <Route path="entries/new" element={<NewEntryPage />} />
            <Route path="entries/:id" element={<EditEntryPage />} />
            <Route path="journal" element={<Journal />} />
            <Route path="journal/:id" element={<JournalEntryPage />} />
            <Route path="imports" element={<Imports />} />
            <Route path="imports/:id" element={<ImportPage />} />
            <Route path="close" element={<ClosePage />} />
            <Route path="statement" element={<StatementPage />} />
            <Route path="budgets" element={<BudgetsPage />} />
            <Route path="rates" element={<RatesPage />} />
            <Route path="settings" element={<SettingsPage />} />
            <Route path="settings/categories" element={<CategoriesPage />} />
            <Route path="settings/rules" element={<RulesPage />} />
            <Route path="*" element={<NotFound />} />
          </Route>
        </Routes>
      </BrowserRouter>
    );
  }

  // Sign-in and first setup stay outside the app shell (#38).
  return (
    <main className="flex min-h-screen flex-col items-center px-4 py-10 md:justify-center">
      <div className="flex w-full max-w-sm flex-col gap-6">
        {/* The form title is the heading; while loading or down, the name is. */}
        <div className="flex justify-center">
          {typeof status === "object" ? (
            <Wordmark />
          ) : (
            <h1>
              <Wordmark />
            </h1>
          )}
        </div>
        {status === "loading" && <p className="text-center text-muted">{t("app.loading")}</p>}
        {status === "down" && <p className="text-center">{unreachable()}</p>}
        {typeof status === "object" && status.setup_needed && (
          <AuthForm title={t("auth.setupTitle")} path="/api/auth/setup" fields={setupFields} onDone={refresh} />
        )}
        {typeof status === "object" && !status.setup_needed && (
          <AuthForm title={t("auth.signInTitle")} path="/api/auth/login" fields={signInFields} onDone={refresh} />
        )}
      </div>
    </main>
  );
}

import { useCallback, useEffect, useRef, useState, type KeyboardEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, NavLink, Outlet, useOutletContext } from "react-router";
import { Wordmark } from "./logo";
import { BaseCurrencyPrompt } from "./rates";

const pages = [
  ["/", "nav.overview"],
  ["/accounts", "nav.accounts"],
  ["/funds", "nav.funds"],
  ["/journal", "nav.journal"],
  ["/imports", "nav.imports"],
  ["/close", "nav.close"],
  ["/statement", "nav.statement"],
  ["/budgets", "nav.budgets"],
  ["/rates", "nav.rates"],
  ["/settings", "nav.settings"],
] as const;

// Pages read the base currency with useBase(): undefined until it is chosen (ADR-0010).
export const useBase = () => useOutletContext<string | undefined>();

// The signed-in shell: header with navigation, then the current page (<Outlet>).
// Below md the links fold into a menu button.
export function Layout({ onSignOut }: { onSignOut: () => void }) {
  const { t } = useTranslation();
  const [base, setBase] = useState<string | null | undefined>(undefined);
  const [menuOpen, setMenuOpen] = useState(false);
  const menuButton = useRef<HTMLButtonElement>(null);

  const loadBase = useCallback(() => {
    fetch("/api/base-currency")
      .then((response) => (response.ok ? response.json() : Promise.reject(new Error())))
      .then((body: { code: string | null }) => setBase(body.code))
      .catch(() => setBase(undefined));
  }, []);

  useEffect(loadBase, [loadBase]);

  function closeOnEscape(event: KeyboardEvent) {
    if (event.key === "Escape" && menuOpen) {
      setMenuOpen(false);
      menuButton.current?.focus();
    }
  }

  return (
    <>
      <a href="#content" className="sr-only rounded bg-surface px-3 py-1 focus:not-sr-only focus:absolute focus:top-2 focus:left-2">
        {t("nav.skip")}
      </a>
      <header className="border-b border-border bg-surface">
        <nav aria-label={t("nav.label")} onKeyDown={closeOnEscape} className="mx-auto flex max-w-5xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
          <Link to="/" onClick={() => setMenuOpen(false)} className="flex">
            <Wordmark />
          </Link>
          <button
            ref={menuButton}
            type="button"
            aria-expanded={menuOpen}
            aria-controls="nav-links"
            onClick={() => setMenuOpen(!menuOpen)}
            className="ml-auto rounded border border-border px-3 py-1 md:hidden"
          >
            {t("nav.menu")}
          </button>
          {/* The links take their own row (order-last): ten don't fit beside the wordmark. */}
          <ul id="nav-links" className={`${menuOpen ? "flex" : "hidden"} order-last w-full flex-col gap-2 md:flex md:flex-row md:flex-wrap md:gap-x-3 md:gap-y-1`}>
            {pages.map(([path, label]) => (
              <li key={path}>
                <NavLink
                  to={path}
                  end={path === "/"}
                  onClick={() => setMenuOpen(false)}
                  className={({ isActive }) => `whitespace-nowrap ${isActive ? "font-semibold text-text" : "text-muted hover:text-text"}`}
                >
                  {t(label)}
                </NavLink>
              </li>
            ))}
          </ul>
          {/* Below md it sits in the open menu, under the links. */}
          <button
            onClick={onSignOut}
            className={`${menuOpen ? "block" : "hidden"} order-last self-start whitespace-nowrap rounded border border-border px-3 py-1 md:order-none md:ml-auto md:block`}
          >
            {t("app.signOut")}
          </button>
        </nav>
      </header>
      <main id="content" tabIndex={-1} className="mx-auto max-w-5xl p-4 outline-none md:p-8">
        {base === null && <BaseCurrencyPrompt onSet={loadBase} />}
        <Outlet context={base ?? undefined} />
      </main>
    </>
  );
}

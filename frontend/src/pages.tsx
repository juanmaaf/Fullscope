import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams, useSearchParams } from "react-router";
import { AccountHeader, Accounts, type Account } from "./accounts";
import { Allocation } from "./allocation";
import { CloseLine } from "./close";
import { today, unreachable, useList } from "./api";
import { Balances } from "./balances";
import { Categories } from "./categories";
import { EditEntry, EntryForm } from "./entries";
import { ComputedPeriods, Flags, type Computed, type Flag } from "./flags";
import { type LanguageChoice, setLanguage, storedLanguage } from "./i18n";
import { ImportView } from "./imports";
import { JournalEntry } from "./journal";
import { useBase } from "./layout";
import { Breakdown, NetWorthChart, NetWorthHero, type Point, type Summary } from "./networth";
import { Rates } from "./rates";
import { Rules } from "./rules";
import { setTheme, storedTheme, type ThemeChoice } from "./theme";
import { Transfer } from "./transfer";

// One component per URL (#38). Today's sections, moved as they are; the page issues redesign them.
// Each page has an <h1> for screen readers; the redesigns decide what it looks like.

function Title({ children }: { children: string }) {
  return <h1 className="sr-only">{children}</h1>;
}

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(path);
  if (!response.ok) throw new Error(path);
  return response.json() as Promise<T>;
}

type OverviewData = { summary: Summary; points: Point[]; allocation: Allocation; flags: Flag[] };

// Net worth today, how it changed, how it is distributed, and the records behind it (#48).
// Waits for the base currency: until then the layout asks for it.
export function Overview() {
  const { t } = useTranslation();
  const base = useBase();
  const [data, setData] = useState<OverviewData | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!base) return;
    const day = today();
    Promise.all([
      getJson<Summary>(`/api/net-worth?on=${day}`),
      getJson<Point[]>(`/api/net-worth/history?until=${day}`),
      getJson<Allocation>(`/api/allocation?on=${day}`),
      getJson<Flag[]>("/api/flags"),
    ])
      .then(([summary, points, allocation, flags]) => setData({ summary, points, allocation, flags }))
      .catch(() => setError(unreachable()));
  }, [base]);

  if (error) {
    return (
      <>
        <Title>{t("nav.overview")}</Title>
        <p role="alert" className="text-danger">
          {error}
        </p>
      </>
    );
  }
  if (!data) return <Title>{t("nav.overview")}</Title>;
  if (data.summary.lines.length === 0) {
    return (
      <section className="flex flex-col items-start gap-3">
        <h1 className="text-lg font-semibold">{t("common.noBalances")}</h1>
        <Link to="/accounts" className="rounded-md bg-accent px-4 py-2 font-semibold text-bg">
          {t("overview.toAccounts")}
        </Link>
      </section>
    );
  }
  return (
    <div className="flex flex-col gap-12">
      <div className="grid gap-10 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)] lg:gap-14">
        <section className="flex min-w-0 flex-col gap-6">
          <NetWorthHero summary={data.summary} />
          <CloseLine gaps={data.flags.length} />
          <NetWorthChart points={data.points} currency={data.summary.currency} />
          <Link to="/entries/new" className="self-start text-accent hover:underline">
            {t("entry.add")}
          </Link>
        </section>
        <div className="min-w-0">
          <Allocation allocation={data.allocation} />
        </div>
      </div>
      <Breakdown summary={data.summary} />
    </div>
  );
}

export function AccountsPage() {
  const { t } = useTranslation();
  return (
    <>
      <Title>{t("nav.accounts")}</Title>
      <Accounts base={useBase()} />
    </>
  );
}

export function AccountPage() {
  const { t } = useTranslation();
  const { id } = useParams();
  const { items: accounts, error, loaded, change } = useList<Account>("/api/accounts");
  // A balance change can open, move or settle a gap: the flags load again (#138).
  const [balanceChanges, setBalanceChanges] = useState(0);
  const account = accounts.find((a) => String(a.id) === id);
  if (account) {
    // A wallet's balances are counts, and what they miss is cash spending, not gaps (#160);
    // a vehicle's are values, and what they miss is depreciation (#165).
    const special: Record<string, [Computed, "count" | "value"]> = { wallet: ["cashSpending", "count"], vehicle: ["depreciation", "value"] };
    const [computed, as] = special[account.type] ?? [null, undefined];
    return (
      <div className="flex flex-col gap-10">
        <AccountHeader account={account} error={error} onChange={change} />
        <Link to={`/entries/new?account=${account.id}`} className="self-start text-accent hover:underline">
          {t("entry.add")}
        </Link>
        <Link to={`/journal?account=${account.id}`} className="self-start text-accent hover:underline">
          {t("journal.ofAccount")}
        </Link>
        {computed ? <ComputedPeriods key={balanceChanges} account={account} kind={computed} /> : <Flags key={balanceChanges} account={account} />}
        <Balances account={account} as={as} onChange={() => setBalanceChanges((n) => n + 1)} />
      </div>
    );
  }
  if (!loaded) {
    // Nothing until the list arrives, so "not found" doesn't flash.
    return (
      error && (
        <p role="alert" className="text-danger">
          {error}
        </p>
      )
    );
  }
  return (
    <section className="flex flex-col gap-2">
      <h1 className="text-xl font-semibold">{t("accounts.notFound")}</h1>
      <Link to="/accounts" className="text-accent hover:underline">
        {t("accounts.toAccounts")}
      </Link>
    </section>
  );
}

export function RatesPage() {
  const { t } = useTranslation();
  const base = useBase();
  return (
    <>
      <Title>{t("nav.rates")}</Title>
      {base && <Rates base={base} />}
    </>
  );
}

// Native selects, kept per browser (#206). Language names stay in their own language.
function Appearance() {
  const { t } = useTranslation();
  const [language, setLanguageState] = useState(storedLanguage);
  const [theme, setThemeState] = useState(storedTheme);
  const field = "rounded border border-border bg-surface px-2 py-1";
  return (
    <section className="flex flex-col gap-2">
      <h2 className="text-lg font-semibold">{t("settings.appearanceTitle")}</h2>
      <p className="text-muted">{t("settings.appearanceHint")}</p>
      <div className="flex flex-wrap gap-6">
        <label className="flex flex-col gap-1">
          {t("settings.language")}
          <select
            value={language}
            onChange={(e) => {
              const choice = e.target.value as LanguageChoice;
              setLanguageState(choice);
              setLanguage(choice);
            }}
            className={field}
          >
            <option value="browser">{t("settings.languageBrowser")}</option>
            <option value="en">English</option>
            <option value="es">Español</option>
          </select>
        </label>
        <label className="flex flex-col gap-1">
          {t("settings.theme")}
          <select
            value={theme}
            onChange={(e) => {
              const choice = e.target.value as ThemeChoice;
              setThemeState(choice);
              setTheme(choice);
            }}
            className={field}
          >
            <option value="system">{t("settings.themeSystem")}</option>
            <option value="light">{t("settings.themeLight")}</option>
            <option value="dark">{t("settings.themeDark")}</option>
          </select>
        </label>
      </div>
    </section>
  );
}

export function SettingsPage() {
  const { t } = useTranslation();
  const base = useBase();
  return (
    <>
      <Title>{t("nav.settings")}</Title>
      <div className="flex flex-col gap-12">
        <Appearance />
        {/* Before it's chosen, the shell's prompt asks for it instead (ADR-0010). */}
        {base && (
          <section className="flex flex-col gap-2">
            <h2 className="text-lg font-semibold">{t("settings.baseTitle")}</h2>
            <p className="text-2xl font-semibold">{base}</p>
            <p className="text-muted">{t("settings.baseFixed")}</p>
          </section>
        )}
        <section className="flex flex-col gap-2">
          <h2 className="text-lg font-semibold">{t("settings.categoriesTitle")}</h2>
          <p className="text-muted">{t("settings.categoriesHint")}</p>
          <Link to="/settings/categories" className="text-accent hover:underline">
            {t("settings.categoriesLink")}
          </Link>
        </section>
        <section className="flex flex-col gap-2">
          <h2 className="text-lg font-semibold">{t("settings.rulesTitle")}</h2>
          <p className="text-muted">{t("settings.rulesHint")}</p>
          <Link to="/settings/rules" className="text-accent hover:underline">
            {t("settings.rulesLink")}
          </Link>
        </section>
        <Transfer />
      </div>
    </>
  );
}

export function CategoriesPage() {
  const { t } = useTranslation();
  return (
    <>
      <Title>{t("categories.title")}</Title>
      <Categories />
    </>
  );
}

export function RulesPage() {
  const { t } = useTranslation();
  return (
    <>
      <h1 className="mb-6 text-2xl font-semibold">{t("rules.title")}</h1>
      <Rules />
    </>
  );
}

// From an account page, the account comes in the URL: /entries/new?account=3.
export function NewEntryPage() {
  const { t } = useTranslation();
  const [params] = useSearchParams();
  const account = Number(params.get("account")) || undefined;
  return (
    <>
      <h1 className="mb-6 text-2xl font-semibold">{t("entry.newTitle")}</h1>
      <EntryForm accountId={account} />
    </>
  );
}

export function EditEntryPage() {
  const { id = "" } = useParams();
  return <EditEntry id={id} />;
}

export function JournalEntryPage() {
  const { id = "" } = useParams();
  return <JournalEntry id={id} />;
}

export function ImportPage() {
  const { id = "" } = useParams();
  return <ImportView id={id} />;
}

export function NotFound() {
  const { t } = useTranslation();
  return (
    <section className="mt-6 flex flex-col gap-2">
      <h1 className="text-xl font-semibold">{t("notFound.title")}</h1>
      <Link to="/" className="underline">
        {t("notFound.back")}
      </Link>
    </section>
  );
}

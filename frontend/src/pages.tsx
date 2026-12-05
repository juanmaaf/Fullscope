import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router";
import { Accounts, type Account } from "./accounts";
import { Allocation } from "./allocation";
import { useList } from "./api";
import { Balances } from "./balances";
import { useBase } from "./layout";
import { NetWorth } from "./networth";
import { Rates } from "./rates";
import { Transfer } from "./transfer";

// One component per URL (#38). Today's sections, moved as they are; the page issues redesign them.
// Each page has an <h1> for screen readers; the redesigns decide what it looks like.

function Title({ children }: { children: string }) {
  return <h1 className="sr-only">{children}</h1>;
}

export function Overview() {
  const { t } = useTranslation();
  const base = useBase();
  return (
    <>
      <Title>{t("nav.overview")}</Title>
      {base && (
        <>
          <NetWorth />
          <Allocation />
        </>
      )}
    </>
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
  const { id } = useParams();
  const { items: accounts, error } = useList<Account>("/api/accounts");
  const account = accounts.find((a) => String(a.id) === id);
  return (
    <>
      {error && (
        <p role="alert" className="text-danger">
          {error}
        </p>
      )}
      {account && (
        <>
          <Title>{account.name}</Title>
          <Balances account={account} />
        </>
      )}
    </>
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

export function SettingsPage() {
  const { t } = useTranslation();
  return (
    <>
      <Title>{t("nav.settings")}</Title>
      <Transfer />
    </>
  );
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

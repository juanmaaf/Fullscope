import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router";
import { Accounts, type Account } from "./accounts";
import { Allocation } from "./allocation";
import { useList } from "./api";
import { Balances } from "./balances";
import { useBase } from "./layout";
import { NetWorth } from "./networth";
import { Rates } from "./rates";

// One component per URL (#38). Today's sections, moved as they are; the page issues redesign them.

export function Overview() {
  return useBase() ? (
    <>
      <NetWorth />
      <Allocation />
    </>
  ) : null;
}

export function AccountsPage() {
  return <Accounts base={useBase()} />;
}

export function AccountPage() {
  const { id } = useParams();
  const { items: accounts } = useList<Account>("/api/accounts");
  const account = accounts.find((a) => String(a.id) === id);
  return account ? <Balances account={account} /> : null;
}

export function RatesPage() {
  const base = useBase();
  return base ? <Rates base={base} /> : null;
}

export function NotFound() {
  const { t } = useTranslation();
  return (
    <section className="mt-6 flex flex-col gap-2">
      <h2 className="text-xl font-semibold">{t("notFound.title")}</h2>
      <Link to="/" className="underline">
        {t("notFound.back")}
      </Link>
    </section>
  );
}

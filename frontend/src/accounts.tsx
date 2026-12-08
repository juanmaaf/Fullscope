import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router";
import { post, send, today, useList } from "./api";
import { formatAmount, formatDate } from "./format";
import i18n from "./i18n";
import type en from "./locales/en.json";

// Accounts API (backend/fullscope/accounts/routes.py). The type decides the kind.
type Kind = "asset" | "liability";
export type Account = { id: number; name: string; type: string; kind: Kind; currency: string };
// The list adds each account's latest balance on or before the date asked (#51).
type ListedAccount = Account & { latest_balance: { date: string; amount: string } | null };

type AccountType = keyof typeof en.accountType;

// A person (552, ADR-0024) is listed apart: its balance is an asset or a liability by sign.
type Section = Kind | "person";
const types: Record<Section, AccountType[]> = {
  asset: ["cash", "wallet", "investment", "property", "vehicle", "pension", "other_asset"],
  liability: ["loan", "mortgage", "credit_card", "other_liability"],
  person: ["person"],
};
const sectionOf = (account: Account): Section => (account.type === "person" ? "person" : account.kind);

export function typeLabel(type: string): string {
  return i18n.t(`accountType.${type as AccountType}`, { defaultValue: type });
}

const sections: [Section, "common.assets" | "common.liabilities" | "accounts.people"][] = [
  ["asset", "common.assets"],
  ["liability", "common.liabilities"],
  ["person", "accounts.people"],
];

function TypeSelect({ value }: { value?: string }) {
  const { t } = useTranslation();
  return (
    <select name="type" defaultValue={value} required className="rounded border border-border bg-surface px-2 py-1">
      {sections.map(([kind, title]) => (
        <optgroup key={kind} label={t(title)}>
          {types[kind].map((type) => (
            <option key={type} value={type}>
              {t(`accountType.${type}`)}
            </option>
          ))}
        </optgroup>
      ))}
    </select>
  );
}

function formData(event: FormEvent<HTMLFormElement>): Record<string, FormDataEntryValue> {
  event.preventDefault();
  return Object.fromEntries(new FormData(event.currentTarget));
}

function AccountRow({ account }: { account: ListedAccount }) {
  const { t } = useTranslation();
  const latest = account.latest_balance;
  if (account.type === "person") return <PersonRow account={account} />;
  const liability = account.kind === "liability";
  return (
    <li className="flex flex-wrap items-baseline gap-x-6 gap-y-1 border-b border-border py-3 last:border-0">
      <div className="min-w-0 grow">
        <Link to={`/accounts/${account.id}`} className="font-medium text-accent hover:underline">
          {account.name}
        </Link>
        <p className="text-sm text-muted">{t("accounts.typeIn", { type: typeLabel(account.type), currency: account.currency })}</p>
      </div>
      <div className="ml-auto text-right">
        {latest ? (
          <>
            <p className={liability ? "text-liability" : ""}>{formatAmount(latest.amount, account.currency)}</p>
            <p className="text-sm text-muted">{t(liability ? "accounts.owedOn" : "accounts.balanceOn", { date: formatDate(latest.date) })}</p>
          </>
        ) : (
          <p className="text-sm text-muted">{t("accounts.noBalance")}</p>
        )}
      </div>
    </li>
  );
}

// A person's balance is signed: positive, they owe you; negative, you owe them (ADR-0024).
function PersonRow({ account }: { account: ListedAccount }) {
  const { t } = useTranslation();
  const latest = account.latest_balance;
  const settled = latest !== null && /^-?0(\.0+)?$/.test(latest.amount);
  const owe = !settled && (latest?.amount.startsWith("-") ?? false);
  const said = settled ? "accounts.settledOn" : owe ? "accounts.youOweOn" : "accounts.owesYouOn";
  return (
    <li className="flex flex-wrap items-baseline gap-x-6 gap-y-1 border-b border-border py-3 last:border-0">
      <div className="min-w-0 grow">
        <Link to={`/accounts/${account.id}`} className="font-medium text-accent hover:underline">
          {account.name}
        </Link>
        <p className="text-sm text-muted">{account.currency}</p>
      </div>
      <div className="ml-auto text-right">
        {latest ? (
          <>
            <p className={owe ? "text-liability" : ""}>{formatAmount(latest.amount.replace(/^-/, ""), account.currency)}</p>
            <p className="text-sm text-muted">{t(said, { date: formatDate(latest.date) })}</p>
          </>
        ) : (
          <p className="text-sm text-muted">{t("accounts.noBalance")}</p>
        )}
      </div>
    </li>
  );
}

type HeaderProps = {
  account: Account;
  error: string;
  onChange: (request: Promise<Response>) => Promise<boolean>;
};

// The account page's header: name, type and currency, with Edit and Delete (#52).
export function AccountHeader({ account, error, onChange }: HeaderProps) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [editing, setEditing] = useState(false);
  const path = `/api/accounts/${account.id}`;

  async function save(event: FormEvent<HTMLFormElement>) {
    if (await onChange(send("PATCH", path, formData(event)))) setEditing(false);
  }

  async function remove() {
    if (!window.confirm(t("accounts.confirmDelete", { name: account.name }))) return;
    if (await onChange(send("DELETE", path))) navigate("/accounts");
  }

  return (
    <header className="flex flex-col gap-2">
      <h1 className="text-2xl font-semibold break-words">{account.name}</h1>
      {editing ? (
        <form onSubmit={save} className="flex flex-wrap gap-2">
          <input name="name" aria-label={t("accounts.name")} defaultValue={account.name} required className="rounded border border-border bg-surface px-2 py-1" />
          <TypeSelect value={account.type} />
          <button type="submit" className="rounded bg-accent px-3 py-1 font-semibold text-bg">
            {t("common.save")}
          </button>
          <button type="button" onClick={() => setEditing(false)} className="px-3 py-1">
            {t("common.cancel")}
          </button>
        </form>
      ) : (
        <div className="flex flex-wrap items-baseline gap-x-6 gap-y-1">
          <p className="grow text-muted">{t("accounts.typeIn", { type: typeLabel(account.type), currency: account.currency })}</p>
          <div className="flex gap-3 text-sm text-muted">
            <button onClick={() => setEditing(true)} className="hover:text-text">
              {t("common.edit")}
            </button>
            <button onClick={remove} className="hover:text-text">
              {t("common.delete")}
            </button>
          </div>
        </div>
      )}
      {error && (
        <p role="alert" className="text-danger">
          {error}
        </p>
      )}
    </header>
  );
}

const empty: Record<Section, "accounts.noAssets" | "accounts.noLiabilities" | "accounts.noPeople"> = {
  asset: "accounts.noAssets",
  liability: "accounts.noLiabilities",
  person: "accounts.noPeople",
};

// `base`: the base currency, once chosen; new accounts start with it (#32).
export function Accounts({ base }: { base?: string }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  // The browser's today, so a balance recorded today counts here as on the overview.
  const { items: accounts, error, change } = useList<ListedAccount>(`/api/accounts?on=${today()}`);

  async function add(event: FormEvent<HTMLFormElement>) {
    const request = post("/api/accounts", formData(event));
    if (await change(request)) {
      const created = (await (await request).json()) as Account;
      navigate(`/accounts/${created.id}`); // ready for its first balance (#34)
    }
  }

  return (
    <div className="flex flex-col gap-12">
      {sections.map(([kind, title]) => {
        const listed = accounts.filter((account) => sectionOf(account) === kind);
        return (
          <section key={kind} className="flex flex-col gap-2">
            <h2 className="text-lg font-semibold">{t(title)}</h2>
            {listed.length === 0 ? (
              <p className="text-muted">{t(empty[kind])}</p>
            ) : (
              <ul>
                {listed.map((account) => (
                  <AccountRow key={account.id} account={account} />
                ))}
              </ul>
            )}
          </section>
        );
      })}
      {error && (
        <p role="alert" className="text-danger">
          {error}
        </p>
      )}
      <section className="flex flex-col gap-3">
        <h2 className="text-lg font-semibold">{t("accounts.addTitle")}</h2>
        <form onSubmit={add} className="flex flex-wrap gap-2">
          <input name="name" aria-label={t("accounts.newName")} placeholder={t("accounts.name")} required className="rounded border border-border bg-surface px-2 py-1" />
          <TypeSelect />
          <input
            name="currency"
            aria-label={t("accounts.currency")}
            placeholder={t("accounts.currencyPlaceholder")}
            defaultValue={base}
            required
            maxLength={3}
            className="w-40 rounded border border-border bg-surface px-2 py-1"
          />
          <button type="submit" className="rounded bg-accent px-3 py-1 font-semibold text-bg">
            {t("accounts.add")}
          </button>
        </form>
      </section>
    </div>
  );
}

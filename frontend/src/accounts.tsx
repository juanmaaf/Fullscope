import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router";
import { post, send, today, useList } from "./api";
import { amountInput, formatAmount, formatDate, formatNumber, parseAmount, type Parsed } from "./format";
import i18n from "./i18n";
import type en from "./locales/en.json";

// Accounts API (backend/fullscope/accounts/routes.py). The type decides the kind.
type Kind = "asset" | "liability";
// isin, units: a fund's reference data (ADR-0018); units is a decimal string.
export type Account = { id: number; name: string; type: string; kind: Kind; currency: string; isin?: string | null; units?: string | null };
// The list adds each account's latest balance on or before the date asked (#51).
type ListedAccount = Account & { latest_balance: { date: string; amount: string } | null };

type AccountType = keyof typeof en.accountType;

// Funds and pension plans have a value and a cost (ADR-0018).
export const isFund = (account: { type: string }) => account.type === "investment" || account.type === "pension";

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

function TypeSelect({ value, onChange }: { value: string; onChange: (type: string) => void }) {
  const { t } = useTranslation();
  return (
    <select name="type" value={value} onChange={(e) => onChange(e.target.value)} required className="rounded border border-border bg-surface px-2 py-1">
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

// A fund's ISIN and units, on a row of their own; nothing for any other type.
function FundFields({ type, account }: { type: string; account?: Account }) {
  const { t } = useTranslation();
  if (!isFund({ type })) return null;
  const input = "rounded border border-border bg-surface px-2 py-1";
  return (
    <div className="flex basis-full flex-wrap gap-x-4 gap-y-2">
      <label className="flex flex-col gap-1">
        {t("accounts.isin")}
        <input name="isin" defaultValue={account?.isin ?? ""} maxLength={12} className={input} />
      </label>
      <label className="flex flex-col gap-1">
        {t("accounts.units")}
        <input name="units" inputMode="decimal" defaultValue={amountInput(account?.units ?? "")} className={input} />
      </label>
    </div>
  );
}

// The request from the form's fields, or why the units aren't a number.
function accountBody(event: FormEvent<HTMLFormElement>): { body: Record<string, FormDataEntryValue> } | Extract<Parsed, { error: string }> {
  event.preventDefault();
  const body = Object.fromEntries(new FormData(event.currentTarget));
  if (!body.units) return { body };
  const units = parseAmount(String(body.units));
  return "error" in units ? units : { body: { ...body, units: units.value } };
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
  const [type, setType] = useState(account.type);
  const [typo, setTypo] = useState("");
  const path = `/api/accounts/${account.id}`;

  async function save(event: FormEvent<HTMLFormElement>) {
    const form = accountBody(event);
    setTypo("error" in form ? t(form.error) : "");
    if ("body" in form && (await onChange(send("PATCH", path, form.body)))) setEditing(false);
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
          <TypeSelect value={type} onChange={setType} />
          <FundFields type={type} account={account} />
          <button type="submit" className="rounded bg-accent px-3 py-1 font-semibold text-bg">
            {t("common.save")}
          </button>
          <button
            type="button"
            onClick={() => {
              setEditing(false);
              setTypo("");
            }}
            className="px-3 py-1"
          >
            {t("common.cancel")}
          </button>
        </form>
      ) : (
        <div className="flex flex-wrap items-baseline gap-x-6 gap-y-1">
          <div className="grow text-muted">
            <p>{t("accounts.typeIn", { type: typeLabel(account.type), currency: account.currency })}</p>
            {isFund(account) && account.isin && <p className="text-sm">ISIN {account.isin}</p>}
            {isFund(account) && account.units && <p className="text-sm">{t("accounts.unitsHeld", { units: formatNumber(account.units) })}</p>}
          </div>
          <div className="flex gap-3 text-sm text-muted">
            <button
              onClick={() => {
                setType(account.type);
                setEditing(true);
              }}
              className="hover:text-text"
            >
              {t("common.edit")}
            </button>
            <button onClick={remove} className="hover:text-text">
              {t("common.delete")}
            </button>
          </div>
        </div>
      )}
      {(typo || error) && (
        <p role="alert" className="text-danger">
          {typo || error}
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

  const [type, setType] = useState("cash");
  const [typo, setTypo] = useState("");

  async function add(event: FormEvent<HTMLFormElement>) {
    const form = accountBody(event);
    setTypo("error" in form ? t(form.error) : "");
    if ("error" in form) return;
    const request = post("/api/accounts", form.body);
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
      {(typo || error) && (
        <p role="alert" className="text-danger">
          {typo || error}
        </p>
      )}
      <section className="flex flex-col gap-3">
        <h2 className="text-lg font-semibold">{t("accounts.addTitle")}</h2>
        <form onSubmit={add} className="flex flex-wrap gap-2">
          <input name="name" aria-label={t("accounts.newName")} placeholder={t("accounts.name")} required className="rounded border border-border bg-surface px-2 py-1" />
          <TypeSelect value={type} onChange={setType} />
          <input
            name="currency"
            aria-label={t("accounts.currency")}
            placeholder={t("accounts.currencyPlaceholder")}
            defaultValue={base}
            required
            maxLength={3}
            className="w-40 rounded border border-border bg-surface px-2 py-1"
          />
          <FundFields type={type} />
          <button type="submit" className="rounded bg-accent px-3 py-1 font-semibold text-bg">
            {t("accounts.add")}
          </button>
        </form>
      </section>
    </div>
  );
}

import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { post, send, useList } from "./api";
import { Balances } from "./balances";
import i18n from "./i18n";
import type en from "./locales/en.json";

// Accounts API (backend/fullscope/accounts/routes.py). The type decides the kind.
type Kind = "asset" | "liability";
type Account = { id: number; name: string; type: string; kind: Kind; currency: string };

type AccountType = keyof typeof en.accountType;

const types: Record<Kind, AccountType[]> = {
  asset: ["cash", "investment", "property", "pension", "other_asset"],
  liability: ["loan", "mortgage", "credit_card", "other_liability"],
};

export function typeLabel(type: string): string {
  return i18n.t(`accountType.${type as AccountType}`, { defaultValue: type });
}

const sections: [Kind, "common.assets" | "common.liabilities"][] = [
  ["asset", "common.assets"],
  ["liability", "common.liabilities"],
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

type RowProps = {
  account: Account;
  onChange: (request: Promise<Response>) => Promise<boolean>;
  onOpen: () => void;
};

function AccountRow({ account, onChange, onOpen }: RowProps) {
  const { t } = useTranslation();
  const [editing, setEditing] = useState(false);
  const path = `/api/accounts/${account.id}`;

  async function save(event: FormEvent<HTMLFormElement>) {
    if (await onChange(send("PATCH", path, formData(event)))) setEditing(false);
  }

  function remove() {
    if (window.confirm(t("accounts.confirmDelete", { name: account.name }))) onChange(send("DELETE", path));
  }

  if (editing) {
    return (
      <li>
        <form onSubmit={save} className="flex gap-2">
          <input name="name" aria-label={t("accounts.name")} defaultValue={account.name} required className="rounded border border-border bg-surface px-2 py-1" />
          <TypeSelect value={account.type} />
          <button type="submit">{t("common.save")}</button>
          <button type="button" onClick={() => setEditing(false)}>
            {t("common.cancel")}
          </button>
        </form>
      </li>
    );
  }
  return (
    <li className="flex gap-2">
      <button onClick={onOpen} className="grow text-left underline">
        {account.name} · {typeLabel(account.type)} · {account.currency}
      </button>
      <button onClick={() => setEditing(true)}>{t("common.edit")}</button>
      <button onClick={remove}>{t("common.delete")}</button>
    </li>
  );
}

// `base`: the base currency, once chosen; new accounts start with it (#32).
export function Accounts({ base, onChange }: { base?: string; onChange?: () => void }) {
  const { t } = useTranslation();
  const { items: accounts, error, change } = useList<Account>("/api/accounts", onChange);
  const [openId, setOpenId] = useState<number | null>(null);
  const open = accounts.find((account) => account.id === openId);

  async function add(event: FormEvent<HTMLFormElement>) {
    const form = event.currentTarget;
    if (await change(post("/api/accounts", formData(event)))) form.reset();
  }

  return (
    <section className="mt-6 flex flex-col gap-4">
      {sections.map(([kind, title]) => (
        <div key={kind}>
          <h2 className="text-xl font-semibold">{t(title)}</h2>
          <ul>
            {accounts
              .filter((account) => account.kind === kind)
              .map((account) => (
                <AccountRow
                  key={account.id}
                  account={account}
                  onChange={change}
                  onOpen={() => setOpenId(account.id)}
                />
              ))}
          </ul>
        </div>
      ))}
      {error && (
        <p role="alert" className="text-danger">
          {error}
        </p>
      )}
      <form onSubmit={add} className="flex gap-2">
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
        <button type="submit" className="rounded bg-accent px-3 py-1 text-bg">
          {t("accounts.add")}
        </button>
      </form>
      {open && <Balances key={open.id} account={open} onChange={onChange} />}
    </section>
  );
}
